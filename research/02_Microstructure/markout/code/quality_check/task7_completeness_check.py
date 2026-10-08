"""task7_completeness_check.py -- chain-originated check for trades missing from the task-7 WS capture.

Design: QMS #96 (Astra, AGREE WITH CHANGES; replacements A-H), operator directive 2026-10-08 ("Then please
check for completeness. Have Astra look at it as well and have it Approve this completeness check.").

The side check (task7_side_chain_check.py) started from recorded notifications and could not see trades the
capture never delivered.  This check starts from the chain: for sampled 15-minute windows it enumerates every
exchange settlement event of the window's two tokens and looks each one up in the recording, and the reverse.

Steps (run from the task folder, in order):
  frame    verify pins; establish the schema-3 archive span; build the frame of nominal windows wholly inside
           it (no E1 exclusions); assert one cid per 900-s slot and stable distinct token pairs; draw R (60,
           hash-rank, seed 20261009) and the targeted diagnostic T (5); seal frame, sample and rules.
  fetch    chain id and finalized head at both providers; token pairs re-derived from the CTF contract;
           block bracketing of [wts-120, wts+1020] by header time; address-free eth_getLogs for the three
           settlement topics from provider A (chunks <= 250 blocks) and provider B (chunks <= 100 blocks);
           full normalized log-set comparison; headers of every block holding a selected-token event.
  decode   decoder A: terminal settlement groups of the selected tokens, emitter inventory and censuses
           (label-blind: reads only the sealed sample's token pairs, raw logs and headers).
  packet   the blind packet README for the independent decoder B.
  compare  decoder A versus decoder B (--decoder-b PATH), every field and event identity.
  match    links chain groups to WS notifications by (tx, token) only, confirms absences with receipts from
           both providers, runs the reverse and sidecar diagnostics, and writes the per-group linkage.
  stats    ratio estimator, identification range, window bootstrap, breakdowns, BUY-share cohort, timing
           association, conclusion label.

Never consulted to decide presence or to choose a candidate: side, size, price.  The conclusion labels are
factual (QMS #96 G); no materiality threshold is applied.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import gzip
import hashlib
import json
import platform
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task7_side_chain_check as sc  # noqa: E402  (pins, archive verification, RPC, topics)

TASK = Path(__file__).resolve().parents[2]
OUT = TASK / "outputs" / "quality_check" / "completeness_check"
RUN_DIR = Path(r"C:/polybot_recorder/task7_runs/completeness_check_2026-10-08")
SEALED = RUN_DIR / "sealed"
RAW = RUN_DIR / "raw_logs"
HEADERS = RUN_DIR / "headers"
RECEIPTS = RUN_DIR / "receipts"
BLIND = RUN_DIR / "blind_packet"
QA_DIR = TASK / "outputs" / "quality_check" / "qa"
SESSION_LEDGER = QA_DIR / "session_ledger.csv"
LEDGER_WINDOWS = TASK / "outputs" / "measurement" / "csv" / "ledger_windows.csv"

# ---- QMS #96 fixed parameters
SPAN_START_UTC, SPAN_END_UTC = "2026-09-16T10:40:27.392214Z", "2026-10-04T16:15:01.366316Z"
FRAME_SIZE, RETAINED_IN_FRAME, EXCLUDED_IN_FRAME = 1750, 1737, 13
SEED_R, N_R, N_T = 20261009, 60, 5
SEED_BOOT, N_BOOT = 20261010, 10_000
WINDOW_S, CORE_MARGIN_S, PAD_S = 900, 10, 120
ASSOC_S = 30                                     # +-30 s timing-association window (QMS #96 F)
PROVIDER_A = "https://polygon.gateway.tenderly.co"
PROVIDERS_B = ["https://polygon.drpc.org", "https://rpc-mainnet.matic.quiknode.pro",
               "https://polygon-mainnet.gateway.tatum.io"]
CHUNK_A, CHUNK_B = 250, 100
SUSPICIOUS_CAP = 10_000                          # a response this large is split and re-requested
INVENTORY_TOPICS = [sc.TOPIC["om_v2"], sc.TOPIC["om_v1"], sc.TOPIC["of_v1"]]
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
TTE_BANDS = [(0, 180), (180, 480), (480, 900)]   # settlement-clock seconds left, E1's three bands
EARLIER_PROBES = ("2026-10-08, before the frame was sealed: eth_getLogs probes of blocks 94,000,000-94,000,249 "
                  "and 94,500,000-94,500,024 (volume, range limits, topic-only support across public endpoints) and "
                  "one eth_call pair on the CTF contract for window 1790380800; none selected or examined a sampled window.")


def iso_to_epoch(s: str) -> float:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()


def gz_json_write(p: Path, obj) -> str:
    p.parent.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(json.dumps(obj, sort_keys=True).encode("utf-8"), mtime=0)
    p.write_bytes(data)
    return sc.sha256_bytes(data)


def gz_json_read(p: Path):
    return json.loads(gzip.decompress(p.read_bytes()).decode("utf-8"))


# =========================================================================== frame
def scan_lifecycle(rec_files):
    """One pass over the 22 files: token pairs from feed_start / pm_subscribe, global row-time extrema, and the
    connection events of every feed."""
    feed_start = defaultdict(list)       # cid -> [(tokens_up_dn, window_ts, t, file)]
    subscribe = defaultdict(list)        # cid -> [tokens]
    events = defaultdict(list)           # feed -> [(t, ev)]
    tmin, tmax = None, None
    for f in rec_files:
        with gzip.open(sc.ARCHIVE / f["name"], "rb") as fh:
            for raw in fh:
                if b'"ev"' not in raw:
                    # data rows: only their receipt time matters here
                    i = raw.find(b'"t":')
                    if i >= 0:
                        j = raw.find(b",", i)
                        try:
                            t = float(raw[i + 4:j])
                        except ValueError:
                            continue
                        tmin = t if tmin is None or t < tmin else tmin
                        tmax = t if tmax is None or t > tmax else tmax
                    continue
                o = json.loads(raw)
                t = o.get("t")
                if isinstance(t, (int, float)):
                    tmin = t if tmin is None or t < tmin else tmin
                    tmax = t if tmax is None or t > tmax else tmax
                ev = o.get("ev")
                if ev == "feed_start":
                    feed_start[o["cid"]].append((tuple(o.get("tokens_up_dn") or ()), o.get("window_ts"), t, f["name"]))
                elif ev == "pm_subscribe" and o.get("cid"):
                    subscribe[o["cid"]].append(tuple(o.get("tokens") or ()))
                if o.get("feed") and ev in ("ws_reconnect", "force_reconnect", "ws_error", "ws_close", "ws_open",
                                            "pm_subscribe", "feed_start", "window_reap"):
                    events[o["feed"]].append((t, ev))
        print(f"  lifecycle scan {f['name']}", flush=True)
    return feed_start, subscribe, events, tmin, tmax


def qa_per_window():
    out = {}
    for p in sorted(QA_DIR.glob("qa_2026*.json")):
        for w in sc.read_json(p)["4_cross_source"]["per_window"]:
            if w["cid"] in out:
                raise SystemExit(f"STOP: cid {w['cid']} reported by two QA days")
            out[w["cid"]] = {"wts": w["wts"], "sc_only_within_rows": w["sc_only_within_ws_coverage"],
                             "first_ws_t": w["first_ws_t"], "last_ws_t": w["last_ws_t"],
                             "silences": w["genuine_book_silences_gt_threshold"]}
    return out


def frame(args):
    if (SEALED / "sample.json").exists() and not args.force:
        sys.exit("STOP: the sample is sealed and is never redrawn (QMS #96 A).")
    rec_files, side_files, checked = sc.verify_pins()
    # ---- archive span: session ledger, checked against the raw records
    with open(SESSION_LEDGER, encoding="utf-8", newline="") as f:
        sess = [r for r in csv.DictReader(f) if r["schema_version"] == "3"]
    span = (min(r["first_row_utc"] for r in sess), max(r["last_row_utc"] for r in sess))
    if span != (SPAN_START_UTC, SPAN_END_UTC):
        sys.exit(f"STOP: session-ledger span {span} != QMS #96 {SPAN_START_UTC, SPAN_END_UTC}")
    feed_start, subscribe, events, tmin, tmax = scan_lifecycle(rec_files)
    s0, s1 = iso_to_epoch(SPAN_START_UTC), iso_to_epoch(SPAN_END_UTC)
    if abs(tmin - s0) > 1e-5 or abs(tmax - s1) > 1e-5:
        sys.exit(f"STOP: raw row-time extrema {tmin}, {tmax} != span {s0}, {s1}")
    # ---- frame: nominal windows wholly inside the span, E1 exclusions NOT applied
    with open(LEDGER_WINDOWS, encoding="utf-8", newline="") as f:
        ledger = [(int(r["wts"]), r["cid"], r["excluded_window"] == "1") for r in csv.DictReader(f)]
    slots = Counter(w for w, _, _ in ledger)
    if any(v != 1 for v in slots.values()) or len({c for _, c, _ in ledger}) != len(ledger):
        sys.exit("STOP: a 900-s slot or a cid occurs twice in the window ledger")
    ws_sorted = sorted(slots)
    grid_gaps = [b - a for a, b in zip(ws_sorted, ws_sorted[1:]) if b - a != WINDOW_S]
    if grid_gaps:
        sys.exit(f"STOP: window grid has gaps {grid_gaps[:5]}")
    frame_rows = sorted((w, c, x) for w, c, x in ledger if w >= s0 and w + WINDOW_S <= s1)
    outside = sorted((w, c) for w, c, _ in ledger if not (w >= s0 and w + WINDOW_S <= s1))
    n_ret = sum(1 for _, _, x in frame_rows if not x)
    if (len(frame_rows), n_ret, len(frame_rows) - n_ret) != (FRAME_SIZE, RETAINED_IN_FRAME, EXCLUDED_IN_FRAME):
        sys.exit(f"STOP: frame {len(frame_rows)} / retained {n_ret} differs from QMS #96 (1,750 / 1,737 / 13)")
    # ---- token pairs: stable and distinct across every feed_start / pm_subscribe of the cid
    tokens, mapping_problems = {}, {}
    for w, c, _ in frame_rows:
        fs = {t for t, *_ in feed_start.get(c, [])}
        sub = {t for t in subscribe.get(c, [])}
        wts_seen = {x[1] for x in feed_start.get(c, [])}
        if len(fs) != 1 or wts_seen != {w}:
            mapping_problems[c] = f"feed_start token pairs {sorted(fs)} window_ts {sorted(wts_seen)}"
            continue
        pair = next(iter(fs))
        if len(pair) != 2 or pair[0] == pair[1] or (sub and any(set(s) != set(pair) for s in sub)):
            mapping_problems[c] = f"pair {pair} subscribe {sorted(sub)}"
            continue
        tokens[c] = pair
    # ---- samples
    qa = qa_per_window()
    keyed = sorted((hashlib.sha256(f"{SEED_R}|R|{w}|{c}".encode()).hexdigest(), w, c) for w, c, _ in frame_rows)
    R = [(k, w, c) for k, w, c in keyed[:N_R]]
    r_cids = {c for _, _, c in R}
    retained = {c: not x for _, c, x in frame_rows}
    t_pool = sorted(((-qa[c]["sc_only_within_rows"], w, c) for w, c, x in frame_rows if not x and c not in r_cids))
    T = [(w, c, -k) for k, w, c in t_pool[:N_T]]
    sample = {
        "R": [{"rank": i, "key": k, "wts": w, "cid": c, "retained": retained[c],
               "tokens_up_dn": list(tokens.get(c, ())), "mapping_problem": mapping_problems.get(c)}
              for i, (k, w, c) in enumerate(R)],
        "T": [{"wts": w, "cid": c, "retained": True, "qa_sc_only_within_rows": n,
               "tokens_up_dn": list(tokens.get(c, ())), "mapping_problem": mapping_problems.get(c)}
              for w, c, n in T],
    }
    rules = {"core_interval": "C_w = [wts + 10, wts + 890), half-open, by checked block timestamp (QMS #96 D)",
             "nominal_interval": "[wts, wts + 900), with edge strips [wts, wts+10) and [wts+890, wts+900) reported separately",
             "pull_interval": "blocks bracketing [wts - 120, wts + 1020] by header time (retrieval context, not a lag bound)",
             "providers": {"A": PROVIDER_A, "B": PROVIDERS_B}, "chunks": {"A": CHUNK_A, "B": CHUNK_B},
             "topics": INVENTORY_TOPICS, "linkage": "(asset ledger, cid, tx hash, token); never side, size or price",
             "bootstrap": {"seed": SEED_BOOT, "replicates": N_BOOT, "unit": "window"},
             "R_selection": f"sha256('{SEED_R}|R|<wts>|<cid>') hex, ascending; ties by (wts, cid); first {N_R}",
             "T_selection": "retained windows outside R, by QA sc_only_within_ws_coverage rows descending, ties (wts, cid); first 5",
             "earlier_chain_requests": EARLIER_PROBES}
    seal = {"generated_utc": sc.now_utc(), "python": platform.python_version(),
            "script_sha256": sc.sha256_file(Path(__file__)), "plan": "QMS #96 AGREE WITH CHANGES",
            "files_verified": checked, "span": {"start": SPAN_START_UTC, "end": SPAN_END_UTC, "raw_tmin": tmin, "raw_tmax": tmax},
            "frame": {"windows": len(frame_rows), "retained": n_ret, "excluded": len(frame_rows) - n_ret,
                      "outside_span": [{"wts": w, "cid": c} for w, c in outside], "grid": "one cid per 900-s slot, no gaps"},
            "token_mapping_problems": mapping_problems, "rules": rules}
    frame_sha = sc.write_json(SEALED / "frame.json", [{"wts": w, "cid": c, "retained": not x, "tokens_up_dn": list(tokens.get(c, ())),
                                                       "qa_sc_only_within_rows": qa[c]["sc_only_within_rows"]} for w, c, x in frame_rows])
    sample_sha = sc.write_json(SEALED / "sample.json", {**sample, "rules": rules})
    seal.update({"frame_sha256": frame_sha, "sample_sha256": sample_sha})
    # connection events of the sampled feeds, for the timing diagnostic (stored now, used only after matching)
    feeds = {f"PM:btc-updown-15m-{x['wts']}": x["cid"] for x in sample["R"] + sample["T"]}
    sc.write_json(SEALED / "feed_events.json", {f: sorted(events.get(f, []), key=lambda e: e[0]) for f in feeds})
    sc.write_json(OUT / "frame_seal.json", seal)
    print(f"frame sealed: {len(frame_rows)} windows ({n_ret} retained); R {len(R)} ({sum(1 for x in sample['R'] if x['retained'])} retained), "
          f"T {len(T)}; mapping problems {len(mapping_problems)}; sample sha256 {sample_sha}")


# =========================================================================== fetch
def header(n: int, provider=PROVIDER_A):
    p = HEADERS / f"{n}.json"
    if p.exists() and provider == PROVIDER_A:
        return sc.read_json(p)["response"]["result"]
    req, resp = sc.rpc(provider, "eth_getBlockByNumber", [hex(n), False])
    if resp.get("failed"):
        raise RuntimeError(f"header {n} unavailable from {provider}")
    if provider == PROVIDER_A:
        sc.write_json(p, {"provider": provider, "fetched_utc": sc.now_utc(), "request": req, "response": resp})
    return resp["result"]


def block_at_or_before(ts: float, guess: int) -> int:
    """Largest block number whose header timestamp <= ts (binary search on provider A headers)."""
    lo, hi = guess - 600, guess + 600
    while int(header(lo)["timestamp"], 16) > ts:
        lo -= 600
    while int(header(hi)["timestamp"], 16) <= ts:
        hi += 600
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if int(header(mid)["timestamp"], 16) <= ts:
            lo = mid
        else:
            hi = mid
    return lo


def get_logs(provider, frm, to, tag, depth=0):
    """Address-free eth_getLogs for the inventory topics over [frm, to] (inclusive).  Errors and suspicious
    caps are split and retried; an error is never turned into an empty result."""
    req, resp = sc.rpc(provider, "eth_getLogs", [{"topics": [INVENTORY_TOPICS], "fromBlock": hex(frm), "toBlock": hex(to)}],
                       retries=3)
    if not resp.get("failed") and len(resp["result"]) < SUSPICIOUS_CAP:
        return [{"from": frm, "to": to, "provider": provider, "request": req, "response": resp, "n": len(resp["result"]),
                 "fetched_utc": sc.now_utc(), "split_depth": depth}]
    if frm == to:
        return [{"from": frm, "to": to, "provider": provider, "failed": True, "last": resp.get("last"), "split_depth": depth}]
    mid = (frm + to) // 2
    return get_logs(provider, frm, mid, tag, depth + 1) + get_logs(provider, mid + 1, to, tag, depth + 1)


def norm(lg):
    return (lg["address"].lower(), lg["blockHash"].lower(), int(lg["blockNumber"], 16), lg["transactionHash"].lower(),
            int(lg["transactionIndex"], 16), int(lg["logIndex"], 16), tuple(t.lower() for t in lg["topics"]), lg["data"].lower())


def enumerate_window(x, idx, prov_b):
    lo, hi = x["lo_block"], x["hi_block"]
    out = {}
    for label, prov, size in (("A", PROVIDER_A, CHUNK_A), ("B", prov_b, CHUNK_B)):
        chunks = []
        s = lo
        while s <= hi:
            e = min(s + size - 1, hi)
            chunks += get_logs(prov, s, e, label)
            s = e + 1
        files, logs, failed = [], [], []
        for ch in chunks:
            if ch.get("failed"):
                failed.append([ch["from"], ch["to"]])
                continue
            f = RAW / label / f"w{idx:03d}_{ch['from']}_{ch['to']}.json.gz"
            sha = gz_json_write(f, ch)
            files.append({"from": ch["from"], "to": ch["to"], "n": ch["n"], "file": f.name, "sha256": sha,
                          "split_depth": ch["split_depth"]})
            logs += ch["response"]["result"]
        covered = sorted((c["from"], c["to"]) for c in files)
        contiguous = bool(covered) and covered[0][0] == lo and covered[-1][1] == hi and all(
            b[0] == a[1] + 1 for a, b in zip(covered, covered[1:]))
        ids = Counter(norm(lg) for lg in logs)
        removed = sum(1 for lg in logs if lg.get("removed"))
        out[label] = {"provider": prov, "chunks": files, "failed_blocks": failed, "contiguous": contiguous and not failed and not removed,
                      "n_logs": len(logs), "n_distinct": len(ids), "removed_logs": removed, "set": set(ids)}
    a, b = out["A"]["set"], out["B"]["set"]
    return out, a == b, sorted(a ^ b)[:20]


def fetch(args):
    sample = sc.read_json(SEALED / "sample.json")
    wins = sample["R"] + sample["T"]
    # chain id and finality at both providers
    chain, final = {}, {}
    for p in [PROVIDER_A] + PROVIDERS_B:
        _, r = sc.rpc(p, "eth_chainId", [], retries=2)
        chain[p] = None if r.get("failed") else int(r["result"], 16)
        _, r = sc.rpc(p, "eth_getBlockByNumber", ["finalized", False], retries=2)
        final[p] = None if r.get("failed") else int(r["result"]["number"], 16)
    if chain[PROVIDER_A] != sc.CHAIN_ID or chain[PROVIDERS_B[0]] != sc.CHAIN_ID:
        sys.exit(f"STOP: chain ids {chain}")
    # token pairs re-derived from the CTF contract (asset-ledger identity), both providers
    sel_coll = "0x" + __import__("eth_utils").keccak(text="getCollectionId(bytes32,bytes32,uint256)").hex()[:8]
    sel_pos = "0x" + __import__("eth_utils").keccak(text="getPositionId(address,bytes32)").hex()[:8]
    ledger = {}
    for x in wins:
        got = {}
        for p in (PROVIDER_A, PROVIDERS_B[0]):
            pair = []
            for idx in (1, 2):
                _, r = sc.rpc(p, "eth_call", [{"to": sc.CTF, "data": sel_coll + "00" * 32 + x["cid"][2:] + f"{idx:064x}"}, "latest"])
                _, r2 = sc.rpc(p, "eth_call", [{"to": sc.CTF, "data": sel_pos + "00" * 12 + USDCE[2:] + r["result"][2:]}, "latest"])
                pair.append(str(int(r2["result"], 16)))
            got[p] = pair
        ledger[x["cid"]] = {"ctf_positions_indexset_1_2": got[PROVIDER_A], "providers_agree": got[PROVIDER_A] == got[PROVIDERS_B[0]],
                            "equals_recorder_up_dn": got[PROVIDER_A] == x["tokens_up_dn"]}
    # block bracketing
    anchor = 94000000
    a_ts = int(header(anchor)["timestamp"], 16)
    for x in wins:
        g0 = anchor + int((x["wts"] - PAD_S - a_ts) / 1.5)
        lo = block_at_or_before(x["wts"] - PAD_S, g0)
        hi_before = block_at_or_before(x["wts"] + WINDOW_S + PAD_S, g0 + 760)
        hi = hi_before if int(header(hi_before)["timestamp"], 16) >= x["wts"] + WINDOW_S + PAD_S else hi_before + 1
        x["lo_block"], x["hi_block"] = lo, hi
        x["boundary_headers_agree"] = all(header(n)["hash"] == header(n, PROVIDERS_B[0])["hash"] for n in (lo, hi))
    # enumeration at both providers and full set comparison
    results = {}
    for i, x in enumerate(wins):
        prov_b = PROVIDERS_B[0]
        out, equal, diff = enumerate_window(x, i, prov_b)
        tries = [prov_b]
        for alt in PROVIDERS_B[1:]:
            if equal and out["A"]["contiguous"] and out["B"]["contiguous"]:
                break
            out, equal, diff = enumerate_window(x, i, alt)
            tries.append(alt)
        results[x["cid"]] = {"index": i, "wts": x["wts"], "lo_block": x["lo_block"], "hi_block": x["hi_block"],
                             "boundary_headers_agree": x["boundary_headers_agree"], "providers_B_tried": tries,
                             "A": {k: v for k, v in out["A"].items() if k != "set"},
                             "B": {k: v for k, v in out["B"].items() if k != "set"},
                             "sets_equal": equal, "symmetric_difference_sample": [list(map(str, d)) for d in diff]}
        print(f"  window {i:2d} wts {x['wts']}: blocks {x['lo_block']}-{x['hi_block']} logs A {out['A']['n_logs']} "
              f"B {out['B']['n_logs']} equal {equal}", flush=True)
    # headers of every block that holds a selected-token event (from provider A's verified logs)
    need = set()
    for x in wins:
        toks = set(x["tokens_up_dn"])
        for ch in results[x["cid"]]["A"]["chunks"]:
            for lg in gz_json_read(RAW / "A" / ch["file"])["response"]["result"]:
                if toks & set(event_tokens(lg)):
                    need.add(int(lg["blockNumber"], 16))
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(header, sorted(need)))
    hi_all = max(r["hi_block"] for r in results.values())
    man = {"generated_utc": sc.now_utc(), "script_sha256": sc.sha256_file(Path(__file__)), "chain_id": chain, "finalized_head": final,
           "all_pulled_blocks_finalized": all(v is not None and hi_all <= v for p, v in final.items()
                                              if p in (PROVIDER_A, PROVIDERS_B[0])),
           "token_ledger": ledger, "windows": results, "event_block_headers": len(need),
           "headers": {p.stem: sc.sha256_file(p) for p in sorted(HEADERS.glob("*.json"))}}
    sha = sc.write_json(RUN_DIR / "fetch_manifest.json", man)
    bad = [c for c, r in results.items() if not (r["sets_equal"] and r["A"]["contiguous"] and r["B"]["contiguous"])]
    print(f"fetch manifest {sha}: {len(results)} windows, unequal or incomplete {len(bad)}, event headers {len(need)}, "
          f"token ledger all equal {all(v['equals_recorder_up_dn'] and v['providers_agree'] for v in ledger.values())}")


# =========================================================================== decode (decoder A)
def event_tokens(lg):
    """Token ids carried by an inventory event (V2: tokenId; V1: the non-zero asset id(s))."""
    t0 = lg["topics"][0].lower()
    w = sc._words(lg["data"])
    if w is None:
        return []
    if t0 == sc.TOPIC["om_v2"] and len(w) >= 2:
        return [str(w[1])]
    if t0 in (sc.TOPIC["om_v1"], sc.TOPIC["of_v1"]) and len(w) >= 2:
        return [str(v) for v in w[:2] if v]
    return []


def decode_event(lg, header_ts):
    """One selected-token inventory event -> record.  Primary unit: a V2 OrdersMatched from the main exchange."""
    t = [x.lower() for x in lg["topics"]]
    w = sc._words(lg["data"])
    base = {"emitter": lg["address"].lower(), "topic0": t[0], "block_hash": lg["blockHash"].lower(),
            "block_number": int(lg["blockNumber"], 16), "tx_hash": lg["transactionHash"].lower(),
            "tx_index": int(lg["transactionIndex"], 16), "log_index": int(lg["logIndex"], 16), "block_time": header_ts}
    if t[0] == sc.TOPIC["om_v2"]:
        if len(t) != 3 or w is None or len(w) != 4 or w[0] not in (0, 1):
            return {**base, "kind": "malformed_om_v2"}
        side = "BUY" if w[0] == 0 else "SELL"
        shares = w[3] if side == "BUY" else w[2]
        rec = {**base, "order_hash": t[1], "owner": "0x" + t[2][-40:], "side": side, "token": str(w[1]),
               "maker_amount": str(w[2]), "taker_amount": str(w[3]), "shares": str(shares)}
        if base["emitter"] != sc.V2_EXCHANGE:
            return {**rec, "kind": "other_emitter_om_v2"}
        return {**rec, "kind": "primary" if shares > 0 else "zero_share"}
    return {**base, "kind": "v1_" + ("om" if t[0] == sc.TOPIC["om_v1"] else "of"), "words": [str(v) for v in (w or [])]}


def decode(args):
    sample = sc.read_json(SEALED / "sample.json")
    man = sc.read_json(RUN_DIR / "fetch_manifest.json")
    res = {}
    for x in sample["R"] + sample["T"]:
        r = man["windows"][x["cid"]]
        toks = set(x["tokens_up_dn"])
        inv, events, hdr_problems = Counter(), [], []
        for ch in r["A"]["chunks"]:
            for lg in gz_json_read(RAW / "A" / ch["file"])["response"]["result"]:
                et = event_tokens(lg)
                hit = bool(toks & set(et))
                inv[(lg["address"].lower(), lg["topics"][0].lower(), "selected" if hit else ("unparsed" if not et else "other"))] += 1
                if not hit:
                    continue
                h = sc.read_json(HEADERS / f"{int(lg['blockNumber'], 16)}.json")["response"]["result"]
                if h["hash"].lower() != lg["blockHash"].lower():
                    hdr_problems.append(lg["transactionHash"])
                events.append(decode_event(lg, int(h["timestamp"], 16)))
        kinds = Counter(e["kind"] for e in events)
        res[x["cid"]] = {"wts": x["wts"], "tokens_up_dn": x["tokens_up_dn"], "events": sorted(events, key=lambda e: (e["block_number"], e["log_index"])),
                         "kinds": dict(kinds), "inventory": {f"{a}|{b}|{c}": n for (a, b, c), n in sorted(inv.items())},
                         "header_hash_problems": hdr_problems}
    res["_meta"] = {"script_sha256": sc.sha256_file(Path(__file__)), "generated_utc": sc.now_utc()}
    sha = sc.write_json(SEALED / "chain_events_A.json", res)
    tot = Counter()
    for k, v in res.items():
        if not k.startswith("_"):
            tot.update(v["kinds"])
    print(f"decoder A: {sum(1 for k in res if not k.startswith('_'))} windows; event kinds {dict(tot)}; sha256 {sha}")


def packet(args):
    BLIND.mkdir(parents=True, exist_ok=True)
    sample = sc.read_json(SEALED / "sample.json")
    man = sc.read_json(RUN_DIR / "fetch_manifest.json")
    wins = [{"window_id": f"w{man['windows'][x['cid']]['index']:03d}", "cid": x["cid"], "wts": x["wts"],
             "tokens_up_dn": x["tokens_up_dn"], "lo_block": man["windows"][x["cid"]]["lo_block"],
             "hi_block": man["windows"][x["cid"]]["hi_block"],
             "raw_files_A": [c["file"] for c in man["windows"][x["cid"]]["A"]["chunks"]]}
            for x in sample["R"] + sample["T"]]
    sha = sc.write_json(BLIND / "windows.json", wins)
    (BLIND / "README.md").write_text(
        "# Blind packet for decoder B (QMS #96 C)\n\n"
        f"windows.json (sha256 {sha}): window id, cid, wts, the two tokens, block range and provider-A raw files.\n"
        f"Raw getLogs responses: {RAW / 'A'} (gzip JSON; response.result). Headers: {HEADERS}.\n"
        "Decode every inventory event (V2 OrdersMatched from any emitter, V1 OrdersMatched, V1 OrderFilled) whose token\n"
        "is one of the window's two. Output: a JSON object keyed by cid; each value has 'events', a list of objects with\n"
        "exactly these fields (integers as JSON numbers or decimal strings, addresses/hashes lower-case hex, null when\n"
        "not applicable): emitter, block_hash, block_number, tx_hash, tx_index, log_index, block_time (checked header\n"
        "timestamp, seconds), kind (primary = positive-share V2 OrdersMatched from 0xe1111800...; zero_share;\n"
        "other_emitter_om_v2; malformed_om_v2; v1_om; v1_of), order_hash, owner, side (BUY/SELL), token, maker_amount,\n"
        "taker_amount, shares (BUY: taker amount; SELL: maker amount). For v1_* events the V2-only fields are null.\n"
        "WS notifications and sidecar rows are NOT in this packet;\n"
        f"do not open {SEALED / 'chain_events_A.json'} or any matching output before your output is written and hashed.\n",
        encoding="utf-8", newline="\n")
    print(f"packet written: {len(wins)} windows; windows.json sha256 {sha}")


EVENT_FIELDS = ("emitter", "block_hash", "block_number", "tx_hash", "tx_index", "log_index", "block_time", "kind",
                "order_hash", "owner", "side", "token", "maker_amount", "taker_amount", "shares")


def compare(args):
    a = sc.read_json(SEALED / "chain_events_A.json")
    b = sc.read_json(Path(args.decoder_b))
    diffs = []
    for cid, va in a.items():
        if cid.startswith("_"):
            continue
        vb = b.get(cid) or b.get(f"w{sc.read_json(RUN_DIR / 'fetch_manifest.json')['windows'][cid]['index']:03d}")
        if vb is None:
            diffs.append({"cid": cid, "problem": "missing_in_B"})
            continue
        ka = sorted(tuple(str(e.get(f)).lower() for f in EVENT_FIELDS) for e in va["events"])
        kb = sorted(tuple(str(e.get(f)).lower() for f in EVENT_FIELDS) for e in vb["events"])
        if ka != kb:
            diffs.append({"cid": cid, "only_A": [x for x in ka if x not in set(kb)][:10], "only_B": [x for x in kb if x not in set(ka)][:10]})
    res = {"generated_utc": sc.now_utc(), "decoder_A_sha256": sc.sha256_file(SEALED / "chain_events_A.json"),
           "decoder_B_sha256": sc.sha256_file(Path(args.decoder_b)), "decoder_B_path": str(args.decoder_b),
           "windows": sum(not k.startswith("_") for k in a), "differences": diffs, "decoders_agree": not diffs}
    sc.write_json(OUT / "decoder_comparison.json", res)
    print(f"decoder comparison: {len(diffs)} windows differ; agree={res['decoders_agree']}")


# =========================================================================== match
def receipt(tx, provider):
    p = RECEIPTS / provider.split("//")[1].split("/")[0] / f"{tx}.json"
    if p.exists():
        return sc.read_json(p)
    req, resp = sc.rpc(provider, "eth_getTransactionReceipt", [tx])
    obj = {"tx": tx, "provider": provider, "fetched_utc": sc.now_utc(), "request": req, "response": resp}
    sc.write_json(p, obj)
    return obj


def receipt_view(tx, token):
    """Both providers' receipts for tx: status, and every V2 OrdersMatched / OrderFilled of token (terminal or constituent)."""
    views = {}
    for prov in (PROVIDER_A, PROVIDERS_B[0]):
        r = receipt(tx, prov)["response"]
        if r.get("failed") or r.get("result") is None:
            views[prov] = {"available": False}
            continue
        res = r["result"]
        d = sc.decode_receipt(res)
        views[prov] = {"available": True, "status": int(res["status"], 16), "block_number": int(res["blockNumber"], 16),
                       "terminal_groups_for_token": [g for g in d["groups"] if g["token"] == token],
                       "token_in_constituents": sum(1 for g in d["groups"] if token in g["constituent_tokens"]),
                       "v1_events": d["v1_exchange_events"], "other_emitter_topics": d["other_emitter_exchange_topics"],
                       "logs_digest": sc.sha256_bytes(json.dumps([(lg["logIndex"], lg["address"], lg["topics"], lg["data"])
                                                                  for lg in res["logs"]]).encode())}
    a, b = views[PROVIDER_A], views[PROVIDERS_B[0]]
    views["providers_agree"] = a.get("available") and b.get("available") and a.get("logs_digest") == b.get("logs_digest") \
        and a.get("status") == b.get("status")
    return views


