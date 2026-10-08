"""task7_side_chain_check.py -- on-chain check of the task-7 trade-side labels (plan agreed at QMS #93).

Question (QMS #93): for sampled recorded notifications, does the reported BUY/SELL side agree with the
designated taker order in their on-chain settlement, under an independently checked correspondence
between the notification and the event?  This checks the CAPTURED population only: looking up recorded
transaction hashes cannot find trades the capture missed, establish a venue-wide buy share, or say why
buys dominate.

Steps (run from the task folder, in order):
  frame     verify the archive pins, scan every PM_TRADE row of the 22 pinned v3 recorder files,
            reproduce the QA census exactly (stop on any difference), derive the QA sidecar status of
            every row, draw the samples R, S and D, and write the sealed sample, the label-blind case
            list and census.json -- all before any receipt is requested.
  fetch     read-only Polygon JSON-RPC: one receipt per sampled transaction, the block header of each
            receipt's block, the finalized head, chain id and the exchange's code hash; raw responses are
            cached outside git with a sha256 manifest.
  decode    decoder A: every exchange OrderFilled / OrdersMatched event of each cached receipt, paired
            into settlement groups, label-blind (reads only the blind case list and the receipts).
  packet    writes the blind packet README for the independent decoder B.
  compare   field-by-field comparison of decoder A with decoder B (--decoder-b PATH).
  match     unblinds: applies the frozen matching rule to the WS fields, confirms any disagreement or
            persistent failure with a second RPC provider, and writes the result.

Matching rule (QMS #93 section 4): candidates are the paired terminal groups of the recorded token;
one candidate is checked against the raw WS size; several may be disambiguated only by an exact share
amount; the recorded side is NEVER used to select a candidate.  Outcomes AGREE / DISAGREE / UNRESOLVED.
Verdict (section 6): PASS / FAIL / INCONCLUSIVE.

Standard library only, except eth_utils.keccak (event topics, code hash) and scipy.stats (exact and
Wilson intervals).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import gzip
import hashlib
import heapq
import json
import math
import platform
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

TASK = Path(__file__).resolve().parents[2]
ARCHIVE = Path(r"C:/polybot_recorder/task7_archive/snapshot_2026-10-04")
RUN_DIR = Path(r"C:/polybot_recorder/task7_runs/side_chain_check_2026-10-08")
SEALED = RUN_DIR / "sealed"                 # unblinded sample and decoder A: not for decoder B
RECEIPTS = RUN_DIR / "receipts"
BLOCKS = RUN_DIR / "blocks"
BLIND = RUN_DIR / "blind_packet"
OUT = TASK / "outputs" / "quality_check" / "side_chain_check"
MANIFEST = TASK / "outputs" / "quality_check" / "input_manifest.json"
QA_DIR = TASK / "outputs" / "quality_check" / "qa"
LEDGER_WINDOWS = TASK / "outputs" / "measurement" / "csv" / "ledger_windows.csv"

# ---- pins (QMS #93 dispatch; canonical LF sha256)
SHA256SUMS_PIN = "c9f78461f92891a3f646a1945b623ff63b82faa281797106ee1ef2d7327df970"
MANIFEST_PIN = "c9ccf7103fed258d7e91c44f817b18251f559a43071ad3bb0e78e4c16f6191c9"

# ---- exact census the frame must reproduce (QMS #93, from the 19 delivered QA JSONs)
CENSUS = {"N": 1535441, "BUY": 1376101, "SELL": 159340,
          "BUY_UP": 713829, "BUY_DN": 662272, "SELL_UP": 91856, "SELL_DN": 67484,
          "shared_1to1": 1225111, "ws_only": 309888, "ambiguous": 442,
          "ambiguous_BUY": 410, "ambiguous_SELL": 32, "null_tx": 0}

# ---- sampling (QMS #93 section 2)
SEED = 20261008
N_R, N_S, N_D_PER_SIDE = 1000, 1000, 25
SAMPLING_ALGORITHM = (
    "hash-rank simple random sampling without replacement: every frame identity (recorder basename, "
    "1-based line number) gets the key sha256('20261008|<stream>|<basename>|<line>'); a sample is the k "
    "identities with the smallest keys among its eligible set. Streams: R (k=1000, whole frame), S (k=1000, "
    "SELL-labelled identities outside R), D-BUY and D-SELL (k=25 each, or all if fewer, ambiguous-sidecar "
    "identities outside R and S). The keys are independent of frame order, Python's RNG and its version.")

# ---- chain (QMS #93 section 3)
CHAIN_ID = 137
PROVIDERS = ["https://polygon-bor-rpc.publicnode.com", "https://polygon.drpc.org"]
V2_EXCHANGE = "0xe111180000d2663c0091e4f400237545b87b996b"
V1_EXCHANGE = "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e"
CTF = "0x4d97dcd97ec945f40cf65f87097ace5ea0476045"
V2_SOURCE = ("https://github.com/Polymarket/ctf-exchange-v2/blob/ccc0596074f4dfd62c944fbca4de252893b82b4b/"
             "src/exchange/mixins/Events.sol")
TX_RE = re.compile(r"^0x[0-9a-f]{64}$")                 # = task7_quality_report CONFIG["tx_hash_re"]
SHARE_UNITS = 10 ** 6                                   # six-decimal token scale (QMS #93 section 4)
ERA_SPLIT_MS = 1789862400000                            # task7_eligibility era split, venue clock
PRICE_BANDS = [(0.0, 0.05), (0.05, 0.20), (0.20, 0.40), (0.40, 0.60), (0.60, 0.80), (0.80, 0.95), (0.95, 1.0)]


def _topic(sig: str) -> str:
    from eth_utils import keccak
    return "0x" + keccak(text=sig).hex()


SIG = {"of_v2": "OrderFilled(bytes32,address,address,uint8,uint256,uint256,uint256,uint256,bytes32,bytes32)",
       "om_v2": "OrdersMatched(bytes32,address,uint8,uint256,uint256,uint256)",
       "of_v1": "OrderFilled(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)",
       "om_v1": "OrdersMatched(bytes32,address,uint256,uint256,uint256,uint256)",
       "split": "PositionSplit(address,address,bytes32,bytes32,uint256[],uint256)",
       "merge": "PositionsMerge(address,address,bytes32,bytes32,uint256[],uint256)"}
TOPIC = {k: _topic(v) for k, v in SIG.items()}
# constants observed earlier (July decoder, Sol #76) re-asserted against the derivation
assert TOPIC["of_v2"] == "0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee"
assert TOPIC["om_v2"] == "0x174b3811690657c217184f89418266767c87e4805d09680c39fc9c031c0cab7c"
assert TOPIC["split"] == "0x2e6bb91f8cbcda0c93623c54d0403a43514fabc40084ec96b6d5379a74786298"


# =========================================================================== small helpers
def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def lf_sha256(p: Path) -> str:
    return sha256_bytes(p.read_bytes().replace(b"\r\n", b"\n"))


def write_json(p: Path, obj) -> str:
    """Write deterministic JSON (LF) and return its sha256."""
    p.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    p.write_bytes(data)
    return sha256_bytes(data)


def read_json(p: Path):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def hash_key(s):
    """As task7_quality_report.hash_key: 32 bytes for a canonical hash, else the value itself."""
    if isinstance(s, str) and TX_RE.match(s):
        return bytes.fromhex(s[2:])
    return s


def rank_key(stream: str, basename: str, lineno: int) -> bytes:
    return hashlib.sha256(f"{SEED}|{stream}|{basename}|{lineno}".encode()).digest()


def case_id_of(basename: str, lineno: int) -> str:
    return hashlib.sha256(f"{SEED}|case|{basename}|{lineno}".encode()).hexdigest()[:20]


def price_band(px):
    if px is None:
        return "missing"
    for lo, hi in PRICE_BANDS:
        if lo <= px < hi or (hi == 1.0 and px == 1.0):
            return f"[{lo:.2f},{hi:.2f}{']' if hi == 1.0 else ')'}"
    return "outside"


# =========================================================================== step 1: frame
def verify_pins():
    """Archive self-pin, input manifest, and the raw sha256 of every selected file (QMS #93 section 1)."""
    sums_path = ARCHIVE / "SHA256SUMS"
    got = lf_sha256(sums_path)
    if got != SHA256SUMS_PIN:
        sys.exit(f"STOP: SHA256SUMS canonical sha256 {got} != pin {SHA256SUMS_PIN}")
    sums = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            h, name = line.split(None, 1)
            sums[name.strip().lstrip("*")] = h.lower()
    got = lf_sha256(MANIFEST)
    if got != MANIFEST_PIN:
        sys.exit(f"STOP: input_manifest.json canonical sha256 {got} != pin {MANIFEST_PIN}")
    man = read_json(MANIFEST)
    rec = [f for f in man["files"] if f["class"] == "v3_recorder"]
    side = [f for f in man["files"] if f["class"] == "sidecar"]
    if len(rec) != 22 or len(side) != 20:
        sys.exit(f"STOP: manifest lists {len(rec)} v3 recorder and {len(side)} sidecar files (expected 22, 20)")
    checked = []
    for f in rec + side:
        p = ARCHIVE / f["name"]
        h = sha256_file(p)
        if h != f["sha256"] or sums.get(f["name"]) != h:
            sys.exit(f"STOP: {f['name']} raw sha256 {h} != manifest {f['sha256']} / SHA256SUMS {sums.get(f['name'])}")
        checked.append({"name": f["name"], "class": f["class"], "date": f["date"], "sha256": h})
    return rec, side, checked


def qa_targets():
    """Daily integer targets from the delivered QA JSONs (6_composition)."""
    daily = {}
    for p in sorted(QA_DIR.glob("qa_2026*.json")):
        c = read_json(p)["6_composition"]
        daily[p.stem[3:]] = {"N": c["buy_share"]["den"], "BUY": c["buy_share"]["num"], "side_leg": c["side_leg"]}
    return daily


def scan_recorders(rec_files):
    """Every PM_TRADE row of the 22 files.  Returns compact per-row arrays plus census counters."""
    rows = {"file": [], "line": [], "side": [], "leg": [], "cid": [], "tx": []}
    cids, cid_index = [], {}
    census = Counter()
    daily = defaultdict(Counter)
    norm_fail = Counter()
    rejects = 0
    for fi, f in enumerate(rec_files):
        day = f["date"]
        with gzip.open(ARCHIVE / f["name"], "rb") as fh:
            for lineno, raw in enumerate(fh, 1):
                if b"PM_TRADE" not in raw:
                    continue
                o = json.loads(raw)
                src = o.get("src")
                if src == "PM_TRADE_REJECT":
                    rejects += 1
                    continue
                if src != "PM_TRADE":
                    continue
                r = o.get("raw") or {}
                side, leg, cid, tok, tx = o.get("side"), o.get("leg"), o.get("cid"), o.get("tok"), o.get("tx")
                # normalised field versus raw payload (raw strings kept for the sampled rows in pass 2)
                if str(r.get("side") or "").upper() != side:
                    norm_fail["side"] += 1
                if r.get("asset_id") != tok:
                    norm_fail["tok"] += 1
                if r.get("market") != cid:
                    norm_fail["market"] += 1
                try:
                    if float(r.get("size")) != o.get("sz"):
                        norm_fail["size"] += 1
                except (TypeError, ValueError):
                    norm_fail["size"] += 1
                rtx = str(r.get("transaction_hash") or "").lower()
                if (rtx if TX_RE.match(rtx) else None) != tx:
                    norm_fail["tx"] += 1
                if cid not in cid_index:
                    cid_index[cid] = len(cids)
                    cids.append(cid)
                rows["file"].append(fi)
                rows["line"].append(lineno)
                rows["side"].append(side)
                rows["leg"].append(leg)
                rows["cid"].append(cid_index[cid])
                rows["tx"].append(hash_key(tx) if tx is not None else None)
                census["N"] += 1
                census[str(side)] += 1
                census[f"{side}_{leg}"] += 1
                daily[day]["N"] += 1
                daily[day][str(side)] += 1
                daily[day][f"{side}_{leg}"] += 1
        print(f"  scanned {f['name']}: running N={census['N']:,}", flush=True)
    return rows, cids, census, daily, norm_fail, rejects


def sidecar_counts(side_files, cid_set):
    """Sidecar trade rows per (market, hash_key(id)) over ALL pinned sidecar files, for WS markets only
    (the QA's selected + context reading; QMS #93 section 1)."""
    sc = Counter()
    for f in side_files:
        with gzip.open(ARCHIVE / f["name"], "rb") as fh:
            for raw in fh:
                if b'"trade"' not in raw:
                    continue
                try:
                    o = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(o, dict) or o.get("event") != "trade":
                    continue
                m = o.get("market")
                if m in cid_set:
                    sc[(m, hash_key(o.get("id")))] += 1
        print(f"  sidecar {f['name']} read", flush=True)
    return sc


def frame(args):
    if (SEALED / "sample_full.csv").exists() and not args.force:
        sys.exit("STOP: the sample is already sealed; it is never redrawn (QMS #93 section 2). --force only for tests.")
    print("verifying pins ...", flush=True)
    rec_files, side_files, checked = verify_pins()
    targets = qa_targets()
    print("scanning recorder files ...", flush=True)
    rows, cids, census, daily, norm_fail, rejects = scan_recorders(rec_files)
    n = census["N"]

    # ---- census gate (exact integers, stop on any difference)
    problems = []
    for k in ("N", "BUY", "SELL", "BUY_UP", "BUY_DN", "SELL_UP", "SELL_DN"):
        if census[k] != CENSUS[k]:
            problems.append(f"{k}: {census[k]} != {CENSUS[k]}")
    if set(daily) != set(targets):
        problems.append(f"day sets differ: {sorted(set(daily) ^ set(targets))}")
    for d, t in targets.items():
        got = daily.get(d, Counter())
        if got["N"] != t["N"] or got["BUY"] != t["BUY"]:
            problems.append(f"{d}: N/BUY {got['N']}/{got['BUY']} != {t['N']}/{t['BUY']}")
        for sl, v in t["side_leg"].items():
            if got[sl] != v:
                problems.append(f"{d} {sl}: {got[sl]} != {v}")
    if sum(norm_fail.values()) or rejects:
        problems.append(f"normalisation differences {dict(norm_fail)}, PM_TRADE_REJECT rows {rejects}")
    if problems:
        sys.exit("STOP: census differs from the delivered QA:\n  " + "\n  ".join(problems))
    print(f"census reproduced exactly: N={n:,}", flush=True)

    # ---- global hash multiplicity (QMS #93: a per-day counter is not global uniqueness)
    tx_mult = Counter(t for t in rows["tx"] if t is not None)
    multi = {k: v for k, v in tx_mult.items() if v > 1}

    # ---- sidecar status per row, QA definition: (cid, hash) WS rows vs sidecar rows over all files
    ws_count = Counter((rows["cid"][i], rows["tx"][i]) for i in range(n) if rows["tx"][i] is not None)
    sc = sidecar_counts(side_files, set(cids))
    status = []
    for i in range(n):
        t = rows["tx"][i]
        if t is None:
            status.append("null_tx")
            continue
        k_sc = sc.get((cids[rows["cid"][i]], t), 0)
        if k_sc == 0:
            status.append("ws_only")
        elif ws_count[(rows["cid"][i], t)] == 1 and k_sc == 1:
            status.append("shared_1to1")
        else:
            status.append("ambiguous")
    st = Counter(status)
    st_side = Counter((status[i], rows["side"][i]) for i in range(n))
    sc_problems = []
    for k in ("shared_1to1", "ws_only", "ambiguous", "null_tx"):
        if st[k] != CENSUS[k]:
            sc_problems.append(f"{k}: {st[k]} != {CENSUS[k]}")
    if st_side[("ambiguous", "BUY")] != CENSUS["ambiguous_BUY"] or st_side[("ambiguous", "SELL")] != CENSUS["ambiguous_SELL"]:
        sc_problems.append(f"ambiguous BUY/SELL {st_side[('ambiguous', 'BUY')]}/{st_side[('ambiguous', 'SELL')]}")
    if sc_problems:
        sys.exit("STOP: sidecar status differs from the delivered QA:\n  " + "\n  ".join(sc_problems))
    print(f"sidecar status reproduced: {dict(st)}", flush=True)

    # ---- samples (hash-rank SRS), fixed before any receipt is requested
    names = [f["name"] for f in rec_files]
    ident = lambda i: (names[rows["file"][i]], rows["line"][i])  # noqa: E731
    r_idx = [i for _, i in heapq.nsmallest(N_R, ((rank_key("R", *ident(i)), i) for i in range(n)))]
    r_set = set(r_idx)
    s_idx = [i for _, i in heapq.nsmallest(N_S, ((rank_key("S", *ident(i)), i) for i in range(n)
                                                  if rows["side"][i] == "SELL" and i not in r_set))]
    rs = r_set | set(s_idx)
    d_idx = []
    for sd in ("BUY", "SELL"):
        elig = [i for i in range(n) if status[i] == "ambiguous" and rows["side"][i] == sd and i not in rs]
        d_idx += [i for _, i in heapq.nsmallest(N_D_PER_SIDE, ((rank_key(f"D-{sd}", *ident(i)), i) for i in elig))]
    sample = [("R", i) for i in r_idx] + [("S", i) for i in s_idx] + [("D", i) for i in d_idx]
    assert len({i for _, i in sample}) == len(sample), "a frame row was drawn twice"

    # ---- pass 2: full fields of the sampled rows only
    want = defaultdict(dict)
    for smp, i in sample:
        want[rows["file"][i]][rows["line"][i]] = (smp, i)
    excluded = {}
    with open(LEDGER_WINDOWS, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            excluded[r["cid"]] = r["excluded_window"]
    full = []
    for fi in sorted(want):
        need = want[fi]
        with gzip.open(ARCHIVE / names[fi], "rb") as fh:
            for lineno, raw in enumerate(fh, 1):
                if lineno not in need:
                    continue
                o = json.loads(raw)
                r = o["raw"]
                smp, i = need[lineno]
                full.append({
                    "case_id": case_id_of(names[fi], lineno), "sample": smp,
                    "recorder_file": names[fi], "line": lineno, "file_date": rec_files[fi]["date"],
                    "cid": o["cid"], "wts": o.get("wts"), "slug": o.get("slug"), "leg": o.get("leg"),
                    "token": o.get("tok"), "side": o.get("side"), "raw_side": r.get("side"),
                    "raw_size": r.get("size"), "raw_price": r.get("price"), "raw_timestamp": r.get("timestamp"),
                    "raw_asset_id": r.get("asset_id"), "raw_transaction_hash": r.get("transaction_hash"),
                    "tx": o.get("tx"), "px": o.get("px"), "sz": o.get("sz"), "t_receipt": o.get("t"),
                    "exch_ms": o.get("exch"), "sidecar_status": status[i],
                    "tx_multiplicity_in_frame": tx_mult.get(rows["tx"][i], 0) if rows["tx"][i] is not None else 0,
                    "era_venue": ("pre_0920" if (o.get("exch") or 0) < ERA_SPLIT_MS else "from_0920"),
                    "trade_price_band": price_band(o.get("px")),
                    "window_excluded_by_e1": excluded.get(o["cid"], "unknown")})
                if len(need) == sum(1 for x in full if x["recorder_file"] == names[fi]):
                    break
    if len(full) != len(sample):
        sys.exit(f"STOP: pass 2 recovered {len(full)} of {len(sample)} sampled rows")
    full.sort(key=lambda x: ({"R": 0, "S": 1, "D": 2}[x["sample"]], x["recorder_file"], x["line"]))

    # ---- write: sealed full sample, label-blind case list, census (before any receipt request)
    SEALED.mkdir(parents=True, exist_ok=True)
    cols = list(full[0])
    buf = [",".join(cols)]
    for x in full:
        buf.append(",".join(_csv_cell(x[c]) for c in cols))
    data = ("\n".join(buf) + "\n").encode("utf-8")
    (SEALED / "sample_full.csv").write_bytes(data)
    full_sha = sha256_bytes(data)
    blind = sorted(({"case_id": x["case_id"], "tx": x["tx"], "token": x["token"]} for x in full),
                   key=lambda c: c["case_id"])
    blind_sha = write_json(BLIND / "cases.json", blind)
    out = {
        "generated_utc": now_utc(), "python": platform.python_version(), "script_sha256": sha256_file(Path(__file__)),
        "plan": "QMS #93 (AGREE WITH CHANGES), operator directive 2026-10-08",
        "pins": {"SHA256SUMS_canonical": SHA256SUMS_PIN, "input_manifest_canonical": MANIFEST_PIN,
                 "files_verified_raw_sha256": checked},
        "census": {k: census[k] for k in ("N", "BUY", "SELL", "BUY_UP", "BUY_DN", "SELL_UP", "SELL_DN")},
        "census_daily": {d: dict(sorted(c.items())) for d, c in sorted(daily.items())},
        "census_reproduces_qa": True,
        "normalisation_differences": dict(norm_fail), "pm_trade_reject_rows": rejects,
        "sidecar_status": dict(st), "sidecar_status_by_side": {f"{a}|{b}": v for (a, b), v in sorted(st_side.items())},
        "hash_multiplicity": {"distinct_hashes": len(tx_mult), "hashes_with_more_than_one_row": len(multi),
                              "max_rows_per_hash": max(tx_mult.values()) if tx_mult else 0},
        "sampling": {"seed": SEED, "algorithm": SAMPLING_ALGORITHM,
                     "sizes": {"R": len(r_idx), "S": len(s_idx), "D": len(d_idx),
                               "D_BUY": sum(1 for i in d_idx if rows["side"][i] == "BUY"),
                               "D_SELL": sum(1 for i in d_idx if rows["side"][i] == "SELL")},
                     "eligible": {"S_sell_outside_R": census["SELL"] - sum(1 for i in r_idx if rows["side"][i] == "SELL")},
                     "unique_transactions": len({x["tx"] for x in full})},
        "sealed_sample_sha256": full_sha, "blind_cases_sha256": blind_sha,
        "sealed_sample_path": str(SEALED / "sample_full.csv"), "blind_cases_path": str(BLIND / "cases.json"),
    }
    write_json(OUT / "census.json", out)
    print(f"sample sealed: R={len(r_idx)} S={len(s_idx)} D={len(d_idx)}; sealed sha256 {full_sha}; "
          f"blind cases sha256 {blind_sha}", flush=True)


def _csv_cell(v) -> str:
    s = "" if v is None else str(v)
    return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n') else s


def read_sealed():
    with open(SEALED / "sample_full.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# =========================================================================== step 2: fetch
def rpc(provider: str, method: str, params, retries=4):
    """One JSON-RPC call with bounded retries on the SAME provider; returns (request, response)."""
    req = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    body = json.dumps(req).encode()
    last = None
    for k in range(retries):
        try:
            r = urllib.request.Request(provider, data=body, headers={"Content-Type": "application/json",
                                                                     "User-Agent": "task7-side-chain-check"})
            with urllib.request.urlopen(r, timeout=45) as h:
                resp = json.load(h)
            if "result" in resp and resp["result"] is not None:
                return req, resp
            last = resp
        except Exception as e:  # noqa: BLE001 -- recorded, never silently skipped
            last = {"exception": str(e)[:300]}
        time.sleep(1.0 * (k + 1))
    return req, {"failed": True, "last": last}


def fetch_receipt(tx: str):
    p = RECEIPTS / f"{tx}.json"
    if p.exists():
        return read_json(p)
    attempts = []
    for prov in PROVIDERS:
        req, resp = rpc(prov, "eth_getTransactionReceipt", [tx])
        attempts.append({"provider": prov, "ok": not resp.get("failed")})
        if not resp.get("failed"):
            obj = {"tx": tx, "provider": prov, "fetched_utc": now_utc(), "request": req, "response": resp,
                   "attempts": attempts}
            write_json(p, obj)
            return obj
    obj = {"tx": tx, "failed": True, "fetched_utc": now_utc(), "attempts": attempts, "last": resp}
    write_json(RUN_DIR / "failures" / f"{tx}.json", obj)
    return obj


def fetch_block(num_hex: str):
    p = BLOCKS / f"{int(num_hex, 16)}.json"
    if p.exists():
        return read_json(p)
    for prov in PROVIDERS:
        req, resp = rpc(prov, "eth_getBlockByNumber", [num_hex, False])
        if not resp.get("failed"):
            obj = {"block": int(num_hex, 16), "provider": prov, "fetched_utc": now_utc(), "request": req,
                   "response": resp}
            write_json(p, obj)
            return obj
    return {"block": int(num_hex, 16), "failed": True}


def fetch(args):
    cases = read_json(BLIND / "cases.json")
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    BLOCKS.mkdir(parents=True, exist_ok=True)
    chain = {}
    for prov in PROVIDERS:
        _, resp = rpc(prov, "eth_chainId", [])
        chain[prov] = None if resp.get("failed") else int(resp["result"], 16)
    if chain[PROVIDERS[0]] != CHAIN_ID:
        sys.exit(f"STOP: primary provider chain id {chain}")
    txs = sorted({c["tx"] for c in cases})
    print(f"fetching {len(txs)} receipts ...", flush=True)
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        done = 0
        for _ in ex.map(fetch_receipt, txs):
            done += 1
            if done % 200 == 0:
                print(f"  {done}/{len(txs)}", flush=True)
    problems, blocks = [], set()
    for tx in txs:
        p = RECEIPTS / f"{tx}.json"
        if not p.exists():
            problems.append({"tx": tx, "problem": "receipt_not_fetched"})
            continue
        res = read_json(p)["response"]["result"]
        if res.get("transactionHash", "").lower() != tx:
            problems.append({"tx": tx, "problem": "returned_hash_differs"})
        if any(lg.get("transactionHash", "").lower() != tx or lg.get("blockHash") != res.get("blockHash")
               for lg in res.get("logs", [])):
            problems.append({"tx": tx, "problem": "log_membership"})
        blocks.add(res["blockNumber"])
    print(f"fetching {len(blocks)} block headers ...", flush=True)
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(fetch_block, sorted(blocks)))
    for tx in txs:
        p = RECEIPTS / f"{tx}.json"
        if not p.exists():
            continue
        res = read_json(p)["response"]["result"]
        bp = BLOCKS / f"{int(res['blockNumber'], 16)}.json"
        if not bp.exists():
            problems.append({"tx": tx, "problem": "block_header_not_fetched"})
            continue
        hdr = read_json(bp)["response"]["result"]
        if hdr.get("hash") != res.get("blockHash") or hdr.get("number") != res.get("blockNumber"):
            problems.append({"tx": tx, "problem": "block_header_mismatch"})
    _, fin = rpc(PROVIDERS[0], "eth_getBlockByNumber", ["finalized", False])
    finalized = None if fin.get("failed") else int(fin["result"]["number"], 16)
    nums = sorted(int(b, 16) for b in blocks)
    code = {}
    for label, num in (("first_sampled_block", nums[0]), ("last_sampled_block", nums[-1])):
        _, resp = rpc(PROVIDERS[0], "eth_getCode", [V2_EXCHANGE, hex(num)])
        code[label] = ({"block": num, "error": resp.get("last")} if resp.get("failed") else
                       {"block": num, "bytes": (len(resp["result"]) - 2) // 2,
                        "keccak": "0x" + __import__("eth_utils").keccak(hexstr=resp["result"]).hex()})
    man = {"generated_utc": now_utc(), "chain_id_by_provider": chain, "providers": PROVIDERS,
           "finalized_head": finalized, "all_sampled_blocks_finalized": finalized is not None and nums[-1] <= finalized,
           "sampled_block_range": [nums[0], nums[-1]], "exchange_code": code,
           "receipts": {p.stem: sha256_file(p) for p in sorted(RECEIPTS.glob("*.json"))},
           "blocks": {p.stem: sha256_file(p) for p in sorted(BLOCKS.glob("*.json"))},
           "failures": sorted(p.stem for p in (RUN_DIR / "failures").glob("*.json")) if (RUN_DIR / "failures").exists() else [],
           "problems": problems}
    sha = write_json(RUN_DIR / "fetch_manifest.json", man)
    print(f"fetch manifest {sha}: {len(man['receipts'])} receipts, {len(man['blocks'])} blocks, "
          f"finalized {finalized}, problems {len(problems)}, failures {len(man['failures'])}", flush=True)


# =========================================================================== step 3: decoder A
def _words(data_hex: str):
    d = data_hex[2:] if data_hex.startswith("0x") else data_hex
    if len(d) % 64:
        return None
    return [int(d[i:i + 64], 16) for i in range(0, len(d), 64)]


def _addr(topic: str) -> str:
    return "0x" + topic[-40:].lower()


def parse_exchange_log(lg):
    """One V2 exchange OrderFilled / OrdersMatched log -> dict, or {'malformed': reason}."""
    t = [x.lower() for x in lg["topics"]]
    w = _words(lg["data"])
    li = int(lg["logIndex"], 16)
    if t[0] == TOPIC["of_v2"]:
        if len(t) != 4 or w is None or len(w) != 7:
            return {"kind": "of", "log_index": li, "malformed": "width"}
        if w[0] not in (0, 1):
            return {"kind": "of", "log_index": li, "malformed": f"side_flag_{w[0]}"}
        side = "BUY" if w[0] == 0 else "SELL"
        return {"kind": "of", "log_index": li, "order_hash": t[1], "maker": _addr(t[2]), "taker": _addr(t[3]),
                "side": side, "token": str(w[1]), "maker_amount": w[2], "taker_amount": w[3], "fee": w[4],
                "shares": w[3] if side == "BUY" else w[2]}
    if t[0] == TOPIC["om_v2"]:
        if len(t) != 3 or w is None or len(w) != 4:
            return {"kind": "om", "log_index": li, "malformed": "width"}
        if w[0] not in (0, 1):
            return {"kind": "om", "log_index": li, "malformed": f"side_flag_{w[0]}"}
        side = "BUY" if w[0] == 0 else "SELL"
        return {"kind": "om", "log_index": li, "order_hash": t[1], "owner": _addr(t[2]), "side": side,
                "token": str(w[1]), "maker_amount": w[2], "taker_amount": w[3],
                "shares": w[3] if side == "BUY" else w[2]}
    return None


def decode_receipt(result: dict) -> dict:
    """Decoder A: every exchange OrderFilled/OrdersMatched, paired into settlement groups.

    The pinned V2 source emits a terminal OrderFilled immediately followed by its OrdersMatched
    (_emitTakerFilledEvents).  A group is paired only if the log immediately before the OrdersMatched is
    an OrderFilled from the same emitter with the same order hash, owner (topic2), side, token and both
    amounts, whose taker field is the exchange.  Constituents are the exchange OrderFilled events since
    the previous OrdersMatched.  Nothing here reads a WS field."""
    logs = result.get("logs", [])
    idx = [int(lg["logIndex"], 16) for lg in logs]
    out = {"status": int(result["status"], 16), "block_number": int(result["blockNumber"], 16),
           "to": (result.get("to") or "").lower(), "n_logs": len(logs),
           "log_indices_strictly_increasing": idx == sorted(idx) and len(idx) == len(set(idx)),
           "groups": [], "unpaired_orders_matched": [], "orphan_order_filled": [], "malformed": [],
           "v1_exchange_events": 0, "other_emitter_exchange_topics": 0, "ctf": []}
    pending = []            # exchange OrderFilled events since the previous OrdersMatched
    prev = None             # the previous log (any emitter), parsed when it is a V2 exchange log
    for lg in logs:
        a = lg["address"].lower()
        t0 = lg["topics"][0].lower() if lg["topics"] else ""
        parsed = None
        if a == V2_EXCHANGE:
            parsed = parse_exchange_log(lg)
            if parsed and "malformed" in parsed:
                out["malformed"].append(parsed)
                parsed = None
        elif a == V1_EXCHANGE and t0 in (TOPIC["of_v1"], TOPIC["om_v1"]):
            out["v1_exchange_events"] += 1
        elif t0 in (TOPIC["of_v2"], TOPIC["om_v2"], TOPIC["of_v1"], TOPIC["om_v1"]):
            out["other_emitter_exchange_topics"] += 1
        elif a == CTF and t0 in (TOPIC["split"], TOPIC["merge"]):
            w = _words(lg["data"])
            out["ctf"].append({"kind": "split" if t0 == TOPIC["split"] else "merge",
                               "log_index": int(lg["logIndex"], 16),
                               "amount": w[2] if w and len(w) >= 3 else None})
        if parsed and parsed["kind"] == "of":
            pending.append(parsed)
        elif parsed and parsed["kind"] == "om":
            term = prev if (prev and prev["kind"] == "of" and prev["log_index"] == parsed["log_index"] - 1) else None
            ok = (term is not None and term["order_hash"] == parsed["order_hash"]
                  and term["maker"] == parsed["owner"] and term["taker"] == V2_EXCHANGE
                  and all(term[k] == parsed[k] for k in ("side", "token", "maker_amount", "taker_amount")))
            if not ok:                        # its fills are kept as orphans, never lent to the next group
                out["unpaired_orders_matched"].append(parsed)
                out["orphan_order_filled"] += [e["log_index"] for e in pending]
                pending = []
                prev = parsed
                continue
            cons = [e for e in pending if e is not term]
            lo = out["groups"][-1]["om_log_index"] if out["groups"] else -1
            out["groups"].append(_group(term, parsed, cons, [c for c in out["ctf"] if lo < c["log_index"] < parsed["log_index"]]))
            pending = []
        prev = parsed
    out["orphan_order_filled"] += [e["log_index"] for e in pending]
    return out


def _group(term, om, cons, ctf):
    direct, mint, merge, odd = [], [], [], []
    for e in cons:
        if e["token"] == term["token"] and e["side"] != term["side"]:
            direct.append(e)
        elif e["token"] != term["token"] and e["side"] == term["side"] == "BUY":
            mint.append(e)
        elif e["token"] != term["token"] and e["side"] == term["side"] == "SELL":
            merge.append(e)
        else:
            odd.append(e)
    splits = [c for c in ctf if c["kind"] == "split"]
    merges = [c for c in ctf if c["kind"] == "merge"]
    # route only where the constituent topology and the group-local CTF operation agree (QMS #93)
    if odd or (mint and merge):
        route = "UNKNOWN"
    elif mint:
        route = "MINT_CONTAINING" if (splits and not merges and
                                      sum(s["amount"] or 0 for s in splits) == sum(e["shares"] for e in mint)) else "UNKNOWN"
    elif merge:
        route = "MERGE_CONTAINING" if (merges and not splits and
                                       sum(m["amount"] or 0 for m in merges) == sum(e["shares"] for e in merge)) else "UNKNOWN"
    else:
        route = "DIRECT_ONLY" if (direct and not splits and not merges) else "UNKNOWN"
    return {"om_log_index": om["log_index"], "of_log_index": term["log_index"], "order_hash": term["order_hash"],
            "owner": term["maker"], "side": term["side"], "token": term["token"],
            "maker_amount": str(term["maker_amount"]), "taker_amount": str(term["taker_amount"]),
            "shares": str(term["shares"]), "fee": str(term["fee"]),
            "n_constituents": len(cons), "n_direct": len(direct), "n_mint": len(mint), "n_merge": len(merge),
            "n_unexpected": len(odd), "mixed": bool(direct and (mint or merge)), "route": route,
            "constituent_shares_equal_terminal": sum(e["shares"] for e in cons) == term["shares"],
            "constituent_tokens": sorted({e["token"] for e in cons})}


def decode(args):
    cases = read_json(BLIND / "cases.json")
    res = {}
    for c in cases:
        p = RECEIPTS / f"{c['tx']}.json"
        if not p.exists():
            res[c["case_id"]] = {"case_id": c["case_id"], "tx": c["tx"], "token": c["token"], "receipt": "missing"}
            continue
        r = read_json(p)["response"]["result"]
        d = decode_receipt(r)
        bp = BLOCKS / f"{d['block_number']}.json"
        d["block_timestamp"] = int(read_json(bp)["response"]["result"]["timestamp"], 16) if bp.exists() else None
        d["candidates"] = [g for g in d["groups"] if g["token"] == c["token"]]
        d["n_groups_total"] = len(d["groups"])
        d["constituent_only_token_hits"] = sum(1 for g in d["groups"] if c["token"] in g["constituent_tokens"])
        res[c["case_id"]] = {"case_id": c["case_id"], "tx": c["tx"], "token": c["token"], "receipt": "ok", **d}
    sha = write_json(SEALED / "decoded_A.json", res)
    n_c = Counter(len(v.get("candidates", [])) for v in res.values())
    print(f"decoder A: {len(res)} cases, candidate-count distribution {dict(sorted(n_c.items()))}; sha256 {sha}")


# =========================================================================== step 4: blind packet
def packet(args):
    man = read_json(RUN_DIR / "fetch_manifest.json")
    readme = f"""# Blind packet for decoder B (QMS #93 section 5)

Inputs (label-blind):
- cases.json: one entry per case {{case_id, tx, token}}, sorted by opaque case_id; sample membership and
  every WS field (side, size, price, sidecar status) are withheld.
- {RECEIPTS}: one file per transaction, '<tx>.json'; the JSON-RPC response is under response.result.
- {BLOCKS}: one block header per block number, '<number>.json' (response.result).
- fetch manifest: {RUN_DIR / 'fetch_manifest.json'} (chain id {CHAIN_ID}, finalized head {man['finalized_head']},
  exchange code hashes, sha256 of every receipt and header).
- Exchange allowlist: CTF Exchange V2 {V2_EXCHANGE}; pinned source {V2_SOURCE}.

Do NOT open {SEALED} (the unblinded sample and decoder A) until your output is written and hashed.

Requested output (JSON), one object per case_id:
  receipt_status, block_number, n_groups_total, and candidates = every paired terminal group of the
  case's token: of_log_index, om_log_index, order_hash, owner, side ('BUY'/'SELL'), token (decimal
  string), maker_amount, taker_amount, shares (decimal-string integers in base units), plus any
  route classification you can establish and any notes on unsupported or malformed events.
"""
    BLIND.mkdir(parents=True, exist_ok=True)
    (BLIND / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    print(f"packet README written; cases sha256 {sha256_file(BLIND / 'cases.json')}")


# =========================================================================== step 5: compare A with B
CAND_FIELDS = ("of_log_index", "om_log_index", "order_hash", "owner", "side", "token",
               "maker_amount", "taker_amount", "shares")


def _norm_cand(c):
    return tuple(str(c.get(k)).lower() for k in CAND_FIELDS)


def compare(args):
    a = read_json(SEALED / "decoded_A.json")
    b = read_json(Path(args.decoder_b))
    if isinstance(b, list):
        b = {x["case_id"]: x for x in b}
    diffs = []
    for cid, ra in sorted(a.items()):
        rb = b.get(cid)
        if rb is None:
            diffs.append({"case_id": cid, "field": "missing_in_B"})
            continue
        if ra.get("receipt") == "ok":
            for k in ("status", "block_number", "n_groups_total"):
                kb = {"status": "receipt_status"}.get(k, k)
                if str(ra.get(k)) != str(rb.get(kb)):
                    diffs.append({"case_id": cid, "field": k, "A": ra.get(k), "B": rb.get(kb)})
        ca = sorted(_norm_cand(c) for c in ra.get("candidates", []))
        cb = sorted(_norm_cand(c) for c in rb.get("candidates", []))
        if ca != cb:
            diffs.append({"case_id": cid, "field": "candidates", "A": ca, "B": cb})
    extra = sorted(set(b) - set(a))
    res = {"generated_utc": now_utc(), "decoder_A_sha256": sha256_file(SEALED / "decoded_A.json"),
           "decoder_B_path": str(args.decoder_b), "decoder_B_sha256": sha256_file(Path(args.decoder_b)),
           "cases_A": len(a), "cases_B": len(b), "cases_only_in_B": extra,
           "field_differences": diffs, "decoders_agree": not diffs and not extra}
    write_json(OUT / "decoder_comparison.json", res)
    print(f"decoder comparison: {len(diffs)} differences, {len(extra)} extra cases in B; agree={res['decoders_agree']}")


# =========================================================================== step 6: match, verdict
def size_units(raw_size: str):
    """Raw WS size string -> integer base units, or None when not integral at six decimals."""
    try:
        q = Decimal(raw_size) * SHARE_UNITS
    except Exception:  # noqa: BLE001
        return None
    return int(q) if q == q.to_integral_value() else None


def match_case(case: dict, dec: dict) -> dict:
    """Frozen matching rule (QMS #93 section 4).  The WS side is read only AFTER a candidate is fixed."""
    out = {"case_id": case["case_id"], "sample": case["sample"], "ws_side": case["side"]}
    if dec.get("receipt") != "ok":
        return {**out, "outcome": "UNRESOLVED", "reason": "receipt_missing"}
    if dec["status"] != 1:
        return {**out, "outcome": "UNRESOLVED", "reason": "receipt_reverted"}
    cands = dec["candidates"]
    out["n_candidates"] = len(cands)
    units = size_units(case["raw_size"])
    out["ws_size_units"] = units
    if not cands:
        reason = "no_terminal_for_token"
        if dec["v1_exchange_events"] or dec["other_emitter_exchange_topics"]:
            reason = "unsupported_emitter"
        elif dec["unpaired_orders_matched"] or dec["malformed"]:
            reason = "unpaired_or_malformed_exchange_events"
        elif dec.get("constituent_only_token_hits"):
            reason = "token_only_in_constituents"
        return {**out, "outcome": "UNRESOLVED", "reason": reason}
    if units is None:
        return {**out, "outcome": "UNRESOLVED", "reason": "ws_size_not_integral_at_six_decimals"}
    if len(cands) == 1:
        c, join = cands[0], "single_candidate"
        if int(c["shares"]) != units:
            return {**out, "outcome": "UNRESOLVED", "reason": "single_candidate_size_mismatch",
                    "chain_shares": c["shares"], "chain_side_diagnostic": c["side"],
                    "size_delta_units": int(c["shares"]) - units}
    else:
        hits = [c for c in cands if int(c["shares"]) == units]
        if len(hits) != 1:
            return {**out, "outcome": "UNRESOLVED", "reason": "multiple_candidates" if hits else "no_candidate_with_ws_size",
                    "candidate_shares": [c["shares"] for c in cands]}
        c, join = hits[0], "amount_disambiguated"
    out.update({"join": join, "chain_side": c["side"], "chain_shares": c["shares"], "route": c["route"],
                "mixed": c["mixed"], "om_log_index": c["om_log_index"], "order_hash": c["order_hash"],
                "gross_amount_ratio": (int(c["maker_amount"]) / int(c["taker_amount"]) if c["side"] == "BUY"
                                       else int(c["taker_amount"]) / int(c["maker_amount"]))
                if int(c["maker_amount"]) and int(c["taker_amount"]) else None,
                "block_minus_venue_s": (dec["block_timestamp"] - float(case["raw_timestamp"]) / 1000.0)
                if dec.get("block_timestamp") and case.get("raw_timestamp") else None})
    out["outcome"] = "AGREE" if c["side"] == case["side"] else "DISAGREE"
    return out


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [c - h, c + h]


def cp_upper(x, n, alpha=0.05):
    """One-sided exact (Clopper-Pearson) upper bound for x events in n."""
    from scipy.stats import beta
    if n == 0:
        return None
    return 1.0 if x >= n else float(beta.ppf(1 - alpha, x + 1, n - x))


def confirm_second_provider(tx: str) -> dict:
    """Re-fetch a receipt from the second provider and compare its logs with the cached copy."""
    cached = read_json(RECEIPTS / f"{tx}.json")["response"]["result"]
    req, resp = rpc(PROVIDERS[1], "eth_getTransactionReceipt", [tx])
    if resp.get("failed"):
        return {"provider": PROVIDERS[1], "ok": False}
    r = resp["result"]
    same = (r.get("blockHash") == cached.get("blockHash") and r.get("status") == cached.get("status")
            and [(lg["logIndex"], lg["address"], lg["topics"], lg["data"]) for lg in r["logs"]]
            == [(lg["logIndex"], lg["address"], lg["topics"], lg["data"]) for lg in cached["logs"]])
    write_json(RUN_DIR / "second_provider" / f"{tx}.json", {"provider": PROVIDERS[1], "fetched_utc": now_utc(),
                                                            "request": req, "response": resp})
    return {"provider": PROVIDERS[1], "ok": True, "identical_logs_status_block": same}


def match(args):
    cmp_path = OUT / "decoder_comparison.json"
    if not cmp_path.exists():
        sys.exit("STOP: run compare first (decoder B must be frozen before unblinding)")
    agree_dec = read_json(cmp_path)["decoders_agree"]
    cases = read_sealed()
    dec = read_json(SEALED / "decoded_A.json")
    rows = [match_case(c, dec[c["case_id"]]) for c in cases]
    by_id = {c["case_id"]: c for c in cases}
    for r in rows:
        c = by_id[r["case_id"]]
        r.update({k: c[k] for k in ("recorder_file", "line", "file_date", "leg", "era_venue", "sidecar_status",
                                    "trade_price_band", "window_excluded_by_e1", "tx", "raw_size", "raw_price")})
        if r["outcome"] == "DISAGREE" or r.get("reason") in ("receipt_missing", "receipt_reverted"):
            r["second_provider"] = confirm_second_provider(c["tx"]) if r.get("reason") != "receipt_missing" else None
    # ---- tables
    def tab(sub):
        cnt = Counter(r["outcome"] for r in sub)
        return {"selected": len(sub), "resolved": cnt["AGREE"] + cnt["DISAGREE"], "AGREE": cnt["AGREE"],
                "DISAGREE": cnt["DISAGREE"], "UNRESOLVED": cnt["UNRESOLVED"],
                "unresolved_reasons": dict(Counter(r.get("reason") for r in sub if r["outcome"] == "UNRESOLVED"))}
    samples = {s: [r for r in rows if r["sample"] == s] for s in ("R", "S", "D")}
    out = {"generated_utc": now_utc(), "script_sha256": sha256_file(Path(__file__)),
           "census_sha256": sha256_file(OUT / "census.json"),
           "decoder_comparison_sha256": sha256_file(cmp_path), "decoders_agree": agree_dec,
           "by_sample": {s: tab(v) for s, v in samples.items()}, "breakdowns": {}}
    for s, v in samples.items():
        out["breakdowns"][s] = {dim: {str(k): tab([r for r in v if r.get(dim) == k])
                                      for k in sorted({r.get(dim) for r in v}, key=str)}
                                for dim in ("ws_side", "leg", "era_venue", "sidecar_status", "file_date",
                                            "trade_price_band", "join")}
        out["breakdowns"][s]["route"] = dict(Counter(r.get("route", "unresolved") for r in v))
    # ---- R: paired table, buy shares, bounds
    R = samples["R"]
    paired = Counter((r["ws_side"], r.get("chain_side", "UNRESOLVED")) for r in R)
    n_r, u_r = len(R), sum(1 for r in R if r["outcome"] == "UNRESOLVED")
    b_r = sum(1 for r in R if r.get("chain_side") == "BUY" and r["outcome"] != "UNRESOLVED")
    ws_buy = sum(1 for r in R if r["ws_side"] == "BUY")
    out["R"] = {"paired_ws_vs_chain": {f"{a}|{b}": v for (a, b), v in sorted(paired.items())},
                "ws_buy_share": ws_buy / n_r, "ws_buy_wilson95": wilson(ws_buy, n_r),
                "chain_buy_identification_range": [b_r / n_r, (b_r + u_r) / n_r],
                "chain_buy_confidence_envelope": [wilson(b_r, n_r)[0], wilson(b_r + u_r, n_r)[1]],
                "chain_buy_wilson95_if_all_resolved": wilson(b_r, n_r) if u_r == 0 else None,
                "chain_buy_resolved_only": {"share": b_r / (n_r - u_r) if n_r > u_r else None,
                                            "denominator": n_r - u_r, "wilson95": wilson(b_r, n_r - u_r)},
                "note": "the interval is an approximate sampling interval for the captured notification frame "
                        "(sampling without replacement from a finite archive); comparison with the frame's 89.6% is descriptive"}
    def bound(sub):
        d = sum(1 for r in sub if r["outcome"] == "DISAGREE")
        u = sum(1 for r in sub if r["outcome"] == "UNRESOLVED")
        n = len(sub)
        return {"n_selected": n, "disagree": d, "unresolved": u,
                "upper95_resolved_only": cp_upper(d, n - u) if u == 0 else None,
                "upper95_unresolved_as_errors": cp_upper(d + u, n)}
    sells = [r for r in R if r["ws_side"] == "SELL"] + samples["S"]
    out["error_bounds_one_sided_95"] = {
        "overall_from_R": bound(R), "BUY_labelled_from_R": bound([r for r in R if r["ws_side"] == "BUY"]),
        "SELL_labelled_from_R_and_S": bound(sells),
        "note": "individual one-sided 95% Clopper-Pearson bounds for notification proportions; binomial approximation "
                "to sampling without replacement; D excluded; not bounds on window-weighted E1 means"}
    # ---- verdict (QMS #93 section 6)
    dis = sum(1 for r in rows if r["outcome"] == "DISAGREE")
    u_ok = all(sum(1 for r in samples[s] if r["outcome"] == "UNRESOLVED") <= 10 for s in ("R", "S"))
    if not agree_dec:
        verdict = "INCONCLUSIVE"
    elif dis:
        verdict = "FAIL"
    elif not u_ok:
        verdict = "INCONCLUSIVE"
    else:
        verdict = "PASS"
    out["verdict"] = verdict
    out["verdict_rule"] = ("PASS: decoders agree, zero DISAGREE in R, S and D, UNRESOLVED <= 10 in each of R and S; "
                           "FAIL: any confirmed DISAGREE; INCONCLUSIVE otherwise (QMS #93 section 6)")
    write_json(OUT / "result.json", out)
    with open(OUT / "cases.csv", "w", encoding="utf-8", newline="\n") as f:
        cols = sorted({k for r in rows for k in r})
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in r.items()})
    print(json.dumps({"verdict": verdict, "by_sample": out["by_sample"]}, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("frame"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("fetch"); p.add_argument("--workers", type=int, default=4)
    sub.add_parser("decode")
    sub.add_parser("packet")
    p = sub.add_parser("compare"); p.add_argument("--decoder-b", required=True)
    sub.add_parser("match")
    a = ap.parse_args(argv)
    {"frame": frame, "fetch": fetch, "decode": decode, "packet": packet, "compare": compare, "match": match}[a.cmd](a)


if __name__ == "__main__":
    main()
