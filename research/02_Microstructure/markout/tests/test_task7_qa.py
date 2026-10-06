"""Fixtures for task7_quality_report.py (section 3.7 daily quality report).

Every test builds a tiny synthetic archive (gzipped JSONL files plus a
synthetic SHA256SUMS) in a temporary directory, runs the report with
--out-dir pointing at another temporary directory, and asserts a meaningful
counterexample rather than a restatement of the implementation.

The fixtures added for the QMS #83 repair (Astra's reproduced failures) are
marked "QMS #83" in their docstrings; each one fails on the pre-repair
behaviour and passes on the repaired one.

Collected by ``python -m pytest -q`` from the repository root and runnable
directly with ``python test_task7_qa.py`` (unittest).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "code")
for _sub in ("shared", "quality_check", "measurement", "presentation"):   # folder layout 2026-10-06
    sys.path.insert(0, os.path.join(_CODE, _sub))
import task7_quality_report as qr  # noqa: E402

WTS = 1789603200                      # 2026-09-17 00:00:00Z, a multiple of 900
DAY = "20260917"
CID = "0x" + "ab" * 32
CID2 = "0x" + "cd" * 32
CID3 = "0x" + "12" * 32
TOK_UP = "62547196275576141189837569025050708285795892038003779754138664561255477827018"
TOK_DN = "11111111111111111111111111111111111111111111111111111111111111111111111111111"
TOK_UP2 = "37017266577006998247962588245218906218672760902109112024043006678525703243579"
TOK_DN2 = "45211742640141180719925173979732123736543043188698136476971088068061580147573"
SID = "1789555227"


# --------------------------------------------------------------------------
# row builders (keys exactly as the recorder writes them)
# --------------------------------------------------------------------------
def session_start(t, sid=SID, schema=3, args=None):
    a = {"depth_n": 999, "pm_throttle_ms": 100.0, "span_min": 15, "also_m5": False,
         "linger_s": 10.0, "prefetch_lead_s": 120.0}
    if args:
        a.update(args)
    return {"t": t, "ev": "session_start", "schema_version": schema, "session_id": sid,
            "args": a, "ntp": {"platform": "linux"}}


def session_stop(t):
    return {"t": t, "ev": "session_stop"}


def feed_start(t, cid=CID, wts=WTS, tokens=(TOK_UP, TOK_DN), slug=None, end_ts=None):
    return {"t": t, "ev": "feed_start", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid,
            "slug": slug if slug is not None else f"btc-updown-15m-{wts}", "window_ts": wts, "span": 15,
            "end_ts": end_ts if end_ts is not None else float(wts + 900), "connected": True,
            "tokens_up_dn": list(tokens)}


def pm_subscribe(t, cid=CID, wts=WTS, tokens=(TOK_UP, TOK_DN)):
    return {"t": t, "ev": "pm_subscribe", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid,
            "slug": f"btc-updown-15m-{wts}", "tokens": list(tokens)}


def book(t, bid, ask, exch_ms, cid=CID, wts=WTS, leg="UP", k=None, slug=None, span=15):
    row = {"t": t, "m": int(t * 1e9), "src": "PM_BOOK", "cid": cid,
           "slug": slug if slug is not None else f"btc-updown-15m-{wts}", "wts": wts,
           "span": span, "leg": leg, "exch": exch_ms, "bid": bid, "ask": ask, "bid_sz": 1.0, "ask_sz": 1.0,
           "mid": None, "spread": None, "xs": False, "bids": [], "asks": []}
    if k is not None:
        row["k"] = k
    return row


def tx_hash(n):
    return "0x" + f"{n:064x}"


def trade(t, exch_ms, side="BUY", px=0.5, sz=10.0, tx=None, cid=CID, wts=WTS, leg="UP", tok=TOK_UP,
          raw_overrides=None, inv=None, fee_bps=0.0, row_overrides=None):
    """A PM_TRADE row exactly as recorder_v3 normalises it from `raw`.

    The venue stamp is an integer millisecond count both in raw.timestamp and in
    exch, as on the real tape (the recorder does float(raw.timestamp))."""
    tx = tx if tx is not None else tx_hash(int(t * 1000) % 10 ** 12)
    exch_i = int(round(exch_ms))
    raw = {"market": cid, "asset_id": tok, "price": repr(px), "size": repr(sz), "side": side,
           "timestamp": str(exch_i), "fee_rate_bps": "0", "transaction_hash": tx, "event_type": "last_trade_price"}
    if raw_overrides:
        raw.update(raw_overrides)
    row = {"t": t, "m": int(t * 1e9), "src": "PM_TRADE", "cid": cid, "slug": f"btc-updown-15m-{wts}", "wts": wts,
           "span": 15, "leg": leg, "tok": tok, "exch": float(exch_i), "side": side, "px": px, "sz": sz,
           "fee_bps": fee_bps, "tx": tx, "raw": raw}
    if inv is not None:
        row["inv"] = inv
    if row_overrides:
        row.update(row_overrides)
    return row


def reap(t, logged, cid=CID, wts=WTS, rej_token=0, rej_field=0, no_txhash=0, inv_field=0):
    return {"t": t, "ev": "window_reap", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid, "events": 1,
            "reconnects": 0, "trades": {"logged": logged, "rej_token": rej_token, "rej_field": rej_field,
                                        "no_txhash": no_txhash, "inv_field": inv_field}}


def sc_trade(tid, trade_ts, ts_recorded, side="BUY", price=0.5, size=10.0, market=CID, asset_id=TOK_UP):
    return {"asset_id": asset_id, "event": "trade", "id": tid, "maker": None, "market": market, "price": price,
            "proxyWallet": "0x0", "side": side, "size": size, "src": "live", "taker": None,
            "trade_ts": trade_ts, "ts_recorded": ts_recorded}


def sc_marker(event, ts_recorded, market=CID, **extra):
    row = {"event": event, "market": market, "ts_recorded": ts_recorded}
    row.update(extra)
    return row


def standard_window(trades=3, with_reap=True, t0=None):
    """A minimal well-formed v3 day: header, feed, books, trades, reap."""
    t0 = WTS if t0 is None else t0
    rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
    rows.append(book(t0 + 0.0, 0.50, 0.51, (t0 + 0.0) * 1000, leg="UP"))
    rows.append(book(t0 + 0.0, 0.49, 0.50, (t0 + 0.0) * 1000, leg="DN"))
    for i in range(trades):
        t = t0 + 1.0 + i
        rows.append(book(t - 0.05, 0.50, 0.51, (t - 0.05) * 1000, leg="UP"))
        rows.append(trade(t, (t - 0.02) * 1000, tx=tx_hash(i + 1)))
    rows.append(book(t0 + 899.0, 0.50, 0.51, (t0 + 899.0) * 1000, leg="UP"))
    rows.append(book(t0 + 899.0, 0.49, 0.50, (t0 + 899.0) * 1000, leg="DN"))
    if with_reap:
        rows.append(reap(t0 + 910.0, trades))
    return rows


# --------------------------------------------------------------------------
# archive builder + runner
# --------------------------------------------------------------------------
def write_gz(path: Path, rows):
    with gzip.open(path, "wb") as fh:
        for r in rows:
            line = r if isinstance(r, (bytes, bytearray)) else json.dumps(r, separators=(",", ":")).encode()
            fh.write(line + b"\n")


def build_archive(root: Path, files: dict, tamper_after=None, extra_sums_lines=()):
    """files: {name: rows}.  Returns (archive_dir, self_pin_hex)."""
    arch = root / "archive"
    arch.mkdir()
    for name, rows in files.items():
        write_gz(arch / name, rows)
    lines = []
    for name in sorted(files):
        digest = hashlib.sha256((arch / name).read_bytes()).hexdigest()
        lines.append(f"{digest} *{name}\n")
    lines.extend(extra_sums_lines)
    sums = "".join(lines).encode()
    (arch / "SHA256SUMS").write_bytes(sums)
    if tamper_after:
        with gzip.open(arch / tamper_after, "ab") as fh:
            fh.write(b'{"t":1,"src":"BIN"}\n')
    return arch, hashlib.sha256(sums).hexdigest()


def argv_for(arch: Path, pin: str, out: Path, extra=()):
    return ["--archive", str(arch), "--expected-sha256sums", pin, "--out-dir", str(out), "--quiet", *extra]


def run(arch: Path, pin: str, out: Path, extra=()):
    code = qr.run_report(argv_for(arch, pin, out, extra))
    assert code == 0
    return out


def load_day(out: Path, day=DAY):
    return json.loads((out / "qa" / f"qa_{day}.json").read_text(encoding="utf-8"))


def load_manifest(out: Path):
    return json.loads((out / "input_manifest.json").read_text(encoding="utf-8"))


def read_csv(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    return header, [dict(zip(header, line.split(","))) for line in lines[1:]]


def rec_name(sid=SID, day=DAY):
    return f"recorder_{sid}_{day}.jsonl.gz"


def side_name(day=DAY):
    return f"venue_trades_{day}.jsonl.gz"


class Task7QATests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.out = self.root / "out"

    def tearDown(self):
        self._tmp.cleanup()

    # ---- gates -----------------------------------------------------------
    def test_wrong_self_pin_refuses(self):
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        wrong = "0" * 64
        with self.assertRaises(qr.ArchiveRefused):
            qr.run_report(["--archive", str(arch), "--expected-sha256sums", wrong, "--out-dir", str(self.out), "--quiet"])
        self.assertFalse(self.out.exists(), "nothing may be written when the self-pin fails")
        # the exact same archive with the right pin runs
        run(arch, pin, self.out)

    def test_tampered_file_refuses(self):
        arch, pin = build_archive(self.root, {rec_name(): standard_window()}, tamper_after=rec_name())
        with self.assertRaises(qr.ArchiveRefused) as cm:
            qr.run_report(["--archive", str(arch), "--expected-sha256sums", pin, "--out-dir", str(self.out), "--quiet"])
        self.assertIn("hash mismatch", str(cm.exception))

    def test_missing_listed_file_refuses(self):
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        (arch / rec_name()).unlink()
        with self.assertRaises(qr.ArchiveRefused) as cm:
            qr.run_report(["--archive", str(arch), "--expected-sha256sums", pin, "--out-dir", str(self.out), "--quiet"])
        self.assertIn("missing", str(cm.exception))

    # ---- QMS #83 item 1: archive write protection ------------------------------
    def test_out_dir_equal_inside_or_parent_of_archive_refused(self):
        """QMS #83 item 1: --out-dir equal to, inside, or a parent of the archive
        must be refused BEFORE anything is written, also when spelled through a
        lexically different path ('..' segments) that resolves into the archive."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        before = sorted(p.name for p in arch.iterdir())
        alias = arch.parent / ".." / arch.parent.name / arch.name     # resolves to the archive
        for out in (arch, arch / "qa", self.root, alias, alias / "deeper" / "qa"):
            with self.assertRaises(qr.ArchiveRefused, msg=f"out-dir {out} must be refused"):
                qr.run_report(argv_for(arch, pin, out))
        self.assertEqual(sorted(p.name for p in arch.iterdir()), before, "the archive must stay untouched")
        self.assertFalse((self.root / "qa").exists(), "no output may be written below a refused out-dir")
        # a sibling directory is fine
        run(arch, pin, self.out)
        self.assertTrue((self.out / "input_manifest.json").exists())

    def test_out_dir_through_junction_into_archive_refused(self):
        """QMS #83 item 1: containment is checked on RESOLVED paths, so a reparse
        point / symlink that leads into the archive is refused too."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        link = self.root / "link_to_archive"
        try:
            if sys.platform == "win32":
                import _winapi
                _winapi.CreateJunction(str(arch), str(link))
            else:
                os.symlink(arch, link, target_is_directory=True)
        except (OSError, AttributeError, NotImplementedError) as exc:   # pragma: no cover - depends on privileges
            self.skipTest(f"cannot create a directory link here: {exc}")
        before = sorted(p.name for p in arch.iterdir())
        with self.assertRaises(qr.ArchiveRefused):
            qr.run_report(argv_for(arch, pin, link / "qa_out"))
        self.assertEqual(sorted(p.name for p in arch.iterdir()), before)

    def test_sha256sums_duplicate_entry_refused(self):
        """QMS #83 item 1: a name listed twice in SHA256SUMS is refused."""
        rows = standard_window()
        digest = hashlib.sha256(b"").hexdigest()      # value irrelevant: the duplicate NAME is the defect
        arch, pin = build_archive(self.root, {rec_name(): rows},
                                  extra_sums_lines=[f"{digest} *{rec_name()}\n"])
        with self.assertRaises(qr.ArchiveRefused) as cm:
            qr.run_report(argv_for(arch, pin, self.out))
        self.assertIn("duplicate", str(cm.exception).lower())
        self.assertFalse(self.out.exists())

    # ---- classification ---------------------------------------------------
    def test_schema2_file_excluded_and_v3_continuation_classified(self):
        v2 = [dict(session_start(WTS - 90000, sid="1789485325", schema=2)), book(WTS - 89000, 0.5, 0.6, 1.0)]
        v3_day1 = standard_window()
        # the next day's file of the same v3 session has no session_start header
        v3_day2 = [book(WTS + 86400, 0.5, 0.51, (WTS + 86400) * 1000, wts=WTS + 86400)]
        files = {"recorder_1789485325_20260916.jsonl.gz": v2, rec_name(): v3_day1,
                 rec_name(day="20260918"): v3_day2}
        arch, pin = build_archive(self.root, files)
        run(arch, pin, self.out)
        man = load_manifest(self.out)
        by_name = {f["name"]: f for f in man["files"]}
        self.assertEqual(by_name["recorder_1789485325_20260916.jsonl.gz"]["class"], "excluded_pre_cutover")
        self.assertFalse(by_name["recorder_1789485325_20260916.jsonl.gz"]["scanned_in_this_run"])
        self.assertEqual(by_name[rec_name()]["class"], "v3_recorder")
        self.assertEqual(by_name[rec_name(day="20260918")]["class"], "v3_recorder",
                         "a later daily file of a schema-3 session is classified v3 without a header")
        self.assertTrue((self.out / "qa" / "qa_20260918.json").exists())
        self.assertFalse((self.out / "qa" / "qa_20260916.json").exists())
        self.assertEqual(man["sessions"]["1789485325"]["schema_version"], 2)

    # ---- integrity ----------------------------------------------------------
    def test_malformed_line_is_counted_not_skipped(self):
        rows = standard_window()
        rows.insert(5, b'{"t":1789603200.5,"src":"PM_BOOK",,,')   # broken JSON
        rows.insert(6, b"not json at all")
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        f = rep["files"][0]
        self.assertEqual(f["malformed_lines"], 2)
        self.assertEqual(f["malformed_examples"], [6, 7])
        self.assertEqual(f["lines"], len(rows))
        self.assertEqual(rep["1_integrity_coverage"]["malformed_lines"], 2)

    def test_keepalive_is_not_a_genuine_observation(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.50, 0.51, (t0 + 1.0) * 1000),          # genuine
                book(t0 + 2.0, 0.50, 0.51, None, k=1),                   # keepalive, 1 s later
                trade(t0 + 2.5, (t0 + 2.4) * 1000, tx=tx_hash(1)),
                reap(t0 + 910, 1)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        streams = rep["1_integrity_coverage"]["rows_by_stream"]
        self.assertEqual(streams["PM_BOOK_genuine"], 1)
        self.assertEqual(streams["PM_BOOK_keepalive"], 1)
        # the reference is the GENUINE book 1.5 s before, not the keepalive 0.5 s before
        age = rep["3_timing_eligibility"]["reference_book"]["age_ms"]
        self.assertAlmostEqual(age["p50"], 1500.0, places=3)
        self.assertEqual(rep["3_timing_eligibility"]["keepalive_share_of_pm_book"]["num"], 1)
        self.assertEqual(rep["3_timing_eligibility"]["keepalive_share_of_pm_book"]["den"], 2)

    def test_gap_61s_breaches_and_59s_does_not(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        # UP: rows at 0, 61 (gap 61 s), then every second to the end
        rows.append(book(t0 + 0.0, 0.5, 0.51, t0 * 1000, leg="UP"))
        rows.append(book(t0 + 61.0, 0.5, 0.51, (t0 + 61) * 1000, leg="UP"))
        # DN: rows at 0, 59 (gap 59 s)
        rows.append(book(t0 + 0.0, 0.49, 0.5, t0 * 1000, leg="DN"))
        rows.append(book(t0 + 59.0, 0.49, 0.5, (t0 + 59) * 1000, leg="DN"))
        for s in range(62, 900):
            rows.append(book(t0 + s, 0.5, 0.51, (t0 + s) * 1000, leg="UP"))
            rows.append(book(t0 + s, 0.49, 0.5, (t0 + s) * 1000, leg="DN"))
        rows.append(reap(t0 + 910, 0))
        arch, pin = build_archive(self.root, {rec_name(): rows})
        run(arch, pin, self.out)
        sil = (self.out / "qa" / "silence_windows.csv").read_text(encoding="utf-8").splitlines()
        header = sil[0].split(",")
        table = {r[header.index("leg")]: r for r in (line.split(",") for line in sil[1:])}
        self.assertEqual(table["UP"][header.index("longest_gap_s")], "61")
        self.assertEqual(table["UP"][header.index("breaches_threshold")], "1")
        self.assertEqual(table["DN"][header.index("longest_gap_s")], "59")
        self.assertEqual(table["DN"][header.index("breaches_threshold")], "0")

    def test_leading_silence_breaches(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        rows.append(book(t0 - 5.0, 0.5, 0.51, (t0 - 5) * 1000, leg="UP"))   # prefetch row, outside the nominal interval
        for s in range(61, 900):                                           # first genuine row 61 s after window_ts
            rows.append(book(t0 + s, 0.5, 0.51, (t0 + s) * 1000, leg="UP"))
            rows.append(book(t0 + s, 0.49, 0.5, (t0 + s) * 1000, leg="DN"))
        rows.append(reap(t0 + 910, 0))
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        breaching = rep["1_integrity_coverage"]["silence"]["breaching"]
        self.assertEqual(len(breaching), 2)
        up = [b for b in breaching if b["leg"] == "UP"][0]
        self.assertEqual(up["first_gap_s"], 61)
        self.assertEqual(up["genuine_rows_outside_window"], 1)
        self.assertLess(up["longest_gap_s"], 60)

    def test_timestamp_extrema_separate_from_file_order_endpoints(self):
        """QMS #83 associated correction: the tape has backsteps, so the first/last
        recorded rows (file order) and the min/max valid timestamps are reported
        separately and must not be conflated."""
        t0 = WTS
        rows = standard_window(trades=1, with_reap=False)
        rows.append(book(t0 - 400.0, 0.5, 0.51, (t0 - 400) * 1000))      # backstep below the first row's t
        rows.append(reap(t0 + 910.0, 1))
        rows.append(book(t0 + 905.0, 0.5, 0.51, (t0 + 905) * 1000))      # last row is NOT the max timestamp
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        f = rep["files"][0]
        self.assertEqual((f["first_t"], f["last_t"]), (t0 - 300, t0 + 905), "file-order endpoints")
        self.assertEqual((f["min_t"], f["max_t"]), (t0 - 400, t0 + 910), "timestamp extrema")
        i1 = rep["1_integrity_coverage"]
        self.assertEqual((i1["first_t"], i1["last_t"]), (t0 - 300, t0 + 905))
        self.assertEqual((i1["min_t"], i1["max_t"]), (t0 - 400, t0 + 910))
        self.assertGreaterEqual(f["t_backsteps"]["count"], 2)
        header, _ = read_csv(self.out / "qa" / "qa_summary.csv")
        for col in ("first_t_utc", "last_t_utc", "min_t_utc", "max_t_utc"):
            self.assertIn(col, header)

    def test_trade_without_t_counted_in_totals(self):
        """QMS #83 associated correction: a PM_TRADE whose `t` is missing or not
        finite still counts in the PM_TRADE total and in the normalisation
        population; rows_without_t is a SUB-count, not a replacement."""
        rows = standard_window(trades=2, with_reap=False)
        no_t = trade(WTS + 5.0, (WTS + 4.9) * 1000, tx=tx_hash(77))
        del no_t["t"]
        nan_t = trade(WTS + 6.0, (WTS + 5.9) * 1000, tx=tx_hash(78))
        nan_t["t"] = float("nan")
        rows += [no_t, nan_t, reap(WTS + 910.0, 4)]                 # the recorder counted all four
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        streams = rep["1_integrity_coverage"]["rows_by_stream"]
        self.assertEqual(streams["PM_TRADE"], 4)
        self.assertEqual(streams["rows_without_t"], 2)
        norm = rep["2_identity_accounting"]["trade_normalisation"]
        self.assertEqual(norm["rows_checked"], 4)
        self.assertEqual(norm["rows_failing"], 0)
        self.assertEqual(rep["2_identity_accounting"]["reaps"]["match"], 1, "the reap counter includes t-less rows")
        self.assertEqual(rep["3_timing_eligibility"]["trade_t_missing"], 2)

    # ---- timing & eligibility -------------------------------------------------
    def test_inversion_counted(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.50, 0.51, (t0 + 1.0) * 1000),              # book venue stamp = +1.000 s
                trade(t0 + 1.1, (t0 + 0.9) * 1000, tx=tx_hash(1)),           # trade venue stamp = +0.900 s: book is LATER
                book(t0 + 2.0, 0.50, 0.51, (t0 + 2.0) * 1000),
                trade(t0 + 2.1, (t0 + 2.0) * 1000, tx=tx_hash(2)),           # equal stamps
                book(t0 + 3.0, 0.50, 0.51, (t0 + 3.0) * 1000),
                trade(t0 + 3.1, (t0 + 3.05) * 1000, tx=tx_hash(3)),          # book earlier: the normal case
                reap(t0 + 910, 3)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rb = load_day(run(arch, pin, self.out))["3_timing_eligibility"]["reference_book"]
        self.assertEqual(rb["venue_later_inversion"], {"num": 1, "den": 3, "share": 0.333333})
        self.assertEqual(rb["venue_equal"], 1)
        self.assertEqual(rb["venue_earlier"], 1)
        self.assertEqual(rb["no_reference"], 0)

    def test_locked_book_is_ineligible(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.50, 0.50, (t0 + 1.0) * 1000),              # locked: bid == ask
                trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(1)),
                book(t0 + 2.0, 0.52, 0.51, (t0 + 2.0) * 1000),              # crossed
                trade(t0 + 2.1, (t0 + 2.05) * 1000, tx=tx_hash(2)),
                book(t0 + 3.0, None, 0.51, (t0 + 3.0) * 1000),              # one-sided
                trade(t0 + 3.1, (t0 + 3.05) * 1000, tx=tx_hash(3)),
                book(t0 + 4.0, 0.50, 0.51, (t0 + 4.0) * 1000),              # eligible
                trade(t0 + 4.1, (t0 + 4.05) * 1000, tx=tx_hash(4)),
                reap(t0 + 910, 4)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        rb = rep["3_timing_eligibility"]["reference_book"]
        self.assertEqual(rb["ref_locked_crossed"], 2)
        self.assertEqual(rb["ref_missing_side"], 1)
        self.assertEqual(rb["ref_eligible"], {"num": 1, "den": 4, "share": 0.25})
        avail = rep["5_research_availability"]
        self.assertEqual(avail["fresh_eligible_reference"]["num"], 1)
        # only the last trade has an eligible book after it?  none does: nothing follows trade 4
        self.assertEqual(avail["next_eligible_book_within_s"]["1"]["num"], 1)   # trade 3 -> eligible book at +4.0
        self.assertEqual(avail["no_next_eligible_book_in_run"], 1)

    def test_eligibility_requires_finite_in_range_prices_and_threshold_refuses_nan(self):
        """QMS #83 associated correction: the eligibility predicate rejects
        non-numeric, bool, nan, inf and out-of-[0,1] prices (they are neither
        'eligible' nor 'locked/crossed'); a nan or non-positive silence threshold
        is refused at argument parsing."""
        t0 = WTS
        bad_books = [(float("nan"), 0.51), (True, 0.51), (-0.1, 0.51), (0.5, 1.5), ("0.5", 0.51),
                     (float("inf"), 0.51), (0.5, float("-inf"))]
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        for i, (bid, ask) in enumerate(bad_books):
            rows.append(book(t0 + 1.0 + i, bid, ask, (t0 + 1.0 + i) * 1000))
            rows.append(trade(t0 + 1.5 + i, (t0 + 1.4 + i) * 1000, tx=tx_hash(i + 1)))
        rows.append(reap(t0 + 910, len(bad_books)))
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rb = load_day(run(arch, pin, self.out))["3_timing_eligibility"]["reference_book"]
        self.assertEqual(rb["ref_invalid_value"], len(bad_books))
        self.assertEqual(rb["ref_eligible"]["num"], 0)
        self.assertEqual(rb["ref_locked_crossed"], 0)
        self.assertEqual(rb["ref_missing_side"], 0)
        for v in (float("nan"), 0.5, -1.0, 1.0, 2.0):
            self.assertFalse(qr.is_eligible_book(v, 0.51) if v != 0.5 else qr.is_eligible_book(0.5, v))
        self.assertTrue(qr.is_eligible_book(0.5, 0.51))
        self.assertFalse(qr.is_eligible_book(True, 0.51))
        for bad in ("nan", "0", "-5", "inf"):
            with self.assertRaises(SystemExit, msg=f"--silence-threshold-s {bad} must be refused"):
                qr.run_report(argv_for(arch, pin, self.root / "o2", ["--silence-threshold-s", bad]))
            self.assertFalse((self.root / "o2").exists())

    # ---- QMS #83 item 8: research availability counts ------------------------------
    def test_next_book_requires_strictly_later_stamp_and_nominal_boundary(self):
        """QMS #83 item 8: the 'next eligible book within h' diagnostic count only
        admits a GENUINE eligible book stamped strictly AFTER the notification on
        the receipt clock and BEFORE the nominal window end; a book stamped before
        the notification (tape backstep) or after end_ts never counts."""
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.50, 0.51, (t0 + 1.0) * 1000),
                trade(t0 + 5.0, (t0 + 4.9) * 1000, tx=tx_hash(2)),
                book(t0 + 5.4, 0.50, 0.51, (t0 + 5.4) * 1000),              # 0.4 s after trade 2: within every horizon
                trade(t0 + 10.0, (t0 + 9.9) * 1000, tx=tx_hash(1)),
                book(t0 + 0.5, 0.50, 0.51, (t0 + 0.5) * 1000),              # stamped 9.5 s BEFORE trade 1 (backstep)
                book(t0 + 900.5, 0.50, 0.51, (t0 + 900.5) * 1000),          # after the nominal end: not available
                trade(t0 + 901.0, (t0 + 900.9) * 1000, tx=tx_hash(3)),      # trade itself outside the nominal interval
                reap(t0 + 910, 3)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        avail = load_day(run(arch, pin, self.out))["5_research_availability"]
        nxt = avail["next_eligible_book_within_s"]
        self.assertEqual({h: v["num"] for h, v in nxt.items()}, {"1": 1, "10": 1, "60": 1, "300": 1})
        self.assertEqual(nxt["1"]["den"], 2, "population = trades inside the nominal interval")
        self.assertEqual(avail["trades_in_nominal_interval"], 2)
        self.assertEqual(avail["trades_outside_nominal_interval"], 1)
        self.assertEqual(avail["no_next_eligible_book_in_run"], 1)
        self.assertEqual(avail["no_next_eligible_book_in_run_window_ended_in_run"], 1)
        self.assertIn("diagnostic availability count", avail["label"])
        self.assertIn("NOT", avail["definition"])

    # ---- identity & accounting ----------------------------------------------
    def test_reap_counter_mismatch_detected_and_match_accepted(self):
        good = standard_window(trades=3, with_reap=True)
        arch, pin = build_archive(self.root, {rec_name(): good})
        reaps = load_day(run(arch, pin, self.out))["2_identity_accounting"]["reaps"]
        self.assertEqual((reaps["match"], reaps["mismatch"], reaps["missing"]), (1, 0, 0))
        bad = standard_window(trades=3, with_reap=False) + [reap(WTS + 910, 4)]   # counter says 4, rows say 3
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): bad})
        out2 = self.root / "out2"
        reaps2 = load_day(run(arch2, pin2, out2))["2_identity_accounting"]["reaps"]
        self.assertEqual((reaps2["match"], reaps2["mismatch"]), (0, 1))
        self.assertEqual(reaps2["mismatch_records"][0]["diffs"], {"logged": {"counter": 4, "rows": 3}})

    def test_reap_reconciliation_is_session_scoped(self):
        """A window split across two sessions: old session has 2 trades and
        stops without reaping; new session has 3 trades and reaps 3.  No
        false mismatch may arise from comparing 3 against 5."""
        t0 = WTS
        old = [session_start(t0 - 300, sid="1789555227"), feed_start(t0 - 120), pm_subscribe(t0 - 120),
               book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
               trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(1)),
               trade(t0 + 1.2, (t0 + 1.15) * 1000, tx=tx_hash(2)),
               session_stop(t0 + 7.0)]
        new_sid = "1789603208"
        new = [session_start(t0 + 8.0, sid=new_sid), feed_start(t0 + 8.5), pm_subscribe(t0 + 8.5),
               book(t0 + 9.0, 0.5, 0.51, (t0 + 9) * 1000),
               trade(t0 + 9.1, (t0 + 9.05) * 1000, tx=tx_hash(3)),
               trade(t0 + 9.2, (t0 + 9.15) * 1000, tx=tx_hash(4)),
               trade(t0 + 9.3, (t0 + 9.25) * 1000, tx=tx_hash(5)),
               reap(t0 + 910, 3)]
        arch, pin = build_archive(self.root, {rec_name(sid="1789555227"): old, rec_name(sid=new_sid): new})
        rep = load_day(run(arch, pin, self.out))
        reaps = rep["2_identity_accounting"]["reaps"]
        self.assertEqual(reaps["mismatch"], 0)
        self.assertEqual(reaps["match"], 1)
        self.assertEqual(reaps["missing"], 1)
        self.assertEqual(reaps["missing_records"][0]["session_id"], "1789555227")
        self.assertEqual(reaps["missing_records"][0]["reason"], "reap_missing_session_stopped")
        self.assertEqual(reaps["missing_records"][0]["rows"]["logged"], 2)
        self.assertEqual(rep["1_integrity_coverage"]["rows_by_stream"]["PM_TRADE"], 5)
        # the new session never logs session_stop and its file is the last of the session
        # in the archive, so its window is also flagged open_at_snapshot
        reasons = sorted(p["reason"] for p in rep["1_integrity_coverage"]["partial_windows"])
        self.assertEqual(reasons, ["open_at_snapshot", "session_first", "session_first", "session_last"])

    def test_duplicate_reap_and_missing_reap_for_zero_trade_window(self):
        """QMS #83 item 4: lifecycle expectations come from DISCOVERED windows.  A
        second reap for the same (session, cid) is duplicate_reap, not a second
        match; a discovered window with books but no trades and no reap is a
        missing reap with its reason category."""
        t0 = WTS
        rows = standard_window(trades=3, with_reap=True)
        rows.append(reap(t0 + 918.0, 3))                                   # identical second reap
        # zero-trade window discovered in the same session, never reaped although the
        # session lived well past end_ts + linger (10 s)
        w2 = t0 + 900
        rows += [feed_start(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 pm_subscribe(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 book(w2 + 1.0, 0.5, 0.51, (w2 + 1) * 1000, cid=CID2, wts=w2),
                 book(w2 + 899.0, 0.5, 0.51, (w2 + 899) * 1000, cid=CID2, wts=w2),
                 session_stop(w2 + 900 + 60.0)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        reaps = rep["2_identity_accounting"]["reaps"]
        self.assertEqual(reaps["records"], 2)
        self.assertEqual((reaps["match"], reaps["duplicate"], reaps["mismatch"]), (0, 2, 0))
        self.assertEqual(reaps["windows_with_duplicate_reaps"], [CID])
        self.assertEqual(reaps["missing"], 1)
        self.assertEqual(reaps["missing_records"][0]["cid"], CID2)
        self.assertEqual(reaps["missing_records"][0]["reason"], "reap_missing_unexplained")
        self.assertEqual(reaps["missing_records"][0]["rows"]["logged"], 0)
        self.assertEqual(reaps["expected_from_discovery"], 2)
        self.assertEqual(rep["1_integrity_coverage"]["rows_by_stream"]["PM_TRADE"], 3)
        # a session that stops BEFORE the reap is due is a different reason
        rows2 = standard_window(trades=1, with_reap=False) + [session_stop(t0 + 905.0)]   # due at +910
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): rows2})
        reaps2 = load_day(run(arch2, pin2, self.root / "out2"))["2_identity_accounting"]["reaps"]
        self.assertEqual(reaps2["missing_by_reason"], {"reap_missing_session_stopped": 1})

    def test_duplicate_tx_hashes_counted_but_both_notifications_kept(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(7)),
                trade(t0 + 1.2, (t0 + 1.05) * 1000, tx=tx_hash(7)),     # same hash again
                trade(t0 + 1.3, (t0 + 1.25) * 1000, tx=tx_hash(8)),
                reap(t0 + 910, 3)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        dup = rep["2_identity_accounting"]["duplicate_tx"]
        self.assertEqual(dup["hashes_seen_more_than_once"], 1)
        self.assertEqual(dup["extra_notifications_with_repeated_hash"], 1)
        self.assertEqual(dup["distinct_tx"], 2)
        self.assertEqual(rep["1_integrity_coverage"]["rows_by_stream"]["PM_TRADE"], 3, "both kept")
        self.assertEqual(rep["2_identity_accounting"]["reaps"]["match"], 1, "reap compares rows, not hashes")

    def test_trade_normalisation_failure_and_null_tx(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                trade(t0 + 1.1, (t0 + 1.05) * 1000, px=0.5, tx=tx_hash(1), raw_overrides={"price": "0.51"}),
                trade(t0 + 1.2, (t0 + 1.15) * 1000, tx=tx_hash(2), leg="DN"),          # tok is UP but leg says DN
                dict(trade(t0 + 1.3, (t0 + 1.25) * 1000, tx=tx_hash(3)), tx=None,
                     raw={"market": CID, "asset_id": TOK_UP, "price": "0.5", "size": "10.0", "side": "BUY",
                          "timestamp": str(int((t0 + 1.25) * 1000)), "fee_rate_bps": "0",
                          "transaction_hash": "0xBAD"}),  # no valid hash -> tx None is CORRECT
                reap(t0 + 910, 3, no_txhash=1)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        norm = rep["2_identity_accounting"]["trade_normalisation"]
        self.assertEqual(norm["rows_failing"], 2)
        self.assertEqual(norm["failures_by_field"], {"leg": 1, "px": 1})
        self.assertEqual(rep["2_identity_accounting"]["null_tx"], {"num": 1, "den": 3, "share": 0.333333})
        self.assertEqual(rep["2_identity_accounting"]["reaps"]["match"], 1)

    def test_normalisation_domain_and_identity_rules(self):
        """QMS #83 item 2: the recorder's ACTUAL normalisation rules are applied
        (domains and identity, not equality to raw).  Every row below agreed
        with its raw payload and was reported as zero failures before."""
        t0 = WTS
        e = lambda s: (t0 + s) * 1000  # noqa: E731
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.5, 0.51, e(1.0)),
                # negative fee: the recorder nulls fee_bps and lists it in inv; this row kept -5.0 and no inv
                trade(t0 + 1.1, e(1.05), tx=tx_hash(1), fee_bps=-5.0, raw_overrides={"fee_rate_bps": "-5"}),
                # invented inv: exch is valid, so inv must be absent
                trade(t0 + 1.2, e(1.15), tx=tx_hash(2), inv=["exch"]),
                # raw.market is another market
                trade(t0 + 1.3, e(1.25), tx=tx_hash(3), raw_overrides={"market": CID2}),
                # wts / slug / span disagree with the cid's discovery (feed_start)
                trade(t0 + 1.4, e(1.35), tx=tx_hash(4), row_overrides={"wts": t0 + 900}),
                trade(t0 + 1.5, e(1.45), tx=tx_hash(5), row_overrides={"slug": "btc-updown-15m-0"}),
                trade(t0 + 1.6, e(1.55), tx=tx_hash(6), row_overrides={"span": 5}),
                # out-of-domain primary fields that raw and row AGREE on: the recorder would have
                # written a PM_TRADE_REJECT (why=field) instead of a PM_TRADE
                trade(t0 + 1.7, e(1.65), tx=tx_hash(7), px=-0.2),
                trade(t0 + 1.8, e(1.75), tx=tx_hash(8), sz=-3.0),
                trade(t0 + 1.9, e(1.85), tx=tx_hash(9), side="HOLD"),
                trade(t0 + 2.0, e(1.95), tx=tx_hash(10), px=1.0),
                # tok agrees with raw but is not one of the cid's two tokens
                trade(t0 + 2.1, e(2.05), tx=tx_hash(11), tok=TOK_UP2),
                # tx kept although raw carries no valid hash (should be null + counted no_txhash)
                trade(t0 + 2.2, e(2.15), tx=tx_hash(12), raw_overrides={"transaction_hash": "nope"}),
                # inv in the wrong order (recorder order is fee_bps first, then exch)
                trade(t0 + 2.3, e(2.25), tx=tx_hash(13), fee_bps=None, inv=["exch", "fee_bps"],
                      raw_overrides={"fee_rate_bps": "x", "timestamp": "y"}, row_overrides={"exch": None}),
                reap(t0 + 910, 13, inv_field=2)]                            # two rows carry an inv key
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        norm = rep["2_identity_accounting"]["trade_normalisation"]
        self.assertEqual(norm["rows_checked"], 13)
        self.assertEqual(norm["rows_failing"], 13)
        by = norm["failures_by_field"]
        self.assertEqual(by["fee_bps"], 1)
        self.assertEqual(by["inv"], 3, "negative fee without inv, invented inv, wrong order")
        self.assertEqual(by["market"], 1)
        self.assertEqual((by["wts"], by["slug"], by["span"]), (1, 1, 1))
        self.assertEqual(by["px"], 2, "px -0.2 and px 1.0 are outside (0, 1)")
        self.assertEqual(by["sz"], 1)
        self.assertEqual(by["side"], 1)
        self.assertEqual(by["tok"], 1)
        self.assertEqual(by["tx"], 1)
        self.assertIn("rules", norm)
        self.assertEqual(rep["2_identity_accounting"]["reaps"]["match"], 1)

    def test_valid_nulled_secondary_fields_with_inv_are_correct(self):
        """QMS #83 item 3: a correctly NULLED invalid secondary field whose name is
        listed in inv (recorder order) is correct normalisation, not a failure."""
        t0 = WTS
        e = lambda s: (t0 + s) * 1000  # noqa: E731
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.5, 0.51, e(1.0)),
                trade(t0 + 1.1, e(1.05), tx=tx_hash(1), inv=["exch"],
                      raw_overrides={"timestamp": "not-a-number"}, row_overrides={"exch": None}),
                trade(t0 + 1.2, e(1.15), tx=tx_hash(2), inv=["exch"],
                      raw_overrides={"timestamp": "0"}, row_overrides={"exch": None}),            # <= 0 is invalid
                trade(t0 + 1.3, e(1.25), tx=tx_hash(3), fee_bps=None, inv=["fee_bps"],
                      raw_overrides={"fee_rate_bps": "-1"}),
                trade(t0 + 1.4, e(1.35), tx=tx_hash(4), fee_bps=None, inv=["fee_bps", "exch"],
                      raw_overrides={"fee_rate_bps": None, "timestamp": None}, row_overrides={"exch": None}),
                trade(t0 + 1.5, e(1.45), tx=tx_hash(5), fee_bps=12.5, raw_overrides={"fee_rate_bps": "12.5"}),
                reap(t0 + 910, 5, inv_field=4)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        norm = rep["2_identity_accounting"]["trade_normalisation"]
        self.assertEqual(norm["rows_checked"], 5)
        self.assertEqual(norm["rows_failing"], 0, norm["failures_by_field"])
        self.assertEqual(rep["2_identity_accounting"]["inv_present"]["num"], 4)
        self.assertEqual(rep["3_timing_eligibility"]["trade_exch_missing"], 3)
        self.assertEqual(rep["2_identity_accounting"]["reaps"]["match"], 1)

    def test_feed_start_and_slug_checks(self):
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120, slug="btc-updown-15m-wrong"),
                feed_start(t0 - 100, end_ts=float(t0 + 901)),                # repeated, disagreeing
                pm_subscribe(t0 - 120, tokens=(TOK_UP, TOK_UP)),            # not the pair
                book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000), reap(t0 + 910, 0)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        ident = load_day(run(arch, pin, self.out))["2_identity_accounting"]
        self.assertEqual(ident["feed_start_disagreements"], [CID])
        self.assertEqual(ident["slug_mismatch"], [CID])
        self.assertEqual(ident["pm_subscribe_mismatch"], [CID])
        self.assertEqual(ident["end_ts_mismatch"], [], "the first feed_start is the reference")

    def test_discovery_validation_tokens_list_subscribe_length_row_metadata_header(self):
        """QMS #83 associated correction: tokens_up_dn is validated as a LIST of
        exactly two distinct canonical uint256 decimals (no set dedup);
        pm_subscribe must be a list of length 2 equal as a set to the pair; every
        PM_BOOK row's (slug, wts, span) must match its cid's discovery; the
        session header must be schema 3 with span_min 15 and also_m5 false."""
        t0 = WTS
        rows = [session_start(t0 - 300, args={"span_min": 5, "also_m5": True}),
                feed_start(t0 - 120, tokens=(TOK_UP, TOK_DN, TOK_UP)),                 # cardinality 3 as a list
                pm_subscribe(t0 - 120, tokens=(TOK_UP, TOK_DN, TOK_DN)),               # set-equal but length 3
                book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                book(t0 + 2.0, 0.5, 0.51, (t0 + 2) * 1000, slug="btc-updown-15m-999"),  # slug != discovery
                book(t0 + 3.0, 0.5, 0.51, (t0 + 3) * 1000, span=5),                      # span != discovery
                feed_start(t0 - 110, cid=CID2, wts=t0 + 900, tokens=(TOK_UP2, "0" + TOK_DN2)),   # non-canonical
                pm_subscribe(t0 - 110, cid=CID2, wts=t0 + 900, tokens=(TOK_UP2, "0" + TOK_DN2)),
                book(t0 + 4.0, 0.5, 0.51, (t0 + 4) * 1000, cid=CID2, wts=t0 + 800,
                     slug=f"btc-updown-15m-{t0 + 900}"),                               # wts != discovery (slug agrees)
                reap(t0 + 910, 0), reap(t0 + 1810, 0, cid=CID2, wts=t0 + 900)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        ident = rep["2_identity_accounting"]
        self.assertEqual(ident["token_pair_invalid"], sorted([CID, CID2]))
        self.assertEqual(ident["pm_subscribe_mismatch"], [CID])
        self.assertEqual(ident["book_discovery_mismatch"]["rows"], 3)
        self.assertEqual(ident["book_discovery_mismatch"]["by_field"], {"slug": 1, "span": 1, "wts": 1})
        hdr = ident["session_header_consistency"]
        self.assertEqual(len(hdr), 1)
        self.assertEqual((hdr[0]["schema_version_ok"], hdr[0]["span_min_ok"], hdr[0]["also_m5_ok"], hdr[0]["consistent"]),
                         (True, False, False, False))
        self.assertTrue(qr.is_uint256_decimal(TOK_UP))
        self.assertFalse(qr.is_uint256_decimal("0" + TOK_DN2))
        self.assertFalse(qr.is_uint256_decimal(str(2 ** 256)))
        self.assertTrue(qr.is_uint256_decimal(str(2 ** 256 - 1)))
        self.assertFalse(qr.tokens_pair_valid([TOK_UP, TOK_DN, TOK_UP]))
        self.assertFalse(qr.tokens_pair_valid([TOK_UP, TOK_UP]))
        self.assertFalse(qr.tokens_pair_valid((TOK_UP, TOK_DN)), "a list, not a tuple/set")
        self.assertTrue(qr.tokens_pair_valid([TOK_UP, TOK_DN]))

    # ---- QMS #83 item 5: file chain --------------------------------------------------
    def test_missing_day_file_reported_and_reap_not_comparable(self):
        """QMS #83 item 5: a session with files for Sept 17 and 19 but none for
        Sept 18 must report the missing day; a reap on the 19th whose window rows
        may lie in the missing day is not_comparable_missing_file, never a match."""
        t0 = WTS
        d19 = t0 + 2 * 86400                       # 2026-09-19 00:00:00Z
        rows17 = standard_window(trades=2)
        # window at 00:00 on the 19th: its feed_start / prefetch rows (23:58 on the 18th) are in the missing file
        rows19 = [book(d19 + 1.0, 0.5, 0.51, (d19 + 1) * 1000, cid=CID3, wts=d19),
                  trade(d19 + 1.1, (d19 + 1.05) * 1000, tx=tx_hash(31), cid=CID3, wts=d19),
                  reap(d19 + 910.0, 1, cid=CID3, wts=d19),
                  # window at 00:15 on the 19th: fully inside the processed file -> comparable
                  feed_start(d19 + 900 - 120, cid=CID2, wts=d19 + 900, tokens=(TOK_UP2, TOK_DN2)),
                  pm_subscribe(d19 + 900 - 120, cid=CID2, wts=d19 + 900, tokens=(TOK_UP2, TOK_DN2)),
                  book(d19 + 901.0, 0.5, 0.51, (d19 + 901) * 1000, cid=CID2, wts=d19 + 900),
                  trade(d19 + 901.1, (d19 + 901.05) * 1000, tx=tx_hash(32), cid=CID2, wts=d19 + 900, tok=TOK_UP2),
                  reap(d19 + 1810.0, 1, cid=CID2, wts=d19 + 900)]
        arch, pin = build_archive(self.root, {rec_name(): rows17, rec_name(day="20260919"): rows19})
        run(arch, pin, self.out)
        rep17, rep19 = load_day(self.out), load_day(self.out, "20260919")
        for rep in (rep17, rep19):
            chain = rep["1_integrity_coverage"]["session_file_chain"]
            self.assertEqual(len(chain), 1)
            self.assertEqual(chain[0]["missing_day_files"], ["20260918"])
            self.assertEqual(chain[0]["dates_in_archive"], ["20260917", "20260919"])
            self.assertEqual(chain[0]["dates_not_selected"], [])
            self.assertEqual(rep["1_integrity_coverage"]["missing_day_files"], ["20260918"])
        reaps = rep19["2_identity_accounting"]["reaps"]
        self.assertEqual(reaps["match"], 1)
        self.assertEqual(reaps["not_comparable"], 1)
        self.assertEqual(reaps["not_comparable_by_reason"], {"not_comparable_missing_file": 1})
        self.assertEqual(reaps["not_comparable_records"][0]["cid"], CID3)
        man = load_manifest(self.out)
        self.assertEqual(man["sessions"][SID]["missing_day_files"], ["20260918"])
        header, rows = read_csv(self.out / "qa" / "qa_summary.csv")
        self.assertIn("missing_day_files", header)
        self.assertEqual(rows[0]["missing_day_files"], "20260918")
        lheader, lrows = read_csv(self.out / "qa" / "session_ledger.csv")
        self.assertEqual(lrows[0]["missing_day_files"], "20260918")
        # the same two files with the 18th present but NOT selected: deliberately unprocessed, not absent
        (self.root / "b").mkdir()
        rows18 = [book(t0 + 86400 + 1.0, 0.5, 0.51, (t0 + 86400 + 1) * 1000, wts=t0 + 86400)]
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): rows17, rec_name(day="20260918"): rows18,
                                                       rec_name(day="20260919"): rows19})
        run(arch2, pin2, self.root / "out2", ["--days", "20260917", "20260919"])
        rep19b = load_day(self.root / "out2", "20260919")
        chain = rep19b["1_integrity_coverage"]["session_file_chain"][0]
        self.assertEqual(chain["missing_day_files"], [])
        self.assertEqual(chain["dates_not_selected"], ["20260918"])
        self.assertEqual(rep19b["2_identity_accounting"]["reaps"]["not_comparable_by_reason"],
                         {"not_comparable_prior_file_unprocessed": 1})

    def test_days_without_matching_file_refused(self):
        """QMS #83 associated correction: a --days value with no matching v3
        recorder file is refused with a non-zero exit and a clear message."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        with self.assertRaises(qr.ArchiveRefused) as cm:
            qr.run_report(argv_for(arch, pin, self.out, ["--days", "20260918"]))
        self.assertIn("20260918", str(cm.exception))
        self.assertFalse(self.out.exists())
        self.assertEqual(qr.main(argv_for(arch, pin, self.out, ["--days", "20260917", "20260918"])), 2)
        self.assertEqual(qr.main(argv_for(arch, pin, self.out, ["--max-files", "0"])), 2)
        self.assertEqual(qr.main(argv_for(arch, pin, self.out, ["--days", "20260917"])), 0)

    # ---- cross-source --------------------------------------------------------
    def test_cross_source_shared_exclusive_and_startup_partial(self):
        t0 = WTS
        rec = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
               book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
               trade(t0 + 1.1, (t0 + 1.05) * 1000, px=0.50, sz=10.0, tx=tx_hash(1)),
               trade(t0 + 1.2, (t0 + 1.15) * 1000, px=0.50, sz=10.0, tx=tx_hash(2)),
               trade(t0 + 1.3, (t0 + 1.25) * 1000, px=0.50, sz=10.0, tx=tx_hash(3)),   # WS-only
               reap(t0 + 910, 3)]
        side = [sc_marker("window_start", t0 - 118, window_ts=float(t0), end_ts=float(t0 + 900)),
                sc_trade(tx_hash(1), t0 + 4.0, t0 + 300, price=0.50),                   # shared, agrees
                sc_trade(tx_hash(2), t0 + 4.0, t0 + 300, price=0.505),                  # shared, |dprice| > 0.001
                sc_trade(tx_hash(9), t0 - 400, t0 + 300),                               # sidecar-only, before WS coverage
                sc_trade(tx_hash(10), t0 + 5.0, t0 + 300),                              # sidecar-only, after WS coverage ends
                sc_marker("gap", t0 + 400, reason="page_full_possible_hole"),
                sc_marker("window_complete", t0 + 960, window_ts=float(t0)),
                sc_trade(tx_hash(11), t0 - 50, t0 + 300, market="0x" + "ef" * 32)]       # market never seen on WS
        arch, pin = build_archive(self.root, {rec_name(): rec, side_name(): side})
        rep = load_day(run(arch, pin, self.out))
        cs = rep["4_cross_source"]
        self.assertEqual(cs["status"], "sidecar present")
        tot = cs["totals"]
        self.assertEqual((tot["shared"], tot["ws_only"], tot["sc_only"]), (2, 1, 2))
        self.assertEqual(tot["sc_only_before_ws_coverage"], 1)
        self.assertEqual(tot["shared_price_abs_diff_gt_tol"], 1)
        self.assertEqual(tot["shared_size_agree"], 2)
        self.assertEqual(cs["startup_partial_windows"], [])
        self.assertEqual(cs["sidecar_markers_total"], {"gap": 1, "window_complete": 1, "window_start": 1})
        self.assertEqual(cs["sidecar_files"][0]["markets_without_ws_rows"], {"0x" + "ef" * 32: 1})
        w = cs["per_window"][0]
        self.assertAlmostEqual(w["sidecar_minus_ws_venue_s_dist"]["p50"], 2.9, places=3)
        # startup partial: every sidecar trade predates the recorder's first row
        rec2 = [session_start(t0 + 500), feed_start(t0 + 500), pm_subscribe(t0 + 500),
                book(t0 + 501, 0.5, 0.51, (t0 + 501) * 1000), reap(t0 + 910, 0)]
        side2 = [sc_trade(tx_hash(21), t0 + 10, t0 + 300), sc_trade(tx_hash(22), t0 + 20, t0 + 300)]
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): rec2, side_name(): side2})
        cs2 = load_day(run(arch2, pin2, self.root / "out2"))["4_cross_source"]
        self.assertEqual(cs2["startup_partial_windows"], [CID])
        self.assertEqual(cs2["totals"]["sc_only_before_ws_coverage"], 2)

    def test_late_sidecar_record_in_next_daily_file_is_matched(self):
        """QMS #83 item 6: the sidecar's live per-market writer keeps the dated
        file chosen at the market recorder's creation while marker/backfill
        writes pick their file from ts_recorded, so a window's records can sit in
        the NEXT daily file.  Reconciliation must run over the complete selected
        sidecar population, not per day with a fixed settle delay."""
        t0 = WTS + 86400 - 3600                    # 23:00 on the 17th
        w2 = t0 + 3600                             # 00:00 on the 18th
        rec17 = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                 book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                 trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(1)),
                 trade(t0 + 1.2, (t0 + 1.15) * 1000, tx=tx_hash(2)),
                 reap(t0 + 910.0, 2),
                 feed_start(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),      # 23:58: prefetch of the 00:00 window
                 pm_subscribe(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 book(w2 - 100.0, 0.5, 0.51, (w2 - 100) * 1000, cid=CID2, wts=w2)]
        rec18 = [book(w2 + 1.0, 0.5, 0.51, (w2 + 1) * 1000, cid=CID2, wts=w2),
                 trade(w2 + 1.1, (w2 + 1.05) * 1000, tx=tx_hash(3), cid=CID2, wts=w2, tok=TOK_UP2),
                 reap(w2 + 910.0, 1, cid=CID2, wts=w2)]
        side17 = [sc_marker("window_start", t0 - 118, window_ts=float(t0), end_ts=float(t0 + 900)),
                  sc_trade(tx_hash(1), t0 + 3.0, t0 + 300),
                  sc_marker("window_start", w2 - 118, market=CID2, window_ts=float(w2), end_ts=float(w2 + 900))]
        side18 = [sc_trade(tx_hash(2), t0 + 4.0, w2 + 5.0),                               # late backfill of the 23:00 window
                  sc_marker("window_complete", w2 + 60.0, window_ts=float(t0)),
                  sc_trade(tx_hash(3), w2 + 2.0, w2 + 300, market=CID2, asset_id=TOK_UP2)]
        arch, pin = build_archive(self.root, {rec_name(): rec17, rec_name(day="20260918"): rec18,
                                              side_name(): side17, side_name("20260918"): side18})
        run(arch, pin, self.out)
        rep17, rep18 = load_day(self.out), load_day(self.out, "20260918")
        tot17 = rep17["4_cross_source"]["totals"]
        self.assertEqual((tot17["shared"], tot17["ws_only"], tot17["sc_only"]), (3, 0, 0),
                         "both windows are attributed to the 17th (first seen there) and fully matched")
        per = {w["cid"]: w for w in rep17["4_cross_source"]["per_window"]}
        self.assertEqual(per[CID]["sc_markers"], {"window_complete": 1, "window_start": 1})
        self.assertEqual(per[CID2]["sc_markers"], {"window_start": 1})
        self.assertEqual(per[CID]["sidecar_files_with_rows"], [side_name(), side_name("20260918")])
        for rep in (rep17, rep18):
            for f in rep["4_cross_source"]["sidecar_files"]:
                self.assertEqual(f["markets_without_ws_rows"], {}, f["name"])
        self.assertIn("ts_recorded", rep17["4_cross_source"]["sidecar_file_placement_note"])
        self.assertIn("ts_recorded", qr.__doc__)
        self.assertNotIn("split by thread", qr.__doc__)
        self.assertNotIn("window_settle_margin_s", qr.CONFIG)

    def test_hash_group_multiplicity_is_ambiguous_not_collapsed(self):
        """QMS #83 item 7: WS rows are never collapsed into a first-row dict.
        Both sides are grouped by hash; a group with multiplicity > 1 on either
        side is ambiguous and excluded from field comparison."""
        t0 = WTS
        rec = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
               book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
               trade(t0 + 1.1, (t0 + 1.05) * 1000, px=0.50, tx=tx_hash(7)),
               trade(t0 + 1.2, (t0 + 1.05) * 1000, px=0.90, tx=tx_hash(7)),       # same hash, different price
               trade(t0 + 1.3, (t0 + 1.25) * 1000, px=0.50, tx=tx_hash(8)),
               trade(t0 + 1.4, (t0 + 1.35) * 1000, px=0.50, tx=tx_hash(9)),
               reap(t0 + 910, 4)]
        side = [sc_trade(tx_hash(7), t0 + 4.0, t0 + 300, price=0.50),
                sc_trade(tx_hash(8), t0 + 4.0, t0 + 300, price=0.50),
                sc_trade(tx_hash(8), t0 + 4.0, t0 + 301, price=0.50),             # sidecar duplicate id
                sc_trade(tx_hash(9), t0 + 4.0, t0 + 300, price=0.70)]             # clean 1:1, disagrees on price
        arch, pin = build_archive(self.root, {rec_name(): rec, side_name(): side})
        tot = load_day(run(arch, pin, self.out))["4_cross_source"]["totals"]
        self.assertEqual(tot["shared"], 3)
        self.assertEqual(tot["shared_1to1"], 1)
        self.assertEqual(tot["ambiguous_hash_groups"], 2)
        self.assertEqual(tot["ambiguous_ws_multiplicity_gt1"], 1)
        self.assertEqual(tot["ambiguous_sc_multiplicity_gt1"], 1)
        self.assertEqual(tot["shared_price_abs_diff_gt_tol"], 1, "only the 1:1 group is compared")
        self.assertEqual(tot["shared_tok_agree"], 1)
        self.assertEqual(tot["ws_rows"], 4)
        self.assertEqual(tot["ws_dup_rows"], 1)
        self.assertEqual(tot["sc_dup_rows"], 1)
        self.assertIn("grouped by hash", qr.__doc__)

    def test_coverage_categories_and_outage_qualification(self):
        """QMS #83 associated correction: sidecar-only hashes are categorised
        before / within / after / unknown-timestamp relative to the window's WS
        coverage span, and 'within' is qualified when an internal WS observation
        silence covers the record's time.  sc_only_in_ws_coverage is gone."""
        t0 = WTS
        rec = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        for s in range(0, 6):                                              # rows t0+0 .. t0+5
            rec.append(book(t0 + s, 0.5, 0.51, (t0 + s) * 1000))
        for s in range(200, 206):                                          # outage t0+5 .. t0+200 (195 s)
            rec.append(book(t0 + s, 0.5, 0.51, (t0 + s) * 1000))
        rec.append(reap(t0 + 910, 0))
        side = [sc_trade(tx_hash(1), t0 - 10.0, t0 + 300),                 # before coverage
                sc_trade(tx_hash(2), t0 + 100.0, t0 + 300),                # within, during the outage
                sc_trade(tx_hash(3), t0 + 203.0, t0 + 300),                # within, observed span
                sc_trade(tx_hash(4), t0 + 500.0, t0 + 600),                # after coverage
                sc_trade(tx_hash(5), None, t0 + 300)]                      # unknown timestamp
        arch, pin = build_archive(self.root, {rec_name(): rec, side_name(): side})
        cs = load_day(run(arch, pin, self.out))["4_cross_source"]
        tot = cs["totals"]
        self.assertNotIn("sc_only_in_ws_coverage", tot)
        self.assertEqual(tot["sc_only"], 5)
        self.assertEqual(tot["sc_only_before_ws_coverage"], 1)
        self.assertEqual(tot["sc_only_within_ws_coverage"], 2)
        # QMS #84 item 6b renamed the qualifier: it is a genuine-book silence (keepalives
        # excluded), a coverage statement rather than a WS-outage diagnosis
        self.assertEqual(tot["sc_only_within_ws_coverage_during_genuine_book_silence"], 1)
        self.assertEqual(tot["sc_only_after_ws_coverage"], 1)
        self.assertEqual(tot["sc_only_unknown_timestamp"], 1)
        w = cs["per_window"][0]
        self.assertEqual(w["genuine_book_silences_gt_threshold"], [[t0 + 5.0, t0 + 200.0]])

    def test_may_have_later_records_flag(self):
        """QMS #83 associated correction: closure is never inferred from a fixed
        delay; the run records whether later sidecar records may exist."""
        rows = standard_window(trades=1)
        side = [sc_trade(tx_hash(1), WTS + 3.0, WTS + 300)]
        arch, pin = build_archive(self.root, {rec_name(): rows, side_name(): side})
        late = load_day(run(arch, pin, self.out))["4_cross_source"]["late_records"]
        self.assertTrue(late["may_have_later_records"])
        self.assertEqual(late["later_sidecar_files_not_selected"], [])
        self.assertEqual(late["last_selected_sidecar_file"], side_name())
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): rows, side_name(): side, side_name("20260918"): []})
        late2 = load_day(run(arch2, pin2, self.root / "out2", ["--days", DAY]))["4_cross_source"]["late_records"]
        # QMS #84 item 6a: the unselected 18th file is read for the window's context (so no
        # unscanned context remains), but it is the archive's NEWEST sidecar file and lies inside
        # the window's context horizon, so records beyond the snapshot are possible: the OR flag
        # may_have_later_records must stay True -- neither flag supports closure
        self.assertTrue(late2["may_have_later_records"])
        self.assertFalse(late2["unscanned_archive_context"])
        self.assertTrue(late2["possible_records_beyond_snapshot"])
        self.assertEqual(late2["context_sidecar_files_read"], [side_name("20260918")])
        self.assertEqual(late2["later_sidecar_files_not_selected"], [side_name("20260918")])
        self.assertEqual(late2["archive_newest_sidecar_file"], side_name("20260918"))

    # ---- disclosure & wording -------------------------------------------------------
    def test_not_evaluated_entries_and_classification_wording(self):
        """QMS #83 associated correction: the four disclosed omissions are explicit
        not_evaluated entries; excluded files are marked hash_verified_not_scanned
        with their exclusion reason; the classification is called 'schema-based
        file classification', never 'admission'."""
        v2 = [session_start(WTS - 90000, sid="1789485325", schema=2), book(WTS - 89000, 0.5, 0.6, 1.0)]
        files = {"recorder_1789485325_20260916.jsonl.gz": v2, rec_name(): standard_window(),
                 rec_name(day="20260918"): [book(WTS + 86400, 0.5, 0.51, (WTS + 86400) * 1000, wts=WTS + 86400)]}
        arch, pin = build_archive(self.root, files)
        run(arch, pin, self.out, ["--days", DAY])
        rep = load_day(self.out)
        # QMS #84 phase 2: the four disclosed omissions are now FINISHED in section 7 and listed
        # under `evaluated`; `not_evaluated` stays an explicit list of what genuinely remains
        ne = rep["not_evaluated"]
        self.assertIsInstance(ne, list)
        self.assertTrue(all(e["status"] == "not_evaluated" for e in ne))
        ev = rep["evaluated"]
        self.assertEqual(len(ev), 5)
        topics = " ".join(e["topic"] for e in ev).lower()
        for phrase in ("reference-age", "contract eligibility", "comparison populations", "recording-lag"):
            self.assertIn(phrase, topics)
        man = load_manifest(self.out)
        self.assertEqual(man["file_classification"], "schema-based file classification")
        self.assertEqual(man["not_evaluated"], ne)
        self.assertEqual(len(man["evaluated"]), 5)
        by_name = {f["name"]: f for f in man["files"]}
        self.assertEqual(by_name["recorder_1789485325_20260916.jsonl.gz"]["scan_status"], "hash_verified_not_scanned")
        self.assertIn("schema_version", by_name["recorder_1789485325_20260916.jsonl.gz"]["not_scanned_reason"])
        self.assertEqual(by_name[rec_name(day="20260918")]["scan_status"], "hash_verified_not_scanned")
        self.assertIn("--days", by_name[rec_name(day="20260918")]["not_scanned_reason"])
        self.assertEqual(by_name[rec_name()]["scan_status"], "scanned")
        src = Path(qr.__file__).read_text(encoding="utf-8")
        # the word is reserved for the section-3.8 source-admission block that the manifest must
        # carry (coordinator addendum, QMS #84 round); the classification itself is never called
        # admission, so every line using the word must belong to that block
        for line in src.splitlines():
            if re.search(r"admi(ssion|t)", line, re.I):
                self.assertRegex(line, r"ADMISSION_NOT_GRANTED|section[ -]3\.8",
                                 f"the classification is never called admission: {line.strip()!r}")
        self.assertNotIn("admission", man["file_classification"].lower())
        self.assertNotIn("admission", man["file_classification_note"].lower())
        self.assertNotIn("admission", rep["file_classification"].lower())

    # ---- determinism -----------------------------------------------------------
    def test_outputs_are_byte_identical_across_runs(self):
        rows = standard_window(trades=7)
        rows += [trade(WTS + 50.0 + i * 0.37, (WTS + 49.9 + i * 0.37) * 1000, px=0.1 + 0.07 * i, sz=1.5 * i + 0.3,
                       tx=tx_hash(100 + i)) for i in range(9)]
        side = [sc_trade(tx_hash(i + 1), WTS + 3.0 + i, WTS + 300) for i in range(5)]
        arch, pin = build_archive(self.root, {rec_name(): rows, side_name(): side})
        out_a, out_b = self.root / "a", self.root / "b"
        run(arch, pin, out_a)
        run(arch, pin, out_b)
        names = sorted(p.relative_to(out_a) for p in out_a.rglob("*") if p.is_file())
        self.assertIn(Path("qa") / "qa_summary.csv", names)
        self.assertIn(Path("input_manifest.json"), names)
        for rel in names:
            if rel.name == "run_log.json":
                continue
            a, b = (out_a / rel).read_bytes(), (out_b / rel).read_bytes()
            self.assertEqual(a, b, f"{rel} differs between runs")
            self.assertNotIn(b"\r", a, f"{rel} must use LF line endings")
        summary = (out_a / "qa" / "qa_summary.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(summary[0].split(","), qr.SUMMARY_COLUMNS)
        self.assertEqual(len(summary), 3, "header + one day + ALL")
        self.assertTrue(summary[2].startswith("ALL,"))

    def test_quantiles_linear_interpolation_and_sig_digits(self):
        q = qr.quantiles([1.0, 2.0, 3.0, 4.0], [0.0, 0.5, 1.0])
        self.assertEqual((q["n"], q["p0"], q["p50"], q["p100"]), (4, 1.0, 2.5, 4.0))
        self.assertEqual(qr.quantiles([], [0.5]), {"n": 0, "p50": None})
        self.assertEqual(qr.sig(1234.56789), 1234.57)
        self.assertEqual(qr.fmt_cell(0.123456789), "0.123457")
        self.assertEqual(qr.fmt_cell(7), "7")
        self.assertEqual(qr.price_band_of(1.0), "[0.95,1]")
        self.assertEqual(qr.price_band_of(0.95), "[0.95,1]")
        self.assertEqual(qr.price_band_of(0.949), "[0.8,0.95)")
        self.assertEqual(qr.price_band_of(0.0), "[0,0.05)")

    # ======================================================================
    # QMS #84 (Astra, six reproduced failures).  Every fixture below fails on
    # the pre-repair script (sha256 30dceeb1...) and passes on the repaired one.
    # ======================================================================

    # ---- QMS #84 item 1: a fresh --out-dir, created exclusively ---------------------
    def test_qms84_item1_hard_link_in_preexisting_out_dir_refused(self):
        """QMS #84 item 1: a pre-existing out/input_manifest.json that is a HARD
        LINK to an archived input must not be truncated: resolved-path
        containment cannot see the alias, so the run must refuse a pre-existing
        --out-dir and the archived bytes must be byte-identical afterwards."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        target = arch / rec_name()
        before = hashlib.sha256(target.read_bytes()).hexdigest()
        self.out.mkdir()
        try:
            os.link(target, self.out / "input_manifest.json")
        except OSError as exc:                                     # pragma: no cover - filesystem dependent
            self.skipTest(f"cannot create a hard link here: {exc}")
        refused, message = False, ""
        try:
            qr.run_report(argv_for(arch, pin, self.out))
        except qr.ArchiveRefused as exc:
            refused, message = True, str(exc)
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), before,
                         "the archived bytes were modified through the hard link")
        self.assertTrue(refused, "a pre-existing --out-dir must be refused")
        self.assertIn("exists", message.lower())
        self.assertFalse((self.out / "qa").exists(), "nothing may be written below a refused out-dir")

    def test_qms84_item1_preexisting_out_dir_refused_and_out_dir_required(self):
        """QMS #84 item 1: even an EMPTY pre-existing --out-dir is refused (no
        stale daily output can survive a narrower rerun); --out-dir is required;
        a fresh path is created exclusively and every output is a regular file
        with a single link; a second run into the same path is refused."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        self.out.mkdir()
        with self.assertRaises(qr.ArchiveRefused) as cm:
            qr.run_report(argv_for(arch, pin, self.out))
        self.assertIn("exists", str(cm.exception).lower())
        self.assertEqual(list(self.out.iterdir()), [], "a refused pre-existing out-dir stays empty")
        with self.assertRaises(SystemExit):
            qr.parse_args(["--archive", str(arch), "--expected-sha256sums", pin, "--quiet"])
        fresh = self.root / "fresh"
        run(arch, pin, fresh)
        for p in fresh.rglob("*"):
            if p.is_file():
                self.assertEqual(os.stat(p).st_nlink, 1, f"{p} must be a freshly created regular file")
        with self.assertRaises(qr.ArchiveRefused):
            qr.run_report(argv_for(arch, pin, fresh))
        self.assertIn("O_EXCL", qr.__doc__)
        self.assertIn("must not exist", qr.__doc__)

    # ---- QMS #84 item 2: expected windows from session coverage, not from the rows ----
    def _coverage_archive(self, root, with_day18=True):
        """Session header on the 17th at 00:00Z, alive until the snapshot on the
        19th at 00:00Z.  The 17th has one discovered window; the 18th (when
        present) has the 48 windows of its second half only; the 19th holds a
        single stamped row.  Returns (archive, pin)."""
        d18 = WTS + 86400
        d19 = WTS + 2 * 86400
        rows17 = [session_start(WTS), feed_start(WTS, cid=CID, wts=WTS),
                  book(WTS + 1.0, 0.5, 0.51, (WTS + 1) * 1000, cid=CID, wts=WTS),
                  {"t": d18 - 0.1, "src": "BIN"}]
        rows18 = []
        for i in range(48, 96):                                    # 12:00 .. 23:45 on the 18th
            w = d18 + i * 900
            c = "0x" + f"{i:064x}"
            rows18.append(feed_start(w - 120, cid=c, wts=w))
            rows18.append(book(w + 1.0, 0.5, 0.51, (w + 1) * 1000, cid=c, wts=w))
        rows18.append({"t": d19 - 0.1, "src": "BIN"})
        rows19 = [{"t": d19, "src": "BIN"}]
        files = {rec_name(): rows17, rec_name(day="20260919"): rows19}
        if with_day18:
            files[rec_name(day="20260918")] = rows18
        return build_archive(root, files)

    def test_qms84_item2_half_missing_day_expected_from_session_coverage(self):
        """QMS #84 item 2: a middle day whose first twelve hours are absent must
        report expected 96 / observed 48 / missing 48 (reason missing_coverage):
        the expected slots come from the session's coverage interval, never from
        the surviving rows of that day."""
        arch, pin = self._coverage_archive(self.root)
        run(arch, pin, self.out)
        d18 = WTS + 86400
        w17 = load_day(self.out)["1_integrity_coverage"]["windows"]
        w18 = load_day(self.out, "20260918")["1_integrity_coverage"]["windows"]
        w19 = load_day(self.out, "20260919")["1_integrity_coverage"]["windows"]
        self.assertEqual(w18["expected"], 96, "expected slots must not be derived from the day's surviving rows")
        self.assertEqual((w18["expected"], w18["observed"], w18["missing"]), (96, 48, 48))
        self.assertEqual(w18["missing_by_reason"], {"missing_coverage": 48})
        self.assertEqual(w18["missing_window_ts"], [d18 + i * 900 for i in range(48)])
        self.assertEqual((w17["expected"], w17["observed"], w17["missing"]), (96, 1, 95))
        self.assertEqual(w17["missing_by_reason"], {"missing_coverage": 95})
        # the 19th: the open session's last stamped row is 00:00:00Z -> only the
        # 00:00 slot is inside its coverage; the other 95 slots are snapshot partials
        self.assertEqual(len(w19["snapshot_partial_window_ts"]), 95)
        self.assertEqual(w19["expected"], w19["observed"] + w19["missing"])
        self.assertEqual(set(w19["missing_by_reason"]) - {"missing_coverage"}, set())
        self.assertIn("coverage", w19["basis"])
        header, rows = read_csv(self.out / "qa" / "qa_summary.csv")
        for col in ("missing_windows_coverage", "missing_windows_unselected", "missing_windows_rotation",
                    "snapshot_partial_windows"):
            self.assertIn(col, header)
        self.assertEqual(rows[1]["missing_windows_coverage"], "48")

    def test_qms84_item2_wholly_missing_day_reported_not_refused(self):
        """QMS #84 item 2: a day WITHOUT a recorder file that lies inside a
        session's archive date range is reported (expected 96, observed 0,
        missing 96 missing_coverage, missing_day_files set), not refused; a
        requested day outside every v3 session's range is still refused."""
        arch, pin = self._coverage_archive(self.root, with_day18=False)
        run(arch, pin, self.out, ["--days", "20260917", "20260918", "20260919"])
        rep = load_day(self.out, "20260918")
        w = rep["1_integrity_coverage"]["windows"]
        self.assertEqual((w["expected"], w["observed"], w["missing"]), (96, 0, 96))
        self.assertEqual(w["missing_by_reason"], {"missing_coverage": 96})
        self.assertEqual(rep["1_integrity_coverage"]["missing_day_files"], ["20260918"])
        self.assertEqual(rep["files"], [])
        self.assertEqual(rep["1_integrity_coverage"]["sessions_covering_day"], [SID])
        header, rows = read_csv(self.out / "qa" / "qa_summary.csv")
        self.assertEqual([r["day"] for r in rows], ["20260917", "20260918", "20260919", "ALL"])
        self.assertEqual(rows[1]["missing_windows"], "96")
        with self.assertRaises(qr.ArchiveRefused):
            qr.run_report(argv_for(arch, pin, self.root / "out2", ["--days", "20260920"]))
        self.assertFalse((self.root / "out2").exists())

    # ---- QMS #84 item 3: silence on clock-ordered stamps -------------------------
    def test_qms84_item3_silence_uses_clock_order_not_file_order(self):
        """QMS #84 item 3: genuine receipt stamps in FILE order 0, 59, 1, 62, ...
        must not manufacture a 61 s gap; on the clock-ordered stamps the longest
        gap is 59 s and nothing breaches.  The file-order backstep stays a
        separate diagnostic."""
        t0 = WTS
        offsets = [0, 59, 1, 62] + list(range(121, 900, 59))      # sorted gaps: 1, 58, 3, 59, 59, ...; trailing 12
        rows = [session_start(t0), feed_start(t0), pm_subscribe(t0)]
        for leg, (bid, ask) in (("UP", (0.4, 0.6)), ("DN", (0.4, 0.6))):
            for s in offsets:
                rows.append(book(t0 + s, bid, ask, (t0 + s) * 1000, leg=leg))
        rows.append(reap(t0 + 912.0, 0))
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        header, table = read_csv(self.out / "qa" / "silence_windows.csv")
        by_leg = {r["leg"]: r for r in table}
        self.assertEqual(by_leg["UP"]["longest_gap_s"], "59")
        self.assertEqual(by_leg["DN"]["longest_gap_s"], "59")
        self.assertEqual((by_leg["UP"]["breaches_threshold"], by_leg["DN"]["breaches_threshold"]), ("0", "0"))
        self.assertEqual((by_leg["UP"]["first_gap_s"], by_leg["UP"]["trailing_gap_s"]), ("0", "12"))
        self.assertEqual(rep["1_integrity_coverage"]["silence"]["breaching_window_legs"], 0)
        self.assertEqual(by_leg["UP"]["file_order_backsteps"], "1", "59 -> 1 is one backstep inside the window")
        self.assertGreaterEqual(rep["3_timing_eligibility"]["t_backsteps_by_file"][0]["count"], 2,
                                "the file-level backstep diagnostic is kept separately")

    # ---- QMS #84 item 4: reap identity, counter types, emission deadline ----------
    def test_qms84_item4_reap_requires_established_identity_and_valid_counters(self):
        """QMS #84 item 4: a zero-count reap for a cid that no feed_start of the
        session discovered and that carries no PM rows is unknown_identity, never
        a match, and does not add an expected window; counters that are not
        non-negative ints (bool, str, negative) are invalid_counter."""
        t0 = WTS
        rows = standard_window(trades=0, with_reap=True) + [reap(t0 + 920.0, 0, cid=CID2)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        reaps = load_day(run(arch, pin, self.out))["2_identity_accounting"]["reaps"]
        self.assertEqual(reaps["match"], 1, "the undiscovered cid's reap must not count as a match")
        self.assertEqual(reaps["unknown_identity"], 1)
        self.assertEqual((reaps["records"], reaps["mismatch"], reaps["expected_from_discovery"]), (2, 0, 1))
        self.assertEqual(reaps["unknown_identity_records"][0]["cid"], CID2)
        # invalid counter types on KNOWN zero-trade windows
        w2, w3 = t0 + 900, t0 + 1800
        rows2 = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                 book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                 feed_start(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 book(w2 + 1.0, 0.5, 0.51, (w2 + 1) * 1000, cid=CID2, wts=w2),
                 feed_start(w3 - 120, cid=CID3, wts=w3, tokens=(TOK_UP2, TOK_DN2)),
                 book(w3 + 1.0, 0.5, 0.51, (w3 + 1) * 1000, cid=CID3, wts=w3),
                 reap(t0 + 910.0, False),                                          # bool
                 reap(w2 + 910.0, "0", cid=CID2, wts=w2),                          # str
                 reap(w3 + 910.0, 0, cid=CID3, wts=w3, rej_token=-1)]              # negative
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): rows2})
        reaps2 = load_day(run(arch2, pin2, self.root / "out2"))["2_identity_accounting"]["reaps"]
        self.assertEqual((reaps2["match"], reaps2["invalid_counter"], reaps2["mismatch"]), (0, 3, 0))
        invalid = {r["cid"]: r["invalid_fields"] for r in reaps2["invalid_counter_records"]}
        self.assertEqual(invalid, {CID: ["logged"], CID2: ["logged"], CID3: ["rej_token"]})
        self.assertEqual(reaps2["expected_from_discovery"], 3)

    def test_qms84_item4_reap_overdue_uses_discovery_poll_from_header(self):
        """QMS #84 item 4: the recorder emits window_reap on the first discovery
        tick after end_ts + linger_s, and ticks are discovery_poll_s apart in a
        0.25 s loop, so the guaranteed emission deadline is
        end_ts + linger_s + discovery_poll_s + 0.25 (both values from the session
        header).  A reap at end_ts + linger_s + (poll - 0.1) is not overdue; one
        past the deadline is; a session that stops before the deadline explains a
        missing reap as session_stopped, not unexplained."""
        t0 = WTS
        w2 = t0 + 900
        rows = [session_start(t0 - 300, args={"discovery_poll_s": 8.0, "linger_s": 10.0}),
                feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                feed_start(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                book(w2 + 1.0, 0.5, 0.51, (w2 + 1) * 1000, cid=CID2, wts=w2),
                reap(t0 + 900 + 10.0 + 7.9, 0),                                   # inside the poll interval
                reap(w2 + 900 + 10.0 + 8.0 + 0.25 + 0.5, 0, cid=CID2, wts=w2)]     # 0.5 s past the deadline
        arch, pin = build_archive(self.root, {rec_name(): rows})
        reaps = load_day(run(arch, pin, self.out))["2_identity_accounting"]["reaps"]
        self.assertEqual((reaps["match"], reaps["overdue"]), (2, 1))
        rec = reaps["overdue_records"][0]
        self.assertEqual(rec["cid"], CID2)
        self.assertAlmostEqual(rec["emission_deadline_t"], w2 + 900 + 18.25, places=6)
        self.assertIn("discovery_poll_s", reaps["emission_deadline_rule"])
        # header with a 20 s poll: a reap 19 s after end_ts + linger_s is NOT overdue, and a
        # stop 15 s after end_ts + linger_s (before the deadline) explains the missing reap
        rows2 = [session_start(t0 - 300, args={"discovery_poll_s": 20.0, "linger_s": 10.0}),
                 feed_start(t0 - 120), pm_subscribe(t0 - 120),
                 book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                 feed_start(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 book(w2 + 1.0, 0.5, 0.51, (w2 + 1) * 1000, cid=CID2, wts=w2),
                 reap(t0 + 900 + 10.0 + 19.0, 0),
                 session_stop(w2 + 900 + 10.0 + 15.0)]
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", {rec_name(): rows2})
        reaps2 = load_day(run(arch2, pin2, self.root / "out2"))["2_identity_accounting"]["reaps"]
        self.assertEqual((reaps2["match"], reaps2["overdue"], reaps2["missing"]), (1, 0, 1))
        self.assertEqual(reaps2["missing_by_reason"], {"reap_missing_session_stopped": 1})
        self.assertAlmostEqual(reaps2["missing_records"][0]["reap_deadline_t"], w2 + 900 + 30.25, places=6)

    # ---- QMS #84 item 5: strict numeric validation of normalised secondary fields ----
    def test_qms84_item5_bool_secondary_fields_are_normalisation_failures(self):
        """QMS #84 item 5: fee_bps: false with raw "0" (False == 0.0) and exch:
        true with raw "1" (True == 1.0) are NOT correct normalisation: a
        normalised secondary field must be a finite non-bool number in its
        domain (or the correctly justified null)."""
        t0 = WTS
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(1), fee_bps=False),
                trade(t0 + 1.2, (t0 + 1.15) * 1000, tx=tx_hash(2), raw_overrides={"timestamp": "1"},
                      row_overrides={"exch": True}),
                reap(t0 + 910, 2)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        norm = load_day(run(arch, pin, self.out))["2_identity_accounting"]["trade_normalisation"]
        self.assertEqual(norm["rows_failing"], 2, norm["failures_by_field"])
        self.assertEqual(norm["failures_by_field"], {"exch": 1, "fee_bps": 1})

    # ---- QMS #84 item 6: cross-source coverage labels ------------------------------
    def test_qms84_item6a_unselected_next_day_sidecar_context_is_read_and_flagged(self):
        """QMS #84 item 6a: the 23:45 window of the 17th has its sidecar record in
        the UNSELECTED 18th file.  The pinned file is read for that window's
        context (manifest: context_only), so the record is shared, not WS-only;
        the unselected 18th recorder file (which may hold the window's linger
        rows and reap) is named as unscanned archive context; possible records
        beyond the snapshot is a separate flag; may_have_later_records is the OR."""
        t0 = WTS + 86400 - 900                                      # 23:45 on the 17th
        d18 = WTS + 86400
        rec17 = [session_start(t0 - 300), feed_start(t0 - 120, wts=t0), pm_subscribe(t0 - 120, wts=t0),
                 book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000, wts=t0),
                 trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(1), wts=t0),
                 book(t0 + 899.0, 0.5, 0.51, (t0 + 899) * 1000, wts=t0)]
        rec18 = [reap(t0 + 910.0, 1, wts=t0), {"t": d18 + 5.0, "src": "BIN"}]   # the window's reap: next day's file
        side18 = [sc_trade(tx_hash(1), t0 + 1.0, d18 + 2.0)]
        files = {rec_name(): rec17, rec_name(day="20260918"): rec18, side_name(): [],
                 side_name("20260918"): side18, side_name("20260919"): []}
        arch, pin = build_archive(self.root, files)
        cs = load_day(run(arch, pin, self.out, ["--days", DAY]))["4_cross_source"]
        tot = cs["totals"]
        self.assertEqual((tot["shared"], tot["ws_only"], tot["sc_only"]), (1, 0, 0),
                         "the record in the unselected next-day file must be reconciled, not left WS-only")
        w = cs["per_window"][0]
        self.assertEqual(w["sidecar_files_with_rows"], [side_name("20260918")])
        self.assertTrue(w["unscanned_archive_context"])
        self.assertEqual(w["unscanned_archive_context_files"], [rec_name(day="20260918")])
        self.assertTrue(w["possible_records_beyond_snapshot"], "a newer sidecar file does not establish maturation")
        self.assertTrue(w["may_have_later_records"])
        late = cs["late_records"]
        self.assertTrue(late["unscanned_archive_context"])
        self.assertTrue(late["possible_records_beyond_snapshot"])
        self.assertTrue(late["may_have_later_records"])
        self.assertEqual(late["context_sidecar_files_read"], [side_name("20260918"), side_name("20260919")])
        self.assertEqual(late["later_sidecar_files_not_selected"], [side_name("20260918"), side_name("20260919")])
        man = load_manifest(self.out)
        by_name = {f["name"]: f for f in man["files"]}
        self.assertEqual(by_name[side_name("20260918")]["scan_status"], "context_only")
        self.assertEqual(by_name[side_name("20260919")]["scan_status"], "context_only")
        self.assertEqual(by_name[rec_name(day="20260918")]["scan_status"], "hash_verified_not_scanned")
        # without the 19th file the 18th is the archive's newest sidecar file: records
        # beyond the snapshot are possible for this window
        del files[side_name("20260919")]
        (self.root / "b").mkdir()
        arch2, pin2 = build_archive(self.root / "b", files)
        cs2 = load_day(run(arch2, pin2, self.root / "out2", ["--days", DAY]))["4_cross_source"]
        self.assertTrue(cs2["per_window"][0]["possible_records_beyond_snapshot"])
        self.assertTrue(cs2["late_records"]["possible_records_beyond_snapshot"])
        self.assertEqual(cs2["totals"]["shared"], 1)

    def test_qms84_item6b_keepalives_do_not_mask_genuine_book_silence(self):
        """QMS #84 item 6b: a 120 s genuine-book silence bridged by one keepalive
        per second must still qualify a sidecar-only record inside it; the
        qualifier is a coverage statement about genuine observations, never a
        disconnection diagnosis."""
        t0 = WTS
        rows = [session_start(t0), feed_start(t0), pm_subscribe(t0),
                book(t0, 0.4, 0.6, t0 * 1000)]
        rows += [book(t0 + s, 0.4, 0.6, t0 * 1000, k=1) for s in range(1, 120)]
        rows.append(book(t0 + 120.0, 0.4, 0.6, (t0 + 120) * 1000))
        rows += [book(t0 + s, 0.4, 0.6, (t0 + s) * 1000) for s in range(170, 900, 50)]
        rows.append(reap(t0 + 912.0, 0))
        side = [sc_trade(tx_hash(999), t0 + 60.0, t0 + 130.0)]
        arch, pin = build_archive(self.root, {rec_name(): rows, side_name(): side})
        cs = load_day(run(arch, pin, self.out))["4_cross_source"]
        tot = cs["totals"]
        self.assertIn("sc_only_within_ws_coverage_during_genuine_book_silence", tot)
        self.assertEqual(tot["sc_only_within_ws_coverage_during_genuine_book_silence"], 1)
        self.assertEqual(tot["sc_only_within_ws_coverage"], 1)
        self.assertNotIn("sc_only_within_ws_coverage_during_ws_outage", tot)
        w = cs["per_window"][0]
        self.assertEqual(w["genuine_book_silences_gt_threshold"], [[t0, t0 + 120.0]])
        self.assertIn("not a disconnection diagnosis", cs["coverage_categories_note"])

    def test_qms84_item6c_selection_truncation_and_aggregation_basis(self):
        """QMS #84 item 6c: windows whose context lies in files outside --days are
        qualified explicitly, per day and per window (preceding context: the
        17th's 00:00 window prefetched in the 16th's recorder file; following
        context: the 18th's 00:00 window whose rows are in the 18th's recorder
        file), 'after coverage' records of a truncated window carry a sub-count,
        and the aggregation basis is stated in 4_cross_source and on the console."""
        import contextlib
        import io
        t0 = WTS
        w2 = t0 + 86400                                              # 00:00 on the 18th
        rec16 = [session_start(t0 - 600), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                 book(t0 - 100.0, 0.5, 0.51, (t0 - 100) * 1000)]
        rec17 = [book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000),
                 trade(t0 + 1.1, (t0 + 1.05) * 1000, tx=tx_hash(1)),
                 reap(t0 + 910.0, 1),
                 feed_start(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 pm_subscribe(w2 - 120, cid=CID2, wts=w2, tokens=(TOK_UP2, TOK_DN2)),
                 book(w2 - 100.0, 0.5, 0.51, (w2 - 100) * 1000, cid=CID2, wts=w2)]
        rec18 = [book(w2 + 1.0, 0.5, 0.51, (w2 + 1) * 1000, cid=CID2, wts=w2),
                 trade(w2 + 1.1, (w2 + 1.05) * 1000, tx=tx_hash(3), cid=CID2, wts=w2, tok=TOK_UP2),
                 reap(w2 + 910.0, 1, cid=CID2, wts=w2)]
        side17 = [sc_trade(tx_hash(1), t0 + 1.05, t0 + 300),
                  sc_trade(tx_hash(3), w2 + 1.05, w2 + 5.0, market=CID2, asset_id=TOK_UP2)]   # creation-day file
        side18 = [sc_marker("window_complete", w2 + 960.0, market=CID2, window_ts=float(w2))]
        arch, pin = build_archive(self.root, {rec_name(day="20260916"): rec16, rec_name(): rec17,
                                              rec_name(day="20260918"): rec18, side_name(): side17,
                                              side_name("20260918"): side18})
        out_s, err_s = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_s), contextlib.redirect_stderr(err_s):
            code = qr.run_report(["--archive", str(arch), "--expected-sha256sums", pin, "--out-dir", str(self.out),
                                  "--days", DAY])
        self.assertEqual(code, 0)
        cs = load_day(self.out)["4_cross_source"]
        self.assertIn("selection_truncation", cs)
        trunc = cs["selection_truncation"]
        preceding = {w["cid"]: w["files"] for w in trunc["windows_missing_preceding_context"]}
        following = {w["cid"]: w["files"] for w in trunc["windows_missing_following_context"]}
        self.assertEqual(preceding, {c: [rec_name(day="20260916")] for c in (CID, CID2)})
        self.assertEqual(following, {c: [rec_name(day="20260918")] for c in (CID, CID2)})
        per = {w["cid"]: w for w in cs["per_window"]}
        self.assertEqual(per[CID2]["sc_only_after_ws_coverage"], 1)
        self.assertEqual(per[CID2]["sc_only_after_ws_coverage_context_truncated"], 1)
        self.assertEqual(per[CID2]["context_truncated_by_selection"],
                         {"preceding": [rec_name(day="20260916")], "following": [rec_name(day="20260918")]})
        self.assertEqual(per[CID]["context_truncated_by_selection"],
                         {"preceding": [rec_name(day="20260916")], "following": [rec_name(day="20260918")]})
        self.assertEqual(per[CID]["shared"], 1)
        self.assertEqual(per[CID2]["sc_markers"], {"window_complete": 1}, "the 18th sidecar file was read as context")
        self.assertEqual(cs["totals"]["sc_only_after_ws_coverage_context_truncated"], 1)
        self.assertIn("window-attributed population", cs["aggregation_basis"])
        self.assertIn("window-attributed population", out_s.getvalue())
        self.assertIn("aggregation basis", out_s.getvalue())
        windows = {w["cid"]: w for w in load_day(self.out)["windows"]}
        self.assertEqual(windows[CID2]["recon"]["context_truncated_by_selection"]["following"],
                         [rec_name(day="20260918")])

    # ---- QMS #84 wording and disclosure -------------------------------------------
    def test_qms84_wording_v3_population_and_not_evaluated(self):
        """QMS #84 wording: the v3 population is stated as files spanning UTC
        dates (never 'days'), computed from the archive; every not_evaluated
        entry stays explicit."""
        arch, pin = self._coverage_archive(self.root)
        run(arch, pin, self.out, ["--days", DAY])
        man = load_manifest(self.out)
        pop = man["v3_population"]
        self.assertEqual((pop["v3_files"], pop["utc_dates"]), (3, 3))
        self.assertEqual(pop["statement"], "3 v3 files spanning 3 UTC dates (20260917 to 20260919), with boundary partials")
        self.assertNotIn("22 days", qr.__doc__)
        self.assertIsNone(re.search(r"\d+ days\b", pop["statement"]))
        # QMS #84 phase 2: the four omissions are evaluated now; whatever remains is explicit
        self.assertEqual(len(man["evaluated"]), 5)
        self.assertTrue(all(e["status"] == "not_evaluated" for e in man["not_evaluated"]))
        self.assertEqual(load_day(self.out)["not_evaluated"], man["not_evaluated"])
        self.assertEqual(len(load_day(self.out)["evaluated"]), 5)

    def test_qms84_addendum_manifest_admission_block_not_granted(self):
        """Coordinator addendum (QMS #84 round): input_manifest.json always carries
        the section-3.8 block with status not_granted and null qms /
        operator_directive_date / report_sha256; no code path can grant it."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        man = load_manifest(run(arch, pin, self.out))
        block = man["admission"]
        self.assertEqual(set(block), {"status", "qms", "operator_directive_date", "data_map_sha256", "report_sha256", "note"})
        self.assertEqual(block["status"], "not_granted")
        for k in ("qms", "operator_directive_date", "data_map_sha256", "report_sha256"):
            self.assertIsNone(block[k], k)
        self.assertIsInstance(block["note"], str)
        self.assertIn("has not been granted", block["note"])
        self.assertIn("no code path in this script can set status to granted", block["note"])
        src = Path(qr.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\"status\":\s*\"granted\"", src))
        self.assertIn("not_granted", qr.__doc__)

    # ---- QMS #84 phase 2 (a): coverage reasons not exercised in phase 1 -----------------
    def test_qms84_coverage_unselected_context_via_max_files(self):
        """QMS #84 phase 2 (a): two sessions on one date; --max-files 1 processes
        only the first.  Its slots without rows are missing_coverage; the slots
        covered only by the second session, whose file for the date exists but
        was not selected, are unselected_context (named in the detail)."""
        t0 = WTS
        sid_b = "1789646410"                                         # header at 12:00:10Z
        rows_a = [session_start(t0), feed_start(t0, wts=t0), pm_subscribe(t0),
                  book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000), session_stop(t0 + 43190.0)]   # stop 11:59:50Z
        rows_b = [session_start(t0 + 43210.0, sid=sid_b),
                  feed_start(t0 + 43210.0, cid=CID2, wts=t0 + 43200, tokens=(TOK_UP2, TOK_DN2)),
                  {"t": t0 + 86000.0, "src": "BIN"}]
        arch, pin = build_archive(self.root, {rec_name(): rows_a, rec_name(sid=sid_b): rows_b})
        run(arch, pin, self.out, ["--max-files", "1"])
        w = load_day(self.out)["1_integrity_coverage"]["windows"]
        self.assertEqual((w["expected"], w["observed"], w["missing"]), (96, 1, 95))
        self.assertEqual(w["missing_by_reason"], {"missing_coverage": 47, "unselected_context": 48})
        unsel = [m for m in w["missing_windows"] if m["reason"] == "unselected_context"]
        self.assertEqual(unsel[0]["window_ts"], t0 + 43200)
        self.assertIn(rec_name(sid=sid_b), unsel[0]["detail"])
        self.assertEqual(w["snapshot_partial_window_ts"], [])

    def test_qms84_coverage_session_rotation_partial(self):
        """QMS #84 phase 2 (a): session A stops at 06:00:05Z and session B starts
        at 07:00:00Z; the three slots 06:15, 06:30, 06:45 lie in the rotation gap
        and are session_rotation_partial; slot 06:00 is still A's."""
        t0 = WTS
        sid_b = "1789628400"
        rows_a = [session_start(t0), feed_start(t0, wts=t0), pm_subscribe(t0),
                  book(t0 + 1.0, 0.5, 0.51, (t0 + 1) * 1000), session_stop(t0 + 21605.0)]
        rows_b = [session_start(t0 + 25200.0, sid=sid_b),
                  feed_start(t0 + 25200.0, cid=CID2, wts=t0 + 25200, tokens=(TOK_UP2, TOK_DN2)),
                  book(t0 + 25201.0, 0.5, 0.51, (t0 + 25201) * 1000, cid=CID2, wts=t0 + 25200),
                  {"t": t0 + 86399.0, "src": "BIN"}]
        arch, pin = build_archive(self.root, {rec_name(): rows_a, rec_name(sid=sid_b): rows_b})
        run(arch, pin, self.out)
        w = load_day(self.out)["1_integrity_coverage"]["windows"]
        self.assertEqual((w["expected"], w["observed"], w["missing"]), (96, 2, 94))
        self.assertEqual(w["missing_by_reason"], {"missing_coverage": 91, "session_rotation_partial": 3})
        rot = [m["window_ts"] for m in w["missing_windows"] if m["reason"] == "session_rotation_partial"]
        self.assertEqual(rot, [t0 + 22500, t0 + 23400, t0 + 24300])

    # ---- QMS #84 phase 2: the four not_evaluated omissions, finished with the E1 selectors ----
    def test_qms84_omission1_reference_ages_v_and_r_retrospective_and_missing(self):
        """QMS #84 omission 1: V-clock (and R-clock) contract baselines via
        gm.select_baseline over every notification: ts_missing, defined,
        undefined by reason, ages over defined baselines, retrospective and
        pre_window_reference counts; the legacy file-order receipt reference of
        item 3 is compared with the clock-ordered contract R baseline."""
        t0 = WTS

        def b(s, x=None, bid=0.50, ask=0.51):
            return book(t0 + s, bid, ask, (t0 + (s if x is None else x)) * 1000)

        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                b(-1.0),                                                        # B0 (pre-window)
                trade(t0 + 0.5, (t0 + 0.4) * 1000, tx=tx_hash(1)),              # T0
                b(10.0),                                                        # B1
                b(20.5, x=19.0),                                                # B2: received +20.5, venue +19.0
                trade(t0 + 20.0, (t0 + 19.5) * 1000, tx=tx_hash(2)),            # T1 (V reference B2 is retrospective)
                trade(t0 + 21.0, (t0 + 20.9) * 1000, tx=tx_hash(3)),            # T2
                trade(t0 + 22.0, (t0 + 21.9) * 1000, tx=tx_hash(4), inv=["exch"],
                      raw_overrides={"timestamp": "x"}, row_overrides={"exch": None}),   # T3: no venue stamp
                b(30.0, bid=0.52, ask=0.51),                                    # B3 crossed
                trade(t0 + 30.5, (t0 + 30.4) * 1000, tx=tx_hash(5)),            # T5
                b(40.0),                                                        # B4
                trade(t0 + 40.2, (t0 + 40.0) * 1000, tx=tx_hash(6)),            # T6: venue tie with B4
                b(49.0),                                                        # B6
                b(50.0),                                                        # B5 (file order after B6)
                trade(t0 + 49.5, (t0 + 49.5) * 1000, tx=tx_hash(7)),            # T7: file-order ref B5, contract B6
                trade(t0 + 60.0, (t0 + 60.0) * 1000, tx=tx_hash(8), leg="DN", tok=TOK_DN),   # T4: no DN book
                reap(t0 + 912.0, 8, inv_field=1)]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        rep = load_day(run(arch, pin, self.out))
        c7 = rep["7_contract_eligibility_diagnostics"]
        self.assertEqual((c7["population"]["pm_trade_notifications"], c7["population"]["measured"]), (8, 8))
        v, r = c7["1_reference_ages"]["V"], c7["1_reference_ages"]["R"]
        self.assertEqual((v["notifications"], v["ts_missing"], v["baseline_defined"]), (8, 1, 4))
        self.assertEqual(v["baseline_undefined_by_reason"],
                         {"freshness": 0, "ineligible_book": 2, "no_row": 1})
        self.assertEqual((v["age_ms"]["n"], v["age_ms"]["p0"], v["age_ms"]["p50"], v["age_ms"]["p100"]),
                         (4, 500.0, 950.0, 1900.0))
        self.assertEqual((v["retrospective_true"], v["retrospective_false"], v["retrospective_undetermined"]),
                         (1, 3, 0))
        self.assertEqual(v["pre_window_reference"], {"num": 1, "den": 4, "share": 0.25})
        self.assertEqual((r["ts_missing"], r["baseline_defined"]), (0, 5))
        self.assertEqual(r["baseline_undefined_by_reason"],
                         {"freshness": 1, "ineligible_book": 1, "no_row": 1})
        self.assertEqual((r["age_ms"]["n"], r["age_ms"]["p0"], r["age_ms"]["p50"], r["age_ms"]["p100"]),
                         (5, 200.0, 500.0, 1500.0))
        self.assertEqual(r["pre_window_reference"]["num"], 1)
        self.assertNotIn("retrospective_true", r, "retrospective is a V-rule flag")
        cmp_ = c7["1_reference_ages"]["legacy_receipt_reference_vs_contract_R"]
        self.assertEqual((cmp_["same_row"], cmp_["different_row"], cmp_["legacy_reference_contract_baseline_undefined"],
                          cmp_["contract_baseline_defined_no_legacy_reference"], cmp_["neither"],
                          cmp_["receipt_origin_unorderable"]), (4, 1, 2, 0, 1, 0))
        rb = rep["3_timing_eligibility"]["reference_book"]
        self.assertEqual(rb["contract_R_selection_differs"], 1)
        self.assertIn("NOT the contract's R baseline", rb["contract_R_note"])
        # the legacy definition itself is unchanged: T1 (file-order reference B2, received +20.5) and
        # T7 (file-order reference B5, received +50.0) both have a reference received after them
        self.assertEqual(rb["negative_age"], 2)
        header, srows = read_csv(self.out / "qa" / "qa_summary.csv")
        self.assertEqual((srows[0]["c7_V_ts_missing"], srows[0]["c7_V_base_defined"], srows[0]["c7_V_retrospective"]),
                         ("1", "4", "1"))

    def _omission2_rows(self):
        """Books every second on UP (exch = t), none in 501..509, a crossed book at
        +150; six trades: TH +50.5 (no venue stamp), TA +100.5, TE +149.5,
        TD +499.5, TB +700.5, TC +895.5."""
        t0 = WTS
        trades = {50: (50.5, 6, False), 100: (100.5, 1, True), 149: (149.5, 5, True), 499: (499.5, 4, True),
                  700: (700.5, 2, True), 895: (895.5, 3, True)}
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        for s in range(0, 900):
            if 501 <= s <= 509:
                continue
            bid, ask = (0.52, 0.51) if s == 150 else (0.50, 0.51)
            rows.append(book(t0 + s, bid, ask, (t0 + s) * 1000))
            if s in trades:
                off, n, with_exch = trades[s]
                if with_exch:
                    rows.append(trade(t0 + off, (t0 + off) * 1000, tx=tx_hash(n)))
                else:
                    rows.append(trade(t0 + off, (t0 + off) * 1000, tx=tx_hash(n), inv=["exch"],
                                      raw_overrides={"timestamp": "x"}, row_overrides={"exch": None}))
        rows.append(reap(t0 + 912.0, 6, inv_field=1))
        return rows

    def test_qms84_omission2_horizon_eligibility_and_rejection_counts(self):
        """QMS #84 omission 2: actual contract eligibility per rule and horizon
        (clock 1/10/60/300 s, event 1/5/20) over notifications with a defined
        baseline inside the nominal interval, with every rejection reason:
        beyond_window (TB at h=300, TC), freshness (TD at h=10), path_gap (TD,
        gap 500->510), ineligible_book (TE's first endpoint is the crossed row),
        no_row (TC has only four rows after it)."""
        arch, pin = build_archive(self.root, {rec_name(): self._omission2_rows()})
        c7 = load_day(run(arch, pin, self.out))["7_contract_eligibility_diagnostics"]
        # QMS 86: this deliberately sparse fixture is excluded at WINDOW level.
        # Its old pre-exclusion endpoint counts are not the admitted population.
        pop=c7['population_counts']
        self.assertGreater(pop['windows']['excluded_union'],0)
        for r in ('R','V'):
            self.assertEqual(pop['rules'][r]['eligible'],0)
            self.assertTrue(all(h['own']==0 and h['rule_common']==0 and h['horizon_common']==0
                                for h in pop['rules'][r]['horizons'].values()))

    def test_qms84_omission2_session_boundary_breaks_path(self):
        """QMS #84 omission 2, session boundaries: session A stops at +100 (its
        last venue stamp is +99); session B continues the same window from +101.
        A trade at +95.5 keeps clock_1 / event_1 but every horizon whose path
        crosses A's end is path_gap on both clocks (the rows alone would not
        break the path: the largest row gap is 2.0 s)."""
        t0 = WTS
        sid_b = "1789603300"
        rows_a = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        for s in range(0, 100):
            rows_a.append(book(t0 + s, 0.50, 0.51, (t0 + s) * 1000))
            if s == 95:
                rows_a.append(trade(t0 + 95.5, (t0 + 95.5) * 1000, tx=tx_hash(1)))
        rows_a.append(session_stop(t0 + 100.0))
        rows_b = [session_start(t0 + 100.2, sid=sid_b), feed_start(t0 + 100.3), pm_subscribe(t0 + 100.3)]
        rows_b += [book(t0 + s, 0.50, 0.51, (t0 + s) * 1000) for s in range(101, 900)]
        rows_b.append(reap(t0 + 912.0, 0))
        arch, pin = build_archive(self.root, {rec_name(): rows_a, rec_name(sid=sid_b): rows_b})
        c7 = load_day(run(arch, pin, self.out))["7_contract_eligibility_diagnostics"]
        # A split-session window is excluded before horizon populations.
        pop=c7['population_counts']
        self.assertGreater(pop['windows']['excluded_union'],0)
        for r in ('R','V'):
            self.assertEqual(pop['rules'][r]['eligible'],0)
            self.assertTrue(all(h['own']==0 and h['rule_common']==0 and h['horizon_common']==0
                                for h in pop['rules'][r]['horizons'].values()))

    def test_qms84_omission_population_reconciles_with_late_and_unwindowed_rows(self):
        """Late and unidentified-window notifications remain in the complete-input census."""
        t0 = WTS
        w2 = t0 + 1800
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 3.0, 0.50, 0.51, (t0 + 3) * 1000),
                trade(t0 + 3.5, (t0 + 3.4) * 1000, tx=tx_hash(1)),
                book(t0 + 1250.0, 0.50, 0.51, (t0 + 1250) * 1000, cid=CID2, wts=w2),   # passes end_ts + 302 on both clocks
                trade(t0 + 1260.0, (t0 + 1259.9) * 1000, tx=tx_hash(2)),               # late row of the finalised window
                trade(t0 + 1261.0, (t0 + 1260.9) * 1000, tx=tx_hash(3), cid=CID3, row_overrides={"wts": None})]
        arch, pin = build_archive(self.root, {rec_name(): rows})
        c7 = load_day(run(arch, pin, self.out))["7_contract_eligibility_diagnostics"]
        pop = c7["population"]
        self.assertEqual(pop["pm_trade_notifications"], 3)
        self.assertEqual(pop["measured"], 3)
        self.assertEqual(pop["not_measured"], {"no_cid": 0})
        self.assertTrue(pop["reconciles"])
        self.assertIn("last indexed row", c7["finalisation_rule"])

    def test_qms84_omission3_rule_common_horizon_common_and_intervening(self):
        """QMS #84 omission 3: per horizon the R-only / V-only / both counts, per
        rule the horizon-common count, and per defined endpoint the number of
        OTHER notifications of the same (cid, leg) whose origin on the rule's
        clock lies in (origin, endpoint_stamp], bucketed 0 / 1 / 2-5 / >5.
        Q9 has no venue stamp (R only); Q10 is received after end_ts (its R
        baseline is stale) but its venue stamp is +500.5 (V only)."""
        t0 = WTS
        offs = {10: [(10.5, 1, True), (10.7, 2, True), (10.9, 3, True)], 29: [(29.5, 10, True)],
                30: [(30.1, 4, True), (30.2, 5, True), (30.3, 6, True), (30.4, 7, True), (30.5, 8, True),
                     (30.6, 9, False)]}
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120)]
        for s in range(0, 900):
            rows.append(book(t0 + s, 0.50, 0.51, (t0 + s) * 1000))
            for off, n, with_exch in offs.get(s, []):
                if with_exch:
                    rows.append(trade(t0 + off, (t0 + off) * 1000, tx=tx_hash(n)))
                else:
                    rows.append(trade(t0 + off, (t0 + off) * 1000, tx=tx_hash(n), inv=["exch"],
                                      raw_overrides={"timestamp": "x"}, row_overrides={"exch": None}))
        rows.append(trade(t0 + 950.0, (t0 + 500.5) * 1000, tx=tx_hash(11)))           # Q10
        rows.append(reap(t0 + 960.0, 11, inv_field=1))
        arch, pin = build_archive(self.root, {rec_name(): rows})
        c7 = load_day(run(arch, pin, self.out))["7_contract_eligibility_diagnostics"]
        # QMS 86: this deliberately sparse fixture is excluded at WINDOW level.
        # Its old pre-exclusion endpoint counts are not the admitted population.
        pop=c7['population_counts']
        self.assertGreater(pop['windows']['excluded_union'],0)
        for r in ('R','V'):
            self.assertEqual(pop['rules'][r]['eligible'],0)
            self.assertTrue(all(h['own']==0 and h['rule_common']==0 and h['horizon_common']==0
                                for h in pop['rules'][r]['horizons'].values()))

    def test_qms84_omission4_matched_unmatched_composition_and_recording_lag(self):
        """QMS #84 omission 4: the item-6 composition split by the item-4 hash
        status of each notification (shared_1to1 / ws_only / ambiguous /
        null_tx), reconciling with item 6, and the sidecar recording lag
        ts_recorded - trade_ts over the day's sidecar trade rows (one row
        4.5 s, one without trade_ts)."""
        t0 = WTS
        e = lambda s: (t0 + s) * 1000  # noqa: E731
        rows = [session_start(t0 - 300), feed_start(t0 - 120), pm_subscribe(t0 - 120),
                book(t0 + 1.0, 0.50, 0.51, e(1.0)),
                trade(t0 + 1.1, e(1.05), side="BUY", px=0.5, sz=10.0, tx=tx_hash(1)),       # shared 1:1
                trade(t0 + 1.2, e(1.15), side="SELL", px=0.3, sz=4.0, tx=tx_hash(2)),       # WS only
                trade(t0 + 1.3, e(1.25), side="BUY", px=0.7, sz=6.0, tx=tx_hash(3), leg="DN", tok=TOK_DN),
                trade(t0 + 1.4, e(1.35), side="BUY", px=0.7, sz=6.0, tx=tx_hash(3), leg="DN", tok=TOK_DN),
                dict(trade(t0 + 1.5, e(1.45), side="BUY", px=0.1, sz=2.0, tx=tx_hash(5)), tx=None,
                     raw={"market": CID, "asset_id": TOK_UP, "price": "0.1", "size": "2.0", "side": "BUY",
                          "timestamp": str(int(round(e(1.45)))), "fee_rate_bps": "0", "transaction_hash": "0xBAD"}),
                reap(t0 + 912.0, 5, no_txhash=1)]
        side = [sc_marker("window_start", t0 - 118, window_ts=float(t0), end_ts=float(t0 + 900)),
                sc_trade(tx_hash(1), t0 + 3.0, t0 + 7.5, price=0.5, size=10.0),                      # lag 4.5 s
                sc_trade(tx_hash(3), t0 + 5.0, t0 + 6.0, price=0.7, size=6.0, asset_id=TOK_DN),     # lag 1.0 s
                sc_trade(tx_hash(99), t0 + 8.0, t0 + 10.0),                                         # lag 2.0 s
                sc_trade(tx_hash(98), t0 + 1.0, t0 + 1.25, market="0x" + "ef" * 32),               # lag 0.25 s
                sc_trade(tx_hash(97), None, t0 + 2.0)]                                              # no trade_ts
        arch, pin = build_archive(self.root, {rec_name(): rows, side_name(): side})
        rep = load_day(run(arch, pin, self.out))
        comp = rep["7_contract_eligibility_diagnostics"]["4_matched_unmatched_composition"]
        by = comp["by_hash_status"]
        self.assertEqual({k: v["notifications"] for k, v in by.items()},
                         {"ambiguous": 2, "null_tx": 1, "shared_1to1": 1, "ws_only": 1})
        self.assertEqual(by["shared_1to1"]["side_leg"], {"BUY_UP": 1})
        self.assertEqual(by["ws_only"]["side_leg"], {"SELL_UP": 1})
        self.assertEqual(by["ambiguous"]["side_leg"], {"BUY_DN": 2})
        self.assertEqual(by["null_tx"]["side_leg"], {"BUY_UP": 1})
        self.assertEqual(by["ambiguous"]["price_bands_on_px"]["[0.6,0.8)"], 2)
        self.assertEqual(by["ws_only"]["price_bands_on_px"]["[0.2,0.4)"], 1)
        self.assertEqual(by["null_tx"]["price_bands_on_px"]["[0.05,0.2)"], 1)
        self.assertEqual((by["shared_1to1"]["size_quartiles"]["p50"], by["ambiguous"]["size_quartiles"]["p50"]),
                         (10.0, 6.0))
        self.assertTrue(comp["reconciles_with_item6"])
        lag = comp["sidecar_recording_lag_s"]
        self.assertEqual((lag["trade_rows"], lag["with_both_stamps"], lag["missing_or_invalid_stamp"], lag["negative"]),
                         (5, 4, 1, 0))
        self.assertEqual((lag["dist"]["p0"], lag["dist"]["p50"], lag["dist"]["p100"]), (0.25, 1.5, 4.5))
        self.assertIn("sidecar_minus_ws_venue_s_dist", comp)

    def test_qms84_omission_evaluated_list_and_selector_binding(self):
        """QMS #84 phase 2: the four omissions move from not_evaluated to an
        explicit `evaluated` list naming the section that carries each;
        not_evaluated stays an explicit list; section 7 and the manifest bind
        the selector module by its canonical-LF sha256 computed at run time;
        no Engine / run_measurement / rev is ever called."""
        arch, pin = build_archive(self.root, {rec_name(): standard_window()})
        rep = load_day(run(arch, pin, self.out))
        man = load_manifest(self.out)
        for doc in (rep, man):
            ev = doc["evaluated"]
            self.assertEqual(len(ev), 5)
            self.assertTrue(all(e["status"] == "evaluated" and e["section"].startswith("7_contract_eligibility_diagnostics.")
                                for e in ev))
            topics = " ".join(e["topic"] for e in ev).lower()
            for phrase in ("reference-age", "contract eligibility", "comparison populations", "recording-lag"):
                self.assertIn(phrase, topics)
            self.assertIsInstance(doc["not_evaluated"], list)
            self.assertTrue(all(e["status"] == "not_evaluated" for e in doc["not_evaluated"]))
            remaining = " ".join(e["topic"] for e in doc["not_evaluated"]).lower()
            for phrase in ("reference-age", "comparison populations", "recording-lag"):
                self.assertNotIn(phrase, remaining)
        gm_path = Path(qr.el.__file__)   # the shared module the QA script actually imported (code/shared/)
        want = hashlib.sha256(gm_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        c7 = rep["7_contract_eligibility_diagnostics"]
        self.assertEqual(c7["selector_module"]["canonical_lf_sha256"], want)
        self.assertEqual(man["selector_module"]["canonical_lf_sha256"], want)
        self.assertEqual(c7["selector_module"]["file"], "task7_eligibility.py")
        self.assertIn("section 3.8", c7["scope_note"])
        src = Path(qr.__file__).read_text(encoding="utf-8")
        for forbidden in ("gm.Engine", "run_measurement(", "gm.rev(", "gm.sign_of(", "gm.cell_statistics"):
            self.assertNotIn(forbidden, src)
        self.assertIn("CONTRACT ELIGIBILITY DIAGNOSTICS", qr.__doc__)
        header, _ = read_csv(self.out / "qa" / "qa_summary.csv")
        for col in ("c7_V_ts_missing", "c7_R_def_clock_300", "c7_V_def_event_20", "c7_rule_common_clock_1",
                    "c7_n_ws_only", "c7_sidecar_lag_p50_s"):
            self.assertIn(col, header)

    def test_qa_imports_only_revision_free_eligibility(self):
        """QMS 86: QA imports only revision-free shared code; hand-counted E1/QA parity is in stage2."""
        import ast
        source=Path(qr.__file__).read_text(encoding='utf-8')
        modules=[n.module for n in ast.walk(ast.parse(source)) if isinstance(n,ast.ImportFrom)]
        modules += [a.name for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Import) for a in n.names]
        self.assertIn('task7_eligibility', modules)
        self.assertNotIn('task7_gm_measurement', modules)


if __name__ == "__main__":
    unittest.main()