def scan_trades(cids):
    """Every PM_TRADE / PM_TRADE_REJECT row of the sampled cids in all 22 pinned files (no same-day restriction)."""
    rec_files = [f for f in sc.read_json(sc.MANIFEST)["files"] if f["class"] == "v3_recorder"]
    trades, rejects = defaultdict(list), Counter()
    for f in rec_files:
        with gzip.open(sc.ARCHIVE / f["name"], "rb") as fh:
            for lineno, raw in enumerate(fh, 1):
                if b"PM_TRADE" not in raw:
                    continue
                o = json.loads(raw)
                c = o.get("cid") or (o.get("raw") or {}).get("market")
                if c not in cids:
                    continue
                if o.get("src") == "PM_TRADE_REJECT":
                    rejects[c] += 1
                elif o.get("src") == "PM_TRADE":
                    r = o["raw"]
                    trades[c].append({"file": f["name"], "line": lineno, "t": o.get("t"), "exch_ms": o.get("exch"),
                                      "tok": o.get("tok"), "side": o.get("side"), "raw_size": r.get("size"),
                                      "raw_price": r.get("price"), "tx": o.get("tx")})
        print(f"  trade scan {f['name']}", flush=True)
    return trades, rejects


def scan_sidecar(cids):
    side_files = [f for f in sc.read_json(sc.MANIFEST)["files"] if f["class"] == "sidecar"]
    rows = defaultdict(list)
    for f in side_files:
        with gzip.open(sc.ARCHIVE / f["name"], "rb") as fh:
            for lineno, raw in enumerate(fh, 1):
                if b'"trade"' not in raw:
                    continue
                o = json.loads(raw)
                if o.get("event") == "trade" and o.get("market") in cids:
                    rows[o["market"]].append({"file": f["name"], "line": lineno, "id": str(o.get("id") or "").lower(),
                                              "asset_id": str(o.get("asset_id")), "side": o.get("side"),
                                              "size": o.get("size"), "trade_ts": o.get("trade_ts")})
    return rows


def in_core(t, wts):
    return wts + CORE_MARGIN_S <= t < wts + WINDOW_S - CORE_MARGIN_S


def link_window(x, ev, ws_rows):
    """Chain -> WS linkage for one window.  Returns per-group records for every primary group in the pull."""
    groups = [e for e in ev if e["kind"] == "primary"]
    chain_bucket = defaultdict(list)
    for g in groups:
        chain_bucket[(g["tx_hash"], g["token"])].append(g)
    ws_bucket = defaultdict(list)
    for r in ws_rows:
        if r["tx"]:
            ws_bucket[(r["tx"], r["tok"])].append(r)
    out = []
    for g in groups:
        key = (g["tx_hash"], g["token"])
        cb, wb = chain_bucket[key], ws_bucket.get(key, [])
        rec = {"tx": g["tx_hash"], "log_index": g["log_index"], "token": g["token"],
               "leg": "UP" if g["token"] == x["tokens_up_dn"][0] else "DN", "chain_side": g["side"],
               "shares": g["shares"], "block_time": g["block_time"], "maker_amount": g["maker_amount"],
               "taker_amount": g["taker_amount"], "n_chain_in_bucket": len(cb), "n_ws_in_bucket": len(wb),
               "in_core": in_core(g["block_time"], x["wts"]),
               "s_to_core_edge": min(g["block_time"] - (x["wts"] + CORE_MARGIN_S), (x["wts"] + WINDOW_S - CORE_MARGIN_S) - g["block_time"]),
               "in_nominal": x["wts"] <= g["block_time"] < x["wts"] + WINDOW_S}
        if len(wb) == 0:
            rec["status"] = "CHAIN_ONLY_CANDIDATE"
        elif len(cb) == 1 and len(wb) == 1:
            w = wb[0]
            units = sc.size_units(w["raw_size"])
            rec.update({"status": "MATCHED", "ws_side": w["side"], "side_agree": w["side"] == g["side"],
                        "size_agree": units is not None and units == int(g["shares"]), "ws_exch_ms": w["exch_ms"]})
        else:
            rec["status"] = "AMBIGUOUS_GROUPING"
        out.append(rec)
    return out


def match(args):
    if not (OUT / "decoder_comparison.json").exists():
        sys.exit("STOP: run compare first (decoder B frozen before any WS linkage)")
    sample = sc.read_json(SEALED / "sample.json")
    wins = {x["cid"]: {**x, "set": s} for s in ("R", "T") for x in sample[s]}
    chain = sc.read_json(SEALED / "chain_events_A.json")
    trades, rejects = scan_trades(set(wins))
    side_rows = scan_sidecar(set(wins))
    linkage, reverse, sidecar_diag = [], [], []
    for cid, x in wins.items():
        recs = link_window(x, chain[cid]["events"], trades.get(cid, []))
        for r in recs:
            r.update({"cid": cid, "wts": x["wts"], "sample": x["set"], "retained": x["retained"]})
            if r["status"] == "CHAIN_ONLY_CANDIDATE" and r["in_nominal"]:
                v = receipt_view(r["tx"], r["token"])
                a = v[PROVIDER_A]
                ok = (v["providers_agree"] and a.get("status") == 1 and
                      any(t["om_log_index"] == r["log_index"] for t in a.get("terminal_groups_for_token", [])))
                r["status"] = "CHAIN_ONLY_CONFIRMED" if ok else "UNRESOLVED_CONFIRMATION"
                r["receipt"] = {k: (vv if k != PROVIDER_A else {kk: a.get(kk) for kk in ("status", "block_number", "token_in_constituents")})
                                for k, vv in v.items() if k in ("providers_agree", PROVIDER_A)}
                sids = [s for s in side_rows.get(cid, []) if s["id"] == r["tx"]]
                r["sidecar_rows"] = len(sids)
                r["sidecar_same_token"] = sum(1 for s in sids if s["asset_id"] == r["token"])
            elif r["in_nominal"] and (r["status"] == "AMBIGUOUS_GROUPING" or
                                      (r["status"] == "MATCHED" and not (r["side_agree"] and r["size_agree"]))):
                v = receipt_view(r["tx"], r["token"])
                a = v[PROVIDER_A]
                r["receipt"] = {"providers_agree": v["providers_agree"], "status": a.get("status"),
                                "terminal_groups_for_token": len(a.get("terminal_groups_for_token", [])),
                                "token_in_constituents": a.get("token_in_constituents")}
            linkage.append(r)
        # ---- reverse: WS notifications with venue time in C_w
        chain_keys = defaultdict(list)
        for e in chain[cid]["events"]:
            if e["kind"] == "primary":
                chain_keys[(e["tx_hash"], e["token"])].append(e)
        for w in trades.get(cid, []):
            t = (w["exch_ms"] or 0) / 1000.0 if isinstance(w["exch_ms"], (int, float)) else None
            if t is None:
                reverse.append({"cid": cid, "sample": x["set"], "status": "VENUE_TIME_MISSING", "tx": w["tx"]})
                continue
            if not in_core(t, x["wts"]):
                continue
            hits = chain_keys.get((w["tx"], w["tok"]), [])
            if hits:
                reverse.append({"cid": cid, "sample": x["set"], "status": "SETTLEMENT_IN_PULL" if len(hits) == 1 else "AMBIGUOUS_GROUPING",
                                "tx": w["tx"], "block_minus_venue_s": hits[0]["block_time"] - t})
                continue
            v = receipt_view(w["tx"], w["tok"])
            a = v[PROVIDER_A]
            if not a.get("available"):
                st = "RECEIPT_UNAVAILABLE"
            elif a["status"] != 1:
                st = "FAILED_TRANSACTION"
            elif a["terminal_groups_for_token"]:
                st = "SETTLED_OUTSIDE_PULL"
            elif a["v1_events"] or a["other_emitter_topics"]:
                st = "UNSUPPORTED_PATH"
            elif a["token_in_constituents"]:
                st = "TOKEN_ONLY_IN_CONSTITUENTS"
            else:
                st = "UNEXPLAINED_ABSENCE"
            reverse.append({"cid": cid, "sample": x["set"], "status": st, "tx": w["tx"], "providers_agree": v["providers_agree"]})
        # ---- sidecar-only records of the window (identities absent from WS)
        ws_tx = {w["tx"] for w in trades.get(cid, []) if w["tx"]}
        by_id = defaultdict(list)
        for s in side_rows.get(cid, []):
            if s["id"] not in ws_tx:
                by_id[s["id"]].append(s)
        for sid, rows in by_id.items():
            toks = {s["asset_id"] for s in rows}
            hits = [e for e in chain[cid]["events"] if e["kind"] == "primary" and e["tx_hash"] == sid]
            if hits:
                tok_hits = [e for e in hits if e["token"] in toks]
                where = ("core" if any(in_core(e["block_time"], x["wts"]) for e in tok_hits) else "noncore") if tok_hits else "other_token_terminal"
                st = "TERMINAL_IN_PULL_" + where.upper()
            else:
                v = receipt_view(sid, next(iter(toks)))
                a = v[PROVIDER_A]
                if not a.get("available"):
                    st = "RECEIPT_UNAVAILABLE"
                elif a["status"] != 1:
                    st = "FAILED_TRANSACTION"
                elif a["terminal_groups_for_token"]:
                    st = "TERMINAL_OUTSIDE_PULL"
                elif a["token_in_constituents"]:
                    st = "CONSTITUENT_ONLY"
                else:
                    st = "NO_EVENT_FOR_TOKEN"
            sidecar_diag.append({"cid": cid, "sample": x["set"], "id": sid, "rows": len(rows), "status": st,
                                 "trade_ts": [s["trade_ts"] for s in rows]})
    gz_json_write(OUT / "linkage.json.gz", linkage)
    gz_json_write(OUT / "reverse.json.gz", reverse)
    sc.write_json(OUT / "sidecar_diagnostic.json", sidecar_diag)
    sc.write_json(OUT / "trade_rejects.json", {"script_sha256": sc.sha256_file(Path(__file__)), "rejects_by_cid": dict(rejects)})
    st = Counter((r["sample"], r["status"]) for r in linkage if r["in_core"])
    print(f"linkage (core): {dict(st)}; reverse {dict(Counter((r['sample'], r['status']) for r in reverse))}")


# =========================================================================== stats
def hypergeom_upper(k, n, big_n, alpha=0.05):
    """Largest number of affected windows K in a frame of big_n consistent (one-sided) with k affected in an SRS of n."""
    from scipy.stats import hypergeom
    lo = k
    for K in range(k, big_n + 1):
        if hypergeom.cdf(k, big_n, K, n) >= alpha:
            lo = K
        else:
            break
    return lo


def bootstrap(per_window, stat, seed=SEED_BOOT, reps=N_BOOT):
    rng = random.Random(seed)
    idx = list(range(len(per_window)))
    vals = []
    for _ in range(reps):
        draw = [per_window[i] for i in rng.choices(idx, k=len(idx))]
        v = stat(draw)
        if v is not None:
            vals.append(v)
    if not vals:
        return None
    vals.sort()
    return {"lo": vals[int(0.025 * len(vals))], "hi": vals[min(len(vals) - 1, int(0.975 * len(vals)))], "defined": len(vals),
            "all_zero": all(v == 0 for v in vals)}


def ratio(draw, num="M", den="N"):
    d = sum(w[den] for w in draw)
    return None if d == 0 else sum(w[num] for w in draw) / d


def stats(args):
    linkage = gz_json_read(OUT / "linkage.json.gz")
    reverse = gz_json_read(OUT / "reverse.json.gz")
    side_diag = sc.read_json(OUT / "sidecar_diagnostic.json")
    sample = sc.read_json(SEALED / "sample.json")
    events = sc.read_json(SEALED / "feed_events.json")
    qa = qa_per_window()
    man = sc.read_json(RUN_DIR / "fetch_manifest.json")
    cmp_ok = sc.read_json(OUT / "decoder_comparison.json")["decoders_agree"]
    enum_ok = {c: r["sets_equal"] and r["A"]["contiguous"] and r["B"]["contiguous"] for c, r in man["windows"].items()}
    chain = sc.read_json(SEALED / "chain_events_A.json")
    scope_cases = {c: [e for e in v["events"] if e["kind"] not in ("primary", "zero_share")] for c, v in chain.items()
                   if not c.startswith("_")}

    def per_window(set_name, pred=lambda r: r["in_core"]):
        rows = []
        for x in sample[set_name]:
            recs = [r for r in linkage if r["cid"] == x["cid"] and pred(r)]
            m = sum(1 for r in recs if r["status"] == "CHAIN_ONLY_CONFIRMED")
            u = sum(1 for r in recs if r["status"] in ("AMBIGUOUS_GROUPING", "UNRESOLVED_CONFIRMATION", "CHAIN_ONLY_CANDIDATE"))
            row = {"cid": x["cid"], "wts": x["wts"], "retained": x["retained"], "N": len(recs), "M": m, "U": u,
                   "matched": sum(1 for r in recs if r["status"] == "MATCHED"),
                   "enumeration_verified": enum_ok[x["cid"]], "scope_cases": len(scope_cases[x["cid"]])}
            for side in ("BUY", "SELL"):
                row[f"N_{side}"] = sum(1 for r in recs if r["chain_side"] == side)
                row[f"M_{side}"] = sum(1 for r in recs if r["chain_side"] == side and r["status"] == "CHAIN_ONLY_CONFIRMED")
            rows.append(row)
        return rows

    def summary(rows, inferential=True):
        n, m, u = sum(r["N"] for r in rows), sum(r["M"] for r in rows), sum(r["U"] for r in rows)
        out = {"windows": len(rows), "N": n, "M": m, "U": u, "matched": sum(r["matched"] for r in rows),
               "identification_range": [m / n, (m + u) / n] if n else None,
               "windows_with_confirmed_absence": sum(1 for r in rows if r["M"] > 0)}
        if not inferential or len(rows) < 2:
            out["bootstrap95_ratio"] = None
            out["bootstrap95_sell_minus_buy_miss_rate"] = None
            out["bootstrap_note"] = ("descriptive only: targeted sample" if not inferential else
                                     "descriptive only: fewer than two sampled windows")
            return out
        b = bootstrap(rows, ratio)
        out["bootstrap95_ratio"] = b
        if b and b["all_zero"]:
            out["bootstrap_note"] = "no informative bootstrap upper bound: every replicate is zero (QMS #96 F)"
        diff = bootstrap(rows, lambda d: (None if not sum(w["N_SELL"] for w in d) or not sum(w["N_BUY"] for w in d) else
                                          sum(w["M_SELL"] for w in d) / sum(w["N_SELL"] for w in d)
                                          - sum(w["M_BUY"] for w in d) / sum(w["N_BUY"] for w in d)))
        out["bootstrap95_sell_minus_buy_miss_rate"] = diff
        return out

    R_core = per_window("R")
    res = {"generated_utc": sc.now_utc(), "script_sha256": sc.sha256_file(Path(__file__)), "decoders_agree": cmp_ok,
           "enumeration_verified_windows": sum(1 for c in enum_ok if enum_ok[c]), "windows_total": len(enum_ok),
           "scope_cases_total": sum(len(v) for v in scope_cases.values()),
           "R_core": summary(R_core), "R_core_retained": summary([r for r in R_core if r["retained"]]),
           "R_core_excluded": summary([r for r in R_core if not r["retained"]]),
           "R_nominal": summary(per_window("R", lambda r: r["in_nominal"])),
           "R_edge_strips": summary(per_window("R", lambda r: r["in_nominal"] and not r["in_core"])),
           "T_core": summary(per_window("T"), inferential=False), "per_window_R_core": R_core, "per_window_T_core": per_window("T")}
    k_aff = res["R_core"]["windows_with_confirmed_absence"]
    res["windows_with_absence_upper95"] = {"observed": k_aff, "of": N_R,
                                           "frame_upper_bound_windows": hypergeom_upper(k_aff, N_R, FRAME_SIZE),
                                           "note": "bounds the number of frame windows with any omission, not the share of trades"}
    # ---- breakdowns on R core (counts with contributing windows)
    core = [r for r in linkage if r["sample"] == "R" and r["in_core"]]

    def band_of(r):
        sh = int(r["shares"])
        usd = int(r["maker_amount"]) if r["chain_side"] == "BUY" else int(r["taker_amount"])
        return sc.price_band(usd / sh) if sh else "zero"

    def tte(r):
        left = r["wts"] + WINDOW_S - r["block_time"]
        for lo, hi in TTE_BANDS:
            if lo <= left < hi or (hi == 900 and left == 900):
                return f"[{lo},{hi})"
        return "outside"
    dims = {"chain_side": lambda r: r["chain_side"], "leg": lambda r: r["leg"],
            "era": lambda r: "pre_0920" if r["block_time"] < 1789862400 else "from_0920",
            "settlement_tte_band": tte, "settlement_price_band": band_of}
    res["breakdowns_R_core"] = {}
    for d, f in dims.items():
        cells = defaultdict(lambda: {"N": 0, "M": 0, "U": 0, "windows": set()})
        for r in core:
            c = cells[f(r)]
            c["N"] += 1
            c["M"] += r["status"] == "CHAIN_ONLY_CONFIRMED"
            c["U"] += r["status"] in ("AMBIGUOUS_GROUPING", "UNRESOLVED_CONFIRMATION", "CHAIN_ONLY_CANDIDATE")
            c["windows"].add(r["cid"])
        res["breakdowns_R_core"][d] = {k: {"N": v["N"], "M": v["M"], "U": v["U"], "contributing_windows": len(v["windows"])}
                                       for k, v in sorted(cells.items())}
    # ---- one chain-defined cohort for the BUY share (QMS #96 F)
    matched = [r for r in core if r["status"] == "MATCHED"]
    res["buy_share_R_core"] = {
        "chain_buy_share_all_groups": sum(r["chain_side"] == "BUY" for r in core) / len(core) if core else None,
        "chain_buy_share_matched": sum(r["chain_side"] == "BUY" for r in matched) / len(matched) if matched else None,
        "ws_buy_share_matched": sum(r["ws_side"] == "BUY" for r in matched) / len(matched) if matched else None,
        "n_all": len(core), "n_matched": len(matched),
        "matched_side_disagreements": sum(1 for r in matched if not r["side_agree"]),
        "matched_size_disagreements": sum(1 for r in matched if not r["size_agree"])}
    # ---- timing association with connection events and genuine-book silences (cross-clock approximation)
    def exposed(r):
        feed = f"PM:btc-updown-15m-{r['wts']}"
        ts = [t for t, ev in events.get(feed, []) if ev in ("ws_reconnect", "force_reconnect", "ws_error", "ws_close")]
        sil = qa[r["cid"]]["silences"]
        return any(abs(r["block_time"] - t) <= ASSOC_S for t in ts) or any(a - ASSOC_S <= r["block_time"] <= b + ASSOC_S for a, b in sil)
    absent = [r for r in core if r["status"] == "CHAIN_ONLY_CONFIRMED"]
    res["timing_association_R_core"] = {"absences": len(absent), "absences_exposed": sum(exposed(r) for r in absent),
                                        "all_groups": len(core), "all_groups_exposed": sum(exposed(r) for r in core),
                                        "note": "block time against receipt-clock connection events and QA genuine-book silences (>60 s), +-30 s; association only"}
    res["absences_sidecar_R_core"] = dict(Counter(("sidecar_has_tx" if r.get("sidecar_rows") else "sidecar_lacks_tx") for r in absent))
    res["reverse"] = {s: dict(Counter(r["status"] for r in reverse if r["sample"] == s)) for s in ("R", "T")}
    res["sidecar_only_records"] = {s: {"identities": dict(Counter(d["status"] for d in side_diag if d["sample"] == s)),
                                       "rows": dict(Counter(d["status"] for d in side_diag if d["sample"] == s for _ in range(d["rows"])))}
                                   for s in ("R", "T")}
    # ---- conclusion label (QMS #96 G)
    unresolved = (not cmp_ok or not all(enum_ok.values()) or res["scope_cases_total"] > 0 or res["R_core"]["U"] > 0)
    if res["R_core"]["M"] > 0 or res["T_core"]["M"] > 0:
        label = "OMISSIONS OBSERVED"
    elif unresolved:
        label = "INCONCLUSIVE COVERAGE OR MATCHING"
    else:
        label = "NO OMISSIONS OBSERVED IN THE SAMPLED SETTLEMENT CORES"
    res["conclusion"] = label
    res["conclusion_qualifiers"] = {"unresolved_present": unresolved,
                                    "reverse_unexplained": sum(1 for r in reverse if r["status"] == "UNEXPLAINED_ABSENCE")}
    sc.write_json(OUT / "result.json", res)
    cols = ["sample", "cid", "wts", "retained", "tx", "log_index", "token", "leg", "chain_side", "shares", "block_time",
            "s_to_core_edge", "in_core", "sidecar_rows", "sidecar_same_token"]
    with open(OUT / "absences.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in sorted((r for r in linkage if r["status"] == "CHAIN_ONLY_CONFIRMED"),
                        key=lambda r: (r["sample"], r["wts"], r["block_time"], r["log_index"])):
            w.writerow(r)
    with open(OUT / "per_window.csv", "w", encoding="utf-8", newline="") as f:
        cols = ["sample", "cid", "wts", "retained", "N", "M", "U", "matched", "N_BUY", "M_BUY", "N_SELL", "M_SELL",
                "enumeration_verified", "scope_cases"]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for name, rows in (("R", res["per_window_R_core"]), ("T", res["per_window_T_core"])):
            for row in rows:
                w.writerow({"sample": name, **row})
    print(json.dumps({k: res[k] for k in ("conclusion", "R_core", "T_core", "buy_share_R_core")}, indent=1, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("frame"); p.add_argument("--force", action="store_true")
    sub.add_parser("fetch")
    sub.add_parser("decode")
    sub.add_parser("packet")
    p = sub.add_parser("compare"); p.add_argument("--decoder-b", required=True)
    sub.add_parser("match")
    sub.add_parser("stats")
    a = ap.parse_args(argv)
    {"frame": frame, "fetch": fetch, "decode": decode, "packet": packet, "compare": compare, "match": match,
     "stats": stats}[a.cmd](a)


if __name__ == "__main__":
    main()
