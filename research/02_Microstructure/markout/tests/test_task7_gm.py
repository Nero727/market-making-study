"""Fixtures for task7_gm_measurement.py (section 4 E1 measurement contract).

Every test is a meaningful counterexample against a sentence of section 4 (or
section 7) of TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md, named in its
docstring.  Selector tests call the pure section-4 functions on in-memory rows;
pipeline tests build a tiny synthetic archive (gzipped JSONL + synthetic
SHA256SUMS + a manifest and separate synthetic admission record) in a temporary
directory and run the whole measurement.  No real data is used anywhere.

Collected by ``python -m pytest -q`` from the repository root and runnable
directly with ``python test_task7_gm.py`` (unittest).
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from fractions import Fraction
from pathlib import Path

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "code")
for _sub in ("shared", "quality_check", "measurement", "presentation"):   # folder layout 2026-10-06
    sys.path.insert(0, os.path.join(_CODE, _sub))
import task7_gm_measurement as gm  # noqa: E402

# Row builders and the gz / SHA256SUMS writers below are copied (not imported) from
# test_task7_qa.py so that this file has no dependency on the quality-report fixtures.
WTS = 1789603200                      # 2026-09-17 00:00:00Z, a multiple of 900
D18 = WTS + 86400                     # 2026-09-18 00:00:00Z
DAY = "20260917"
CID = "0x" + "ab" * 32
SID = "1789555227"
TOK_UP = "62547196275576141189837569025050708285795892038003779754138664561255477827018"
TOK_DN = "11111111111111111111111111111111111111111111111111111111111111111111111111111"
GRANTED = {"status": "granted", "qms": 99, "operator_directive_date": "2026-10-05",
           "report_sha256": "ab" * 32, "note": "SYNTHETIC fixture admission -- grants nothing outside this test"}
NOT_GRANTED = {"status": "not_granted", "qms": None, "operator_directive_date": None, "report_sha256": None,
               "note": "written by the quality report"}


def cid_of(k):
    return "0x" + f"{k:064x}"


def session_start(t, sid=SID, schema=3):
    return {"t": t, "ev": "session_start", "schema_version": schema, "session_id": sid,
            "args": {"span_min": 15, "also_m5": False, "linger_s": 10.0, "prefetch_lead_s": 120.0,
                     "discovery_poll_s": 8.0}}


def session_stop(t):
    return {"t": t, "ev": "session_stop"}


def feed_start(t, cid=CID, wts=WTS, end_ts=None):
    return {"t": t, "ev": "feed_start", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid,
            "slug": f"btc-updown-15m-{wts}", "window_ts": wts, "span": 15,
            "end_ts": end_ts if end_ts is not None else float(wts + 900), "connected": True,
            "tokens_up_dn": [TOK_UP, TOK_DN]}


def book(t, bid, ask, exch_ms, cid=CID, wts=WTS, leg="UP", k=None):
    row = {"t": t, "m": int(t * 1e9) if isinstance(t, (int, float)) and not isinstance(t, bool) else None,
           "src": "PM_BOOK", "cid": cid, "slug": f"btc-updown-15m-{wts}", "wts": wts, "span": 15, "leg": leg,
           "exch": exch_ms, "bid": bid, "ask": ask, "bid_sz": 1.0, "ask_sz": 1.0, "bids": [], "asks": []}
    if k is not None:
        row["k"] = k
    return row


def tx_hash(n):
    return "0x" + f"{n:064x}"


def trade(t, exch_ms, side="BUY", px=0.5, sz=10.0, tx=None, cid=CID, wts=WTS, leg="UP", row_overrides=None):
    tx = tx if tx is not None else tx_hash(int(t * 1000) % 10 ** 12)
    row = {"t": t, "src": "PM_TRADE", "cid": cid, "slug": f"btc-updown-15m-{wts}", "wts": wts, "span": 15,
           "leg": leg, "tok": TOK_UP if leg == "UP" else TOK_DN, "exch": exch_ms, "side": side, "px": px,
           "sz": sz, "fee_bps": 0.0, "tx": tx, "raw": {}}
    if row_overrides:
        row.update(row_overrides)
    return row


def reap(t, logged, cid=CID, wts=WTS, rej_token=0, rej_field=0, no_txhash=0, inv_field=0):
    return {"t": t, "ev": "window_reap", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid, "events": 1,
            "reconnects": 0, "trades": {"logged": logged, "rej_token": rej_token, "rej_field": rej_field,
                                        "no_txhash": no_txhash, "inv_field": inv_field}}


def dense_books(wts, cid, slope=0.0, step=1.0, start=-120, stop=900, up=(0.50, 0.52), dn=(0.48, 0.50)):
    """Genuine books every `step` s on both legs over [wts+start, wts+stop), venue stamp = receipt
    stamp (ms); the UP mid drifts by `slope` per second (exact at integer offsets)."""
    rows = []
    s = start
    while s < stop:
        t = wts + s
        rows.append(book(t, round(up[0] + slope * s, 9), round(up[1] + slope * s, 9), t * 1000, cid, wts, "UP"))
        rows.append(book(t, dn[0], dn[1], t * 1000, cid, wts, "DN"))
        s += step
    return rows


def window_rows(wts, cid, trades, slope=0.0, step=1.0, extra=(), reap_logged=None, with_reap=True, start=-120):
    """A discovered window: feed_start, dense books, the given trades, extra rows, one reap."""
    rows = [feed_start(wts - 120, cid, wts)] + dense_books(wts, cid, slope, step, start=start) + list(trades) + list(extra)
    if with_reap:
        rows.append(reap(wts + 910.0, len(trades) if reap_logged is None else reap_logged, cid, wts))
    return rows


def write_gz(path: Path, rows):
    with gzip.open(path, "wb") as fh:
        for r in rows:
            line = r if isinstance(r, (bytes, bytearray)) else json.dumps(r, separators=(",", ":")).encode()
            fh.write(line + b"\n")


def build_archive(root: Path, files: dict, tamper_after=None):
    """files: {name: rows}.  Returns (archive_dir, self_pin_hex, {name: sha256})."""
    arch = root / "archive"
    arch.mkdir()
    digests = {}
    for name, rows in files.items():
        write_gz(arch / name, rows)
        digests[name] = hashlib.sha256((arch / name).read_bytes()).hexdigest()
    sums = "".join(f"{digests[n]} *{n}\n" for n in sorted(files)).encode()
    (arch / "SHA256SUMS").write_bytes(sums)
    if tamper_after:
        with gzip.open(arch / tamper_after, "ab") as fh:
            fh.write(b'{"t":1,"src":"BIN"}\n')
    return arch, hashlib.sha256(sums).hexdigest(), digests


def rec_name(sid=SID, day=DAY):
    return f"recorder_{sid}_{day}.jsonl.gz"


def file_entry(name, digest, cls="v3_recorder"):
    sid, day = name[len("recorder_"):-len(".jsonl.gz")].split("_")
    return {"name": name, "class": cls, "sha256": digest, "session_id": sid, "date": day,
            "min_t": None, "max_t": None}


def build_manifest(root: Path, arch: Path, pin, digests, admission=GRANTED, drop=(), path_name="manifest.json",
                   classes=None, extra=None):
    """The subset of the quality report's manifest that the measurement reads."""
    man = {"generator": "synthetic", "archive_path_as_given": str(arch), "archive_path_resolved": str(arch),
           "sha256sums": {"canonical_lf_sha256": pin, "entries": len(digests)},
           "files": [file_entry(n, d, (classes or {}).get(n, "v3_recorder")) for n, d in sorted(digests.items())],
           "sessions": {SID: {"session_id": SID, "schema_version": 3, "linger_s": 10.0}},
           "admission": admission}
    if extra:
        man.update(extra)
    for key in drop:
        if "." in key:
            top, sub = key.split(".", 1)
            if top == "files[]":
                for f in man["files"]:
                    f.pop(sub, None)
            else:
                man[top].pop(sub, None)
        else:
            man.pop(key, None)
    p = root / path_name
    p.write_bytes(json.dumps(man, indent=1, sort_keys=True).encode("utf-8"))
    # QMS 86: fixture approval is a separate record binding real fixture bytes.
    report = root / "report.md"
    report.write_bytes(b"Synthetic task-7 report; no approval outside this test.\n")
    listing = root / "DATA_MAP.md"
    listing.write_bytes(b"Synthetic source listing; no real source authorization.\n")
    windows = {}
    for name in digests:
        with gzip.open(arch / name, 'rt', encoding='utf-8') as fh:
            for line in fh:
                try: row = json.loads(line)
                except ValueError: continue
                if isinstance(row, dict) and row.get('cid'):
                    w = row.get('window_ts', row.get('wts'))
                    if isinstance(w, int): windows.setdefault(row['cid'], w)
    adm = dict(man.get('admission') or {})
    if adm.get('report_sha256') == GRANTED['report_sha256']:
        adm['report_sha256'] = hashlib.sha256(report.read_bytes()).hexdigest()
    adm.update(data_map_sha256=hashlib.sha256(listing.read_bytes()).hexdigest(),
               input_manifest_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
               recorder_files=[{'name': f['name'], 'sha256': f['sha256']} for f in man.get('files', [])
                               if f.get('class') == 'v3_recorder' and 'sha256' in f and 'name' in f],
               windows=[{'cid': cid, 'window_ts': w} for cid,w in sorted(windows.items())])
    (root/'admission.json').write_text(json.dumps(adm), encoding='utf-8', newline='\n')
    return p


def argv_for(manifest: Path, pin, out: Path, extra=()):
    return ["--manifest", str(manifest), "--archive-pin", pin, "--out-dir", str(out), "--quiet", *extra]


def read_csv(path: Path):
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    return header, [dict(zip(header, r)) for r in rows[1:]]


KEY = ("rule", "horizon_type", "horizon", "side", "leg", "price_band", "tte_band", "era", "eligibility_basis",
       "weighting", "statistic")


def e1_index(path: Path):
    """{key tuple: (value, cell_status)} of one E1 table."""
    _, rows = read_csv(path)
    return {tuple(r[c] for c in KEY): (r["value"], r["cell_status"]) for r in rows}


def cell(idx, rule, htype, h, side, leg, band, tte, era, basis, weighting):
    """All statistics of one cell: {statistic: value} plus the status."""
    out = {}
    status = None
    for stat in gm.STATISTICS:
        v, status = idx[(rule, htype, str(h), side, leg, band, tte, era, basis, weighting, stat)]
        out[stat] = v
    out["cell_status"] = status
    return out


def rows_dict(rows):
    return [dict(enumerate(r)) for r in rows]


class SelectorTests(unittest.TestCase):
    """Pure section-4 selectors on in-memory rows of one (cid, leg)."""

    def books_R(self, rows):
        return gm.ordered_books(rows, "R")

    def test_book_eligibility_binding(self):
        """4.1 Binding (QMS #84): eligible iff bid and ask are finite, numeric, non-boolean and
        0 <= bid < ask <= 1; a side missing/null, boolean, NaN, infinity, out of [0,1] or
        bid >= ask is ineligible."""
        ok = {"bid": 0.0, "ask": 1.0}
        self.assertTrue(gm.book_eligible(ok), "bid = 0 and ask = 1 lie inside the closed range")
        self.assertTrue(gm.book_eligible({"bid": 0.49, "ask": 0.5}))
        bad = [
            {"bid": True, "ask": 0.6}, {"bid": 0.4, "ask": True}, {"bid": False, "ask": 0.5},
            {"bid": float("nan"), "ask": 0.6}, {"bid": 0.4, "ask": float("inf")},
            {"bid": -0.01, "ask": 0.5}, {"bid": 0.4, "ask": 1.0001},
            {"bid": 0.5, "ask": 0.5}, {"bid": 0.52, "ask": 0.5},
            {"bid": None, "ask": 0.5}, {"ask": 0.5}, {"bid": "0.4", "ask": 0.5},
        ]
        for row in bad:
            self.assertFalse(gm.book_eligible(row), f"{row} must be ineligible")

    def test_unorderable_stamps_take_no_rank_per_clock(self):
        """4.2 Binding (QMS #84): a book row whose stamp on a rule's clock is missing, null,
        non-numeric, boolean or non-finite is unorderable on that clock: counted (ts_unorderable,
        per clock), never a reference, no rank -- but it may still be ordered on the other clock."""
        rows = [{"t": 1.0, "exch": 1000.0, "bid": 0.4, "ask": 0.5},
                {"t": 2.0, "exch": True, "bid": 0.4, "ask": 0.5},            # boolean venue stamp
                {"t": float("nan"), "exch": 3000.0, "bid": 0.4, "ask": 0.5},  # NaN receipt stamp
                {"t": "4.0", "exch": "4000", "bid": 0.4, "ask": 0.5},         # strings on both clocks
                {"t": None, "exch": None, "bid": 0.4, "ask": 0.5},
                {"exch": 6000.0, "bid": 0.4, "ask": 0.5}]                     # t missing
        for row, clock, expect in ((rows[1], "V", None), (rows[1], "R", 2.0), (rows[2], "R", None),
                                   (rows[2], "V", 3000.0), (rows[3], "R", None), (rows[3], "V", None),
                                   (rows[5], "R", None), (rows[5], "V", 6000.0)):
            self.assertEqual(gm.stamp(row, clock), expect)
        obR, obV = gm.ordered_books(rows, "R"), gm.ordered_books(rows, "V")
        self.assertEqual((len(obR), obR.n_unorderable), (2, 4))
        self.assertEqual((len(obV), obV.n_unorderable), (3, 3))
        self.assertEqual(obV.stamps, [1000.0, 3000.0, 6000.0])
        # the boolean-stamped row is never a V reference: the V baseline at 2500 ms is row 0 (1500 ms old)
        ep = gm.select_baseline(obV, 2500.0, "V")
        self.assertTrue(ep.defined)
        self.assertEqual(ep.stamp, 1000.0)

    def test_selection_before_eligibility_stale_valid_book_does_not_rescue(self):
        """4.1: "the latest genuine observation is selected first and then validated ... If it is
        ineligible, the notification is rejected for that rule -- the search does not step back to
        an older valid book."  4.1: keepalives "neither refresh a reference nor hide an invalid one"."""
        origin = 100.0
        rows = [{"t": 98.5, "exch": 98500.0, "bid": 0.50, "ask": 0.52},            # valid, 1.5 s old
                {"t": 99.5, "exch": 99500.0, "bid": 0.52, "ask": 0.52}]            # latest: locked
        ep = gm.select_baseline(self.books_R(rows), origin, "R")
        self.assertFalse(ep.defined)
        self.assertEqual(ep.reason, "ineligible_book")
        # a keepalive newer than the locked book does not hide it, nor refresh anything
        ep = gm.select_baseline(self.books_R(rows + [{"t": 99.9, "exch": 99900.0, "bid": 0.5, "ask": 0.52, "k": 1}]),
                                origin, "R")
        self.assertEqual(ep.reason, "ineligible_book")
        # a keepalive newer than a stale valid book does not refresh its freshness
        rows2 = [{"t": 97.0, "exch": 97000.0, "bid": 0.50, "ask": 0.52},
                 {"t": 99.9, "exch": 99900.0, "bid": 0.50, "ask": 0.52, "k": 1}]
        ep = gm.select_baseline(self.books_R(rows2), origin, "R")
        self.assertEqual(ep.reason, "freshness")
        self.assertEqual(self.books_R(rows2).n_keepalive, 1)
        # an invalid NEWER book after the origin must not rescue a clock horizon either
        rows3 = [{"t": 100.5, "exch": 100500.0, "bid": 0.50, "ask": 0.52},
                 {"t": 100.9, "exch": 100900.0, "bid": None, "ask": 0.52}]          # latest at/before target: missing side
        ep = gm.select_clock_horizon(self.books_R(rows3), origin, 1, "R", window_end=1000.0)
        self.assertEqual(ep.reason, "ineligible_book")

    def test_freshness_cap_exact_boundary(self):
        """4.1 "Freshness cap, both rules: 2 s"; 4.2 clock horizons "freshness: target - stamp <= 2 s".
        Implemented inclusive: a reference exactly 2.000 s (2000 ms) old passes; 2.001 s fails."""
        for age, defined in ((2.0, True), (2.0000001, False), (1.999, True)):
            rows = [{"t": 100.0 - age, "exch": (100.0 - age) * 1000, "bid": 0.4, "ask": 0.5}]
            ep = gm.select_baseline(self.books_R(rows), 100.0, "R")
            self.assertEqual(ep.defined, defined, f"age {age}")
            if not defined:
                self.assertEqual(ep.reason, "freshness")
        for age_ms, defined in ((2000.0, True), (2001.0, False)):
            rows = [{"t": 1.0, "exch": 100000.0 - age_ms, "bid": 0.4, "ask": 0.5}]
            ep = gm.select_baseline(gm.ordered_books(rows, "V"), 100000.0, "V")
            self.assertEqual(ep.defined, defined, f"age {age_ms} ms")
        # clock horizon: target - stamp == 2 passes; the tail gap of exactly 2 s is not a path gap either
        rows = [{"t": 100.5, "exch": 0.0, "bid": 0.4, "ask": 0.5}, {"t": 108.0, "exch": 0.0, "bid": 0.4, "ask": 0.5}]
        ep = gm.select_clock_horizon(self.books_R(rows), 100.0, 10, "R", window_end=1000.0)
        self.assertEqual(ep.reason, "path_gap", "100.5 -> 108.0 is a 7.5 s gap")
        rows = [{"t": 100.0 + s, "exch": 0.0, "bid": 0.4, "ask": 0.5} for s in (0.5, 2.0, 4.0, 6.0, 8.0)]
        ep = gm.select_clock_horizon(self.books_R(rows), 100.0, 10, "R", window_end=1000.0)
        self.assertTrue(ep.defined, "target 110 - stamp 108 = 2.0 passes; all gaps are exactly 2.0")
        rows[-1]["t"] = 107.999
        ep = gm.select_clock_horizon(self.books_R(rows), 100.0, 10, "R", window_end=1000.0)
        self.assertEqual(ep.reason, "freshness")

    def test_equal_stamps_are_ties_not_references(self):
        """4.2: "A baseline reference must be stamped strictly before the event origin ... Equal
        stamps are ties: counted (ts_tie) and ineligible for that role."  The tied row is the
        outside the candidate set; the older strictly-earlier book is selected (QMS 85 A1)."""
        rows = [{"t": 99.0, "exch": 99000.0, "bid": 0.4, "ask": 0.5},
                {"t": 100.0, "exch": 100000.0, "bid": 0.4, "ask": 0.5}]
        ep = gm.select_baseline(self.books_R(rows), 100.0, "R")
        self.assertTrue(ep.defined)
        self.assertIsNone(ep.reason)
        self.assertTrue(ep.flags["ts_tie"])
        ep = gm.select_baseline(gm.ordered_books(rows, "V"), 100000.0, "V")
        self.assertIsNone(ep.reason)
        # a clock horizon whose only row in [origin, target] is stamped AT the origin is a tie too
        ep = gm.select_clock_horizon(self.books_R(rows), 100.0, 1, "R", window_end=1000.0)
        self.assertEqual(ep.reason, "no_row")
        # event horizons rank rows STRICTLY after the origin: the tied row takes no rank
        rows2 = rows + [{"t": 100.4, "exch": 100400.0, "bid": 0.4, "ask": 0.5}]
        ep = gm.select_event_horizon(self.books_R(rows2), 100.0, 1, "R", window_end=1000.0)
        self.assertTrue(ep.defined)
        self.assertEqual(ep.stamp, 100.4)

    def test_RV_inversion_and_retrospective_V_reference(self):
        """4.1: under V "a book row received before the notification but stamped later (an inversion)
        is skipped by construction, and the notification carries an inversion_present flag"; "A book
        row received after the notification may qualify; such references are retrospective and are
        counted separately". 4.2: inversion_present is "defined against the latest genuine
        receipt-preceding book"."""
        tr = {"t": 100.0, "exch": 100000.0, "side": "BUY"}
        A = {"t": 99.0, "exch": 99000.0, "bid": 0.50, "ask": 0.52}      # earlier on both clocks
        B = {"t": 99.8, "exch": 100300.0, "bid": 0.60, "ask": 0.62}     # received before, venue-stamped AFTER the trade
        rows = [A, B]
        epR = gm.select_baseline(self.books_R(rows), 100.0, "R")
        self.assertEqual(epR.mid, 0.61, "R takes the latest received book even though it is an inversion")
        epV = gm.select_baseline(gm.ordered_books(rows, "V"), 100000.0, "V", receipt_origin=100.0)
        self.assertEqual(epV.mid, 0.51, "V skips the inverted row and takes the strictly earlier venue stamp")
        self.assertIs(epV.flags["retrospective"], False)
        self.assertIs(gm.inversion_present(self.books_R(rows), tr), True)
        # a book received AFTER the notification but venue-stamped before it: a retrospective V reference
        C = {"t": 100.4, "exch": 99900.0, "bid": 0.70, "ask": 0.72}
        rows2 = [A, C]
        epV = gm.select_baseline(gm.ordered_books(rows2, "V"), 100000.0, "V", receipt_origin=100.0)
        self.assertEqual(epV.mid, 0.71)
        self.assertIs(epV.flags["retrospective"], True)
        epR = gm.select_baseline(self.books_R(rows2), 100.0, "R")
        self.assertEqual(epR.mid, 0.51, "R never uses a row received after t")
        self.assertIs(gm.inversion_present(self.books_R(rows2), tr), False)
        # inversion cannot be determined when the trade's venue stamp is unorderable
        self.assertIsNone(gm.inversion_present(self.books_R(rows), {"t": 100.0, "exch": None}))

    def test_clock_horizon_as_of_selection(self):
        """4.2: "m_h = mid of the latest genuine row ... stamped at or before the target and strictly
        after the origin ... No row => undefined (h_undefined), never filled, never clamped. A
        pre-origin row is never a post reference." """
        origin = 100.0
        rows = [{"t": 99.5, "exch": 0.0, "bid": 0.40, "ask": 0.42},
                {"t": 100.4, "exch": 0.0, "bid": 0.50, "ask": 0.52},
                {"t": 101.0, "exch": 0.0, "bid": 0.60, "ask": 0.62},      # exactly at the target: at or before
                {"t": 101.3, "exch": 0.0, "bid": 0.70, "ask": 0.72}]      # after the target: not selected
        ep = gm.select_clock_horizon(self.books_R(rows), origin, 1, "R", window_end=1000.0)
        self.assertTrue(ep.defined)
        self.assertEqual(ep.mid, 0.61)
        # only a pre-origin row before the target -> no_row (never a post reference, never filled)
        ep = gm.select_clock_horizon(self.books_R(rows[:1]), origin, 1, "R", window_end=1000.0)
        self.assertEqual(ep.reason, "no_row")
        # V: target_ms = origin_ms + 1000 h; the row at exactly target is at-or-before
        rowsV = [{"t": 0, "exch": 101000.0, "bid": 0.6, "ask": 0.62}, {"t": 0, "exch": 100500.0, "bid": 0.5, "ask": 0.52}]
        ep = gm.select_clock_horizon(gm.ordered_books(rowsV, "V"), 100000.0, 1, "V", window_end=10 ** 9)
        self.assertEqual(ep.mid, 0.61)

    def test_event_horizon_ranking_includes_invalid_rows(self):
        """4.2: "Rank all genuine rows strictly after the origin, including invalid books; the k-th
        row is selected and validated. An invalid k-th row makes that horizon undefined; it retains
        its rank and does not alter the ranks of later rows."  "no freshness cap applies to an event
        horizon"; "Rows whose quotes equal the previous row's still count"."""
        origin = 100.0
        rows = [{"t": 100.0, "exch": 0.0, "bid": 0.1, "ask": 0.2},        # at the origin: not ranked
                {"t": 101.5, "exch": 0.0, "bid": 0.50, "ask": 0.52},      # rank 1 (1.5 s after: no freshness cap)
                {"t": 101.6, "exch": 0.0, "bid": 0.52, "ask": 0.52},      # rank 2: locked
                {"t": 101.7, "exch": 0.0, "bid": 0.50, "ask": 0.52},      # rank 3: equal quotes still count
                {"t": 101.8, "exch": 0.0, "bid": 0.60, "ask": 0.62, "k": 1},   # keepalive: never ranked
                {"t": 101.9, "exch": 0.0, "bid": 0.70, "ask": 0.72}]      # rank 4
        ob = self.books_R(rows)
        self.assertEqual(gm.select_event_horizon(ob, origin, 1, "R", 1000.0).mid, 0.51)
        ep2 = gm.select_event_horizon(ob, origin, 2, "R", 1000.0)
        self.assertEqual(ep2.reason, "ineligible_book")
        self.assertEqual(gm.select_event_horizon(ob, origin, 3, "R", 1000.0).mid, 0.51)
        self.assertEqual(gm.select_event_horizon(ob, origin, 4, "R", 1000.0).mid, 0.71)
        self.assertEqual(gm.select_event_horizon(ob, origin, 5, "R", 1000.0).reason, "no_row")
        self.assertEqual(gm.select_event_horizon(ob, origin, 20, "R", 1000.0).reason, "no_row")

    def test_path_rule_segments(self):
        """4.2 path rule: a gap of more than 2 s "from the origin to the first genuine row after it,
        between consecutive genuine rows, and, for clock horizons, from the last genuine row at or
        before the target to the target itself; invalid-but-genuine rows count as rows", or a session
        boundary inside (origin, target], makes the horizon undefined (path_gap)."""
        origin = 100.0
        valid = {"bid": 0.4, "ask": 0.5}
        mk = lambda offs, invalid=(): [dict(valid, t=origin + o, exch=0.0, **({"bid": 0.5} if o in invalid else {}))
                                       for o in offs]
        # origin -> first row: 2.5 s
        ep = gm.select_clock_horizon(self.books_R(mk([2.5, 4, 6, 8, 10])), origin, 10, "R", 1000.0)
        self.assertEqual(ep.reason, "path_gap")
        # between consecutive rows: 2 -> 5
        ep = gm.select_clock_horizon(self.books_R(mk([1, 2, 5, 6, 8, 10])), origin, 10, "R", 1000.0)
        self.assertEqual(ep.reason, "path_gap")
        # the same gap closed by an INVALID genuine row at 3.5: path intact, endpoint valid
        ep = gm.select_clock_horizon(self.books_R(mk([1, 2, 3.5, 5, 6, 8, 10], invalid=(3.5,))), origin, 10, "R", 1000.0)
        self.assertTrue(ep.defined)
        # event horizon: k-th row reached across a 3 s gap -> path_gap although no freshness cap applies
        ep = gm.select_event_horizon(self.books_R(mk([1, 2, 5])), origin, 3, "R", 1000.0)
        self.assertEqual(ep.reason, "path_gap")
        ep = gm.select_event_horizon(self.books_R(mk([1, 2, 4])), origin, 3, "R", 1000.0)
        self.assertTrue(ep.defined)
        # a session boundary inside (origin, target]
        ob = self.books_R(mk([1, 2, 4, 6, 8, 10]))
        self.assertEqual(gm.select_clock_horizon(ob, origin, 10, "R", 1000.0, session_boundaries=[gm.SessionBoundary("a","b",105.0,105.0,None,None)]).reason, "path_gap")
        self.assertTrue(gm.select_clock_horizon(ob, origin, 10, "R", 1000.0, session_boundaries=[gm.SessionBoundary("a","b",100.0,100.0,None,None),gm.SessionBoundary("b","c",110.5,110.5,None,None)]).defined,
                        "boundaries at the origin itself or after the target are outside (origin, target]")
        # no row at all inside (origin, target] with a 1 s horizon is not a path gap (1 s <= 2 s): reason is no_row
        self.assertEqual(gm.select_clock_horizon(self.books_R(mk([5])), origin, 1, "R", 1000.0).reason, "no_row")

    def test_window_end_refusal_nothing_clamped(self):
        """4.2: "If the target or stamp_k is >= end_ts of the nominal window, the horizon is
        undefined (beyond_window). Nothing is clamped." """
        origin = 100.0
        rows = [{"t": origin + o, "exch": (origin + o) * 1000, "bid": 0.4, "ask": 0.5} for o in (0.5, 1, 2, 3, 4)]
        ob = self.books_R(rows)
        self.assertEqual(gm.select_clock_horizon(ob, origin, 1, "R", window_end=101.0).reason, "beyond_window",
                         "target exactly at end_ts is beyond the window")
        self.assertTrue(gm.select_clock_horizon(ob, origin, 1, "R", window_end=101.0000001).defined)
        self.assertEqual(gm.select_event_horizon(ob, origin, 3, "R", window_end=102.0).reason, "beyond_window",
                         "stamp_k = 102.0 is not < end_ts")
        self.assertTrue(gm.select_event_horizon(ob, origin, 2, "R", window_end=102.0).defined)
        obV = gm.ordered_books(rows, "V")
        self.assertEqual(gm.select_clock_horizon(obV, origin * 1000, 1, "V", window_end=101.0 * 1000).reason,
                         "beyond_window")

    def test_era_split_exact_instant(self):
        """4.3 Binding (QMS #84): era = pre_0920 iff the origin on the rule's clock is < 1789862400 s
        (1789862400000 ms) and from_0920 iff >= it; no fractional-second ambiguity."""
        self.assertEqual(gm.era_of(1789862400.0, "R"), "from_0920")
        self.assertEqual(gm.era_of(1789862399.999999, "R"), "pre_0920")
        self.assertEqual(gm.era_of(1789862400000.0, "V"), "from_0920")
        self.assertEqual(gm.era_of(1789862399999.0, "V"), "pre_0920")
        self.assertEqual(gm.era_of(1789862400.0 * 1000 - 0.5, "V"), "pre_0920")

    def test_band_boundaries(self):
        """4.3: price bands [0.00,0.05), ..., [0.80,0.95), [0.95,1.00]; TTE bands [0,180), [180,480),
        [480,900] with the last closed at 900 "so that a notification exactly at window_ts
        (TTE = 900 s) is banded"; undefined baseline -> `undefined` stratum."""
        self.assertEqual(gm.price_band(0.05), "[0.05,0.20)")
        self.assertEqual(gm.price_band(0.0499999), "[0.00,0.05)")
        self.assertEqual(gm.price_band(0.95), "[0.95,1.00]")
        self.assertEqual(gm.price_band(0.9499999), "[0.80,0.95)")
        self.assertEqual(gm.price_band(1.0), "[0.95,1.00]")
        self.assertEqual(gm.price_band(0.0), "[0.00,0.05)")
        self.assertEqual(gm.price_band(None), "undefined")
        self.assertEqual(gm.price_band(1.0000001), "undefined")
        end = 1000.0
        self.assertEqual(gm.tte_band(end, end - 180.0, "R"), "[180,480)")
        self.assertEqual(gm.tte_band(end, end - 179.999, "R"), "[0,180)")
        self.assertEqual(gm.tte_band(end, end - 480.0, "R"), "[480,900]")
        self.assertEqual(gm.tte_band(end, end - 900.0, "R"), "[480,900]")
        self.assertEqual(gm.tte_band(end, end - 900.001, "R"), "undefined")
        self.assertEqual(gm.tte_band(end, end, "R"), "[0,180)")
        self.assertEqual(gm.tte_band(end, end + 0.001, "R"), "undefined")
        self.assertEqual(gm.tte_band(end, end * 1000 - 480000.0, "V"), "[480,900]")
        self.assertEqual(gm.tte_band(end, end * 1000 - 479999.0, "V"), "[180,480)")

    def test_side_signs(self):
        """4.4: "rev_i(h) = s_i * (m_h - m_0)" with s_i = +1 (BUY) or -1 (SELL)."""
        self.assertAlmostEqual(gm.rev("BUY", 0.51, 0.53), 0.02)
        self.assertAlmostEqual(gm.rev("SELL", 0.51, 0.53), -0.02)
        self.assertAlmostEqual(gm.rev("SELL", 0.51, 0.49), 0.02)
        self.assertIsNone(gm.rev("buy", 0.51, 0.53), "the frozen vocabulary is BUY / SELL")
        self.assertIsNone(gm.rev("BUY", None, 0.53))

    def test_statistics_weights_quantiles_and_share(self):
        """4.5: window_equal weights 1/(W n_w); pooled 1/N; "Q(q) = the smallest observed value whose
        cumulative normalized weight is >= q"; "share_positive = weighted share of rev > 0 (zeros count
        as not positive)"; mean_rev_over_spread is a mean of ratios."""
        values = [-1.0, 0.0, 2.0, 3.0, 5.0]
        windows = [1, 1, 1, 1, 2]                      # window 1 holds four, window 2 one
        weights, total = gm.window_equal_weights(windows)
        self.assertEqual([Fraction(w, total) for w in weights], [Fraction(1, 8)] * 4 + [Fraction(1, 2)])
        # median: cumulative weight at 3.0 is exactly 4/8 = 1/2 (>= q) -> 3.0, not 5.0
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(1, 2)), 3.0)
        # ... but an epsilon less weight on the first four pushes the median to 5.0
        self.assertEqual(gm.weighted_quantile(values, [1, 1, 1, 1, 5], 9, Fraction(1, 2)), 5.0)
        # q25: cumulative at 0.0 is 2/8 = 1/4 exactly -> 0.0 (>= q, the smallest such value)
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(1, 4)), 0.0)
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(3, 4)), 5.0)
        pw, pt = gm.pooled_weights(5)
        self.assertEqual(gm.weighted_quantile(values, pw, pt, Fraction(1, 2)), 2.0)
        self.assertEqual(gm.weighted_quantile(values, pw, pt, Fraction(1, 4)), 0.0)
        self.assertEqual(gm.weighted_quantile(values, pw, pt, Fraction(3, 4)), 3.0)
        self.assertAlmostEqual(gm.weighted_mean(values, weights, total), (-1 + 0 + 2 + 3) / 8 + 5 / 2)
        self.assertAlmostEqual(gm.share_positive(values, weights, total), 2 / 8 + 1 / 2)
        self.assertAlmostEqual(gm.share_positive(values, pw, pt), 3 / 5)
        self.assertAlmostEqual(gm.mean_rev_over_spread(values, [0.5, 0.5, 1.0, 1.0, 2.0], pw, pt),
                               (-2 + 0 + 2 + 3 + 2.5) / 5)
        # tied values accumulate before the test: with pooled weights the median of [1,1,1,9] is 1
        self.assertEqual(gm.weighted_quantile([9.0, 1.0, 1.0, 1.0], [1, 1, 1, 1], 4, Fraction(1, 2)), 1.0)
        # exactness: 1/3 cumulative weights never round below the point
        w3, t3 = gm.window_equal_weights([1, 2, 3])
        self.assertEqual(gm.weighted_quantile([1.0, 2.0, 3.0], w3, t3, Fraction(1, 2)), 2.0)

    def test_counts_only_and_empty_cells(self):
        """4.5: "A cell with n_notifications < 20 or n_windows < 5 is counts_only ... An empty cell is
        reported with zeros for the counts and blanks elsewhere." """
        stats, status = gm.cell_statistics([], [], [], "pooled")
        self.assertEqual((status, stats["n_notifications"], stats["n_windows"], stats["mean"]), ("empty", 0, 0, None))
        vals = [0.01] * 20
        stats, status = gm.cell_statistics(vals, [0.02] * 20, [1, 2, 3, 4] * 5, "pooled")
        self.assertEqual((status, stats["n_notifications"], stats["n_windows"], stats["mean"]), ("counts_only", 20, 4, None))
        stats, status = gm.cell_statistics(vals[:19], [0.02] * 19, list(range(19)), "pooled")
        self.assertEqual((status, stats["mean"]), ("counts_only", None))
        stats, status = gm.cell_statistics(vals, [0.02] * 20, [1, 2, 3, 4, 5] * 4, "window_equal")
        self.assertEqual(status, "ok")
        self.assertAlmostEqual(stats["mean"], 0.01)
        self.assertAlmostEqual(stats["mean_rev_over_spread"], 0.5)

    def test_serialization_format(self):
        """4.5: counts as exact integers; derived statistics as format(x, '.6g') with -0 normalized
        to 0; blanks as the empty string."""
        self.assertEqual(gm.fmt_value(-0.0), "0")
        self.assertEqual(gm.fmt_value(0.0), "0")
        self.assertEqual(gm.fmt_value(1234567.0), "1.23457e+06")
        self.assertEqual(gm.fmt_value(0.123456789), "0.123457")
        self.assertEqual(gm.fmt_value(-1e-20), "-1e-20")
        self.assertEqual(gm.fmt_value(20), "20")
        self.assertEqual(gm.fmt_value(None), "")
        self.assertEqual(gm.fmt_value(True), "1")

    def test_contract_block_mirrors_section_4(self):
        """7: declared constants (caps, bands, horizons) live only in the named CONTRACT block."""
        c = gm.CONTRACT
        self.assertEqual(c["freshness_cap_s"], 2.0)
        self.assertEqual(c["clock_horizons_s"], (1, 10, 60, 300))
        self.assertEqual(c["event_horizons_k"], (1, 5, 20))
        self.assertEqual(c["path_gap_s"], 2.0)
        self.assertEqual(c["observation_silence_s"], 60.0)
        self.assertEqual([b["label"] for b in c["price_bands"]],
                         ["[0.00,0.05)", "[0.05,0.20)", "[0.20,0.40)", "[0.40,0.60)", "[0.60,0.80)", "[0.80,0.95)", "[0.95,1.00]"])
        self.assertEqual([b["label"] for b in c["tte_bands_s"]], ["[0,180)", "[180,480)", "[480,900]"])
        self.assertEqual((c["era_split_receipt_s"], c["era_split_venue_ms"]), (1789862400, 1789862400000))
        self.assertEqual((c["cutover_utc"], c["cutover_receipt_s"]), ("2026-09-16T10:40:27Z", 1789555227))
        self.assertEqual((c["counts_only_if_n_notifications_below"], c["counts_only_if_n_windows_below"]), (20, 5))
        self.assertEqual(c["sig_digits"], 6)
        self.assertEqual(len(c["bindings_qms84"]), 4)


class PipelineTests(unittest.TestCase):
    """Whole-pipeline fixtures: synthetic archive + manifest -> outputs."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.out = self.root / "out"

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, files, admission=GRANTED, drop=(), sub=None, classes=None, extra=None):
        root = self.root if sub is None else self.root / sub
        root.mkdir(exist_ok=True)
        arch, pin, digests = build_archive(root, files)
        man = build_manifest(root, arch, pin, digests, admission=admission, drop=drop, classes=classes, extra=extra)
        return arch, pin, man

    def run_ok(self, man, pin, out=None, extra=()):
        out = out or self.out
        self.assertEqual(gm.run_measurement(argv_for(man, pin, out, extra)), 0)
        return out

    def windows_table(self, out):
        _, rows = read_csv(out / "csv" / "ledger_windows.csv")
        return {r["cid"]: r for r in rows}

    # ---- interlock and gates -----------------------------------------------------------------
    def test_admission_interlock_refuses_without_granted_block(self):
        """7: the script "refuses to produce E1 tables unless the input manifest it reads carries an
        separate admission record with status: granted, the QA-certifying QMS number and date of
        the operator's source directive"; nothing is written, not even the output directory."""
        files = {rec_name(): [session_start(WTS - 300)] + window_rows(WTS, CID, [])}
        bad_blocks = [
            NOT_GRANTED,
            None,
            dict(GRANTED, status="GRANTED"),
            dict(GRANTED, qms=0), dict(GRANTED, qms="84"), dict(GRANTED, qms=True), dict(GRANTED, qms=None),
            dict(GRANTED, operator_directive_date="2026/10/05"), dict(GRANTED, operator_directive_date=None),
            dict(GRANTED, report_sha256="ab" * 31), dict(GRANTED, report_sha256="zz" * 32), dict(GRANTED, report_sha256=None),
        ]
        for i, adm in enumerate(bad_blocks):
            arch, pin, man = self.build(files, admission=adm, sub=f"case{i}")
            out = self.root / f"out{i}"
            with self.assertRaises(gm.Refused, msg=f"admission {adm!r} must be refused") as cm:
                gm.run_measurement(argv_for(man, pin, out))
            self.assertIn("admission", str(cm.exception))
            self.assertFalse(out.exists(), "the output directory must not be created on refusal")
            self.assertEqual(gm.main(argv_for(man, pin, out)), 2)
            self.assertFalse(out.exists())
        # the block missing altogether is reported as a missing manifest key
        arch, pin, man = self.build(files, drop=("admission",), sub="missing")
        with self.assertRaises(gm.Refused) as cm:
            gm.run_measurement(argv_for(man, pin, self.root / "outm"))
        self.assertIn("admission.status", str(cm.exception))
        # the identical archive with a granted block runs
        arch, pin, man = self.build(files, sub="good")
        self.run_ok(man, pin)
        self.assertTrue((self.out / "csv" / "e1_R_own.csv").exists())

    def test_manifest_missing_keys_named(self):
        """7: the manifest must name the archive location, bind the self-pin and enumerate the admitted
        files; a manifest lacking a required key is refused with the key named."""
        files = {rec_name(): [session_start(WTS - 300)] + window_rows(WTS, CID, [])}
        for i, key in enumerate(("sessions", "sha256sums.canonical_lf_sha256", "files[].sha256", "archive_path_resolved")):
            arch, pin, man = self.build(files, drop=(key,), sub=f"k{i}")
            with self.assertRaises(gm.Refused) as cm:
                gm.run_measurement(argv_for(man, pin, self.root / f"o{i}"))
            self.assertIn(key.replace("files[].", "files[0]."), str(cm.exception))
            self.assertFalse((self.root / f"o{i}").exists())

    def test_source_pin_refusals(self):
        """7: "inputs read only from a directory whose SHA256SUMS self-pin equals the configured
        frozen-archive pin ... a directory failing the pin is refused"; --archive-pin must equal the
        manifest's self-pin AND the recomputed pin; every listed file is rehashed."""
        files = {rec_name(): [session_start(WTS - 300)] + window_rows(WTS, CID, [])}
        arch, pin, man = self.build(files)
        with self.assertRaises(gm.Refused) as cm:          # CLI pin != manifest pin
            gm.run_measurement(argv_for(man, "0" * 64, self.out))
        self.assertIn("self-pin", str(cm.exception))
        self.assertFalse(self.out.exists())
        # manifest and CLI agree on a pin the archive does not have
        _, _, digests = build_archive(self.root / "alt", files) if (self.root / "alt").mkdir() is None else (None, None, None)
        man2 = build_manifest(self.root, arch, "1" * 64, digests, path_name="manifest2.json")
        with self.assertRaises(gm.Refused) as cm:
            gm.run_measurement(argv_for(man2, "1" * 64, self.out))
        self.assertIn("mismatch", str(cm.exception))
        # tampered file bytes: self-pin still matches, the per-file rehash refuses
        (self.root / "t").mkdir()
        arch3, pin3, dig3 = build_archive(self.root / "t", files, tamper_after=rec_name())
        man3 = build_manifest(self.root / "t", arch3, pin3, dig3)
        with self.assertRaises(gm.Refused) as cm:
            gm.run_measurement(argv_for(man3, pin3, self.out))
        self.assertIn("hash mismatch", str(cm.exception))
        # manifest hash of an admitted file disagreeing with the archive's SHA256SUMS
        bad = dict(dig3)
        man4 = build_manifest(self.root, arch, pin, {rec_name(): "2" * 64}, path_name="manifest4.json")
        with self.assertRaises(gm.Refused) as cm:
            gm.run_measurement(argv_for(man4, pin, self.out))
        self.assertIn("manifest sha256", str(cm.exception))
        self.assertFalse(self.out.exists())
        del bad
        # Restore the separately bound approval after the deliberate manifest4 corruption.
        man = build_manifest(self.root, arch, pin, {rec_name(): hashlib.sha256((arch/rec_name()).read_bytes()).hexdigest()})
        # a pre-existing --out-dir is refused; a --days value without a file is refused
        self.out.mkdir()
        with self.assertRaises(gm.Refused):
            gm.run_measurement(argv_for(man, pin, self.out))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [])
        with self.assertRaises(gm.Refused) as cm:
            gm.run_measurement(argv_for(man, pin, self.root / "o2", ["--days", "20260918"]))
        self.assertIn("20260918", str(cm.exception))
        # a sidecar / excluded file in the manifest is not an admitted input
        files2 = dict(files, **{"venue_trades_20260917.jsonl.gz": [{"event": "trade"}]})
        arch5, pin5, man5 = self.build(files2, sub="s", classes={"venue_trades_20260917.jsonl.gz": "sidecar"})
        man5_obj = json.loads(man5.read_bytes())
        for f in man5_obj["files"]:
            if f["class"] == "sidecar":
                f["session_id"], f["date"] = None, "20260917"
        man5.write_bytes(json.dumps(man5_obj, indent=1).encode())
        ap = man5.parent/'admission.json'
        approval = json.loads(ap.read_text())
        approval['input_manifest_sha256'] = hashlib.sha256(man5.read_bytes()).hexdigest()
        ap.write_text(json.dumps(approval), encoding='utf-8', newline='\n')
        out5 = self.run_ok(man5, pin5, self.root / "o5")
        log = json.loads((out5 / "run_log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["files_processed"], [rec_name()])

    # ---- notification-level exclusions ---------------------------------------------------------
    def test_outside_nominal_pre_window_reference_and_ts_missing(self):
        """4.3: origin outside [window_ts, end_ts) on the rule's clock -> outside_nominal; a reference
        before window_ts "may serve as a baseline only if [it passes] the 2 s freshness cap; [it is]
        flagged pre_window_reference".  4.2 binding: an unorderable origin stamp excludes the
        notification under that rule (ts_missing) "and [it is] still reported under the other"."""
        # books every second at half-second offsets (..., WTS-0.5, WTS+0.5, ...): the trade at WTS+0.2
        # has its latest book at WTS-0.5, i.e. before window_ts and 0.7 s fresh
        trades = [
            trade(WTS - 1.0, (WTS - 1.0) * 1000, tx=tx_hash(1)),                 # prefetch: outside on both clocks
            trade(WTS + 0.2, (WTS + 0.2) * 1000, tx=tx_hash(2)),                 # inside; baseline at WTS - 0.5 is pre-window
            trade(WTS + 900.0, (WTS + 899.9) * 1000, tx=tx_hash(3)),             # R: at end_ts -> outside; V: inside
            trade(WTS + 10.5, (WTS + 10.4) * 1000, tx=tx_hash(4), row_overrides={"t": None}),       # R: ts_missing
            trade(WTS + 11.5, (WTS + 11.4) * 1000, tx=tx_hash(5), row_overrides={"exch": "x"}),     # V: ts_missing
        ]
        files = {rec_name(): [session_start(WTS - 300)] + window_rows(WTS, CID, trades, start=-120.5)}
        _, pin, man = self.build(files)
        out = self.run_ok(man, pin)
        _, exR = read_csv(out / "csv" / "excl_R_own.csv")
        _, exV = read_csv(out / "csv" / "excl_V_own.csv")
        tot = lambda rows, col, **flt: sum(int(r[col]) for r in rows if r["horizon_type"] == "clock" and r["horizon"] == "1"
                                           and all(r[k] == v for k, v in flt.items()))
        self.assertEqual(tot(exR, "n_notifications_archive"), 5)
        self.assertEqual(tot(exV, "n_notifications_archive"), 5)
        self.assertEqual(tot(exR, "n_outside_nominal"), 2)
        self.assertEqual(tot(exV, "n_outside_nominal"), 1)
        self.assertEqual(tot(exR, "n_ts_missing"), 1)
        self.assertEqual(tot(exV, "n_ts_missing"), 1)
        self.assertEqual(tot(exR, "n_eligible"), 2)
        self.assertEqual(tot(exV, "n_eligible"), 3)
        self.assertEqual(tot(exR, "n_pre_window_reference"), 1)
        self.assertEqual(tot(exV, "n_pre_window_reference"), 1)
        # the notification with t = None is eligible under V and measured there (rev defined at h = 1),
        # as is the pre-window-referenced one; the trade 0.1 s before end_ts has h = 1 beyond the window
        self.assertEqual(tot(exV, "n_rev_defined", tte_band="[480,900]"), 2)
        self.assertEqual(tot(exV, "h_undefined_beyond_window", tte_band="[0,180)"), 1)
        # excluded notifications are not banded by era/band in the R table when the origin is unorderable
        self.assertEqual(tot(exR, "n_notifications_archive", era="undefined"), 1)

    def test_cutover_window_excluded(self):
        """4.3: "The window containing 2026-09-16 10:40:27Z is excluded (cutover)." """
        cut = gm.CONTRACT["cutover_receipt_s"]
        w_cut = (cut // 900) * 900
        w_next = w_cut + 900
        files = {rec_name(day="20260916"): [session_start(cut)]
                 + window_rows(w_cut, cid_of(1), [trade(w_cut + 500.5, (w_cut + 500.4) * 1000, cid=cid_of(1), wts=w_cut)])
                 + window_rows(w_next, cid_of(2), [trade(w_next + 500.5, (w_next + 500.4) * 1000, cid=cid_of(2), wts=w_next)])}
        _, pin, man = self.build(files)
        out = self.run_ok(man, pin)
        wt = self.windows_table(out)
        self.assertEqual((wt[cid_of(1)]["cutover"], wt[cid_of(2)]["cutover"]), ("1", "0"))
        self.assertEqual((wt[cid_of(1)]["n_eligible_R"], wt[cid_of(2)]["n_eligible_R"]), ("0", "1"))
        self.assertEqual(wt[cid_of(1)]["excluded_window"], "1")

    def test_observation_silence_clock_order_not_file_order(self):
        """4.3 (Binding QMS #84): silence is evaluated "in receipt-time order (ties by source
        sequence, never file order)" over [window_ts, end_ts), edges included: rows written in file
        order 0, 59, 1, 62 are 1, 58 and 3 s apart in clock order (no breach); a 61 s gap, a 61 s
        leading edge, and a leg without any genuine row each exclude the window, listed with the leg
        and the longest gap."""
        def leg_rows(wts, cid, leg, offsets):
            q = (0.50, 0.52) if leg == "UP" else (0.48, 0.50)
            return [book(wts + o, q[0], q[1], (wts + o) * 1000, cid, wts, leg) for o in offsets]
        # window A: UP in file order 0, 59, 1, 62 then every 30 s; DN every 30 s -> no breach
        a = cid_of(1)
        rows = [session_start(WTS - 300), feed_start(WTS - 120, a, WTS)]
        rows += leg_rows(WTS, a, "UP", [0, 59, 1, 62] + list(range(90, 900, 30)))
        rows += leg_rows(WTS, a, "DN", list(range(0, 900, 30)))
        rows.append(reap(WTS + 910, 0, a, WTS))
        # window B: UP has a 61 s gap (30 -> 91); DN fine
        b, wb = cid_of(2), WTS + 900
        rows += [feed_start(wb - 120, b, wb)]
        rows += leg_rows(wb, b, "UP", [0, 30, 91] + list(range(120, 900, 30)))
        rows += leg_rows(wb, b, "DN", list(range(0, 900, 30)))
        rows.append(reap(wb + 910, 0, b, wb))
        # window C: DN's first genuine row is 61 s after window_ts (a prefetch row at -5 does not count)
        c, wc = cid_of(3), WTS + 1800
        rows += [feed_start(wc - 120, c, wc)]
        rows += leg_rows(wc, c, "UP", list(range(0, 900, 30)))
        rows += leg_rows(wc, c, "DN", [-5] + list(range(61, 900, 30)))
        rows.append(reap(wc + 910, 0, c, wc))
        # window D: UP has no genuine row at all (only keepalives); DN fine
        d, wd = cid_of(4), WTS + 2700
        rows += [feed_start(wd - 120, d, wd)]
        rows += [book(wd + o, 0.5, 0.52, None, d, wd, "UP", k=1) for o in range(0, 900, 30)]
        rows += leg_rows(wd, d, "DN", list(range(0, 900, 30)))
        rows.append(reap(wd + 910, 0, d, wd))
        # window E: trailing edge: last UP row at 839 -> end_ts - 839 = 61 s
        e, we = cid_of(5), WTS + 3600
        rows += [feed_start(we - 120, e, we)]
        rows += leg_rows(we, e, "UP", list(range(0, 810, 30)) + [839])
        rows += leg_rows(we, e, "DN", list(range(0, 900, 30)) + [899])
        rows.append(reap(we + 910, 0, e, we))
        rows.append(session_stop(we + 1300))
        _, pin, man = self.build({rec_name(): rows})
        out = self.run_ok(man, pin)
        wt = self.windows_table(out)
        self.assertEqual(wt[a]["observation_silence"], "0")
        self.assertEqual(wt[a]["UP_longest_gap_s"], "58")
        self.assertEqual((wt[b]["observation_silence"], wt[b]["silence_legs"], wt[b]["UP_longest_gap_s"]), ("1", "UP", "61"))
        self.assertEqual((wt[c]["observation_silence"], wt[c]["silence_legs"], wt[c]["DN_first_gap_s"]), ("1", "DN", "61"))
        self.assertEqual((wt[d]["observation_silence"], wt[d]["silence_legs"], wt[d]["UP_rows_in_interval"]), ("1", "UP", "0"))
        self.assertEqual((wt[e]["observation_silence"], wt[e]["silence_legs"], wt[e]["UP_trailing_gap_s"]), ("1", "UP", "61"))
        _, sess = read_csv(out / "csv" / "ledger_sessions.csv")
        self.assertGreater(int(sess[0]["t_backsteps"]), 0, "the file-order backsteps are a separate diagnostic count")

    def test_session_rotation_versus_actual_restart(self):
        """4.3: "a window is boundary-affected iff any of its nominal interval, on receipt time, lies
        outside a single session's [first_row_t, last_row_t], or its observations are split across
        sessions, or its required reap is missing, duplicated or unreconciled ... Prefetched windows
        and daily file rotation do not define this; the measured ledger does." """
        w = D18 - 900                                       # 23:45 window straddling midnight
        tr = [trade(w + 500.5, (w + 500.4) * 1000, cid=cid_of(1), wts=w, tx=tx_hash(1)),
              trade(w + 890.5, (w + 890.4) * 1000, cid=cid_of(1), wts=w, tx=tx_hash(2))]
        all_rows = [feed_start(w - 120, cid_of(1), w)] + dense_books(w, cid_of(1)) + tr
        before = [r for r in all_rows if r["t"] < D18]
        after = [r for r in all_rows if r["t"] >= D18] + [reap(w + 910, 2, cid_of(1), w)]
        # (a) daily rotation inside ONE session: the window is intact
        files = {rec_name(day="20260917"): [session_start(WTS - 300)] + before,
                 rec_name(day="20260918"): after + [session_stop(D18 + 1200)]}
        _, pin, man = self.build(files, sub="rot")
        out = self.run_ok(man, pin, self.root / "out_rot")
        wt = self.windows_table(out)
        self.assertEqual((wt[cid_of(1)]["session_boundary"], wt[cid_of(1)]["n_sessions"], wt[cid_of(1)]["reap_reconciled"]),
                         ("0", "1", "1"))
        self.assertEqual(wt[cid_of(1)]["n_eligible_R"], "2")
        # (b) an actual restart at 23:55, inside the window: observations split across sessions -> excluded
        cut = D18 - 300
        sid2 = str(cut + 5)
        before2 = [r for r in all_rows if r["t"] < cut]
        after2 = [r for r in all_rows if r["t"] >= cut] + [reap(w + 910, 1, cid_of(1), w)]
        files = {rec_name(day="20260917"): [session_start(WTS - 300)] + before2 + [session_stop(cut - 0.5)],
                 f"recorder_{sid2}_20260917.jsonl.gz": [session_start(cut + 5, sid=sid2)] + after2 + [session_stop(D18 + 1200)]}
        _, pin, man = self.build(files, sub="restart")
        out = self.run_ok(man, pin, self.root / "out_restart")
        wt = self.windows_table(out)
        self.assertEqual(wt[cid_of(1)]["session_boundary"], "1")
        self.assertIn("observations_split_across_sessions", wt[cid_of(1)]["session_boundary_reasons"])
        self.assertEqual(wt[cid_of(1)]["n_eligible_R"], "0")
        _, sess = read_csv(out / "csv" / "ledger_sessions.csv")
        self.assertEqual([s["session_id"] for s in sess], [SID, sid2])
        # (c) the 2026-09-23 06:15 case: observations to the nominal end, session stops before the reap -> excluded
        w3 = WTS + 1800
        rows = [session_start(WTS - 300), feed_start(w3 - 120, cid_of(3), w3)] + dense_books(w3, cid_of(3)) \
            + [trade(w3 + 100.5, (w3 + 100.4) * 1000, cid=cid_of(3), wts=w3), session_stop(w3 + 902.0)]
        _, pin, man = self.build({rec_name(): rows}, sub="noreap")
        out = self.run_ok(man, pin, self.root / "out_noreap")
        wt = self.windows_table(out)
        self.assertEqual(wt[cid_of(3)]["session_boundary"], "1")
        self.assertEqual(wt[cid_of(3)]["session_boundary_reasons"], "reap_missing")
        # (d) a window whose nominal interval starts before the session's first row
        rows = [session_start(WTS + 30)] + [r for r in window_rows(WTS, cid_of(4), [trade(WTS + 500.5, (WTS + 500.4) * 1000, cid=cid_of(4))])
                                            if r["t"] >= WTS + 30]
        _, pin, man = self.build({rec_name(): rows}, sub="late")
        out = self.run_ok(man, pin, self.root / "out_late")
        wt = self.windows_table(out)
        self.assertIn("interval_outside_session_span", wt[cid_of(4)]["session_boundary_reasons"])

    def test_duplicate_observations_and_reap_counter_reconciliation(self):
        """4.3: a window whose "required reap is ... duplicated or unreconciled" is excluded; 7:
        "never deduplicate notifications by transaction hash" -- two identical notifications are two
        observations and the reap counter must account for both."""
        dup = [trade(WTS + 100.5, (WTS + 100.4) * 1000, tx=tx_hash(7)), trade(WTS + 100.6, (WTS + 100.4) * 1000, tx=tx_hash(7))]
        # (a) counter 2 == rows 2: reconciled; both notifications measured
        _, pin, man = self.build({rec_name(): [session_start(WTS - 300)] + window_rows(WTS, CID, dup)}, sub="a")
        wt = self.windows_table(self.run_ok(man, pin, self.root / "oa"))
        self.assertEqual((wt[CID]["reap_reconciled"], wt[CID]["n_notifications"], wt[CID]["n_eligible_R"]), ("1", "2", "2"))
        # (b) counter says 1 (as if deduplicated): unreconciled -> excluded
        _, pin, man = self.build({rec_name(): [session_start(WTS - 300)] + window_rows(WTS, CID, dup, reap_logged=1)}, sub="b")
        wt = self.windows_table(self.run_ok(man, pin, self.root / "ob"))
        self.assertEqual((wt[CID]["reap_reconciled"], wt[CID]["session_boundary_reasons"], wt[CID]["n_eligible_R"]),
                         ("0", "reap_unreconciled", "0"))
        # (c) a duplicated reap
        rows = [session_start(WTS - 300)] + window_rows(WTS, CID, dup) + [reap(WTS + 918, 2)]
        _, pin, man = self.build({rec_name(): rows}, sub="c")
        wt = self.windows_table(self.run_ok(man, pin, self.root / "oc"))
        self.assertEqual((wt[CID]["n_reaps"], wt[CID]["session_boundary_reasons"]), ("2", "reap_duplicated"))
        # (d) counters other than `logged` also reconcile: a PM_TRADE_REJECT row must be counted by the reap
        rej = {"t": WTS + 200.0, "src": "PM_TRADE_REJECT", "cid": CID, "why": "token", "raw": {"market": CID}}
        rows = [session_start(WTS - 300)] + window_rows(WTS, CID, dup, extra=[rej], with_reap=False) + [reap(WTS + 910, 2, rej_token=1)]
        _, pin, man = self.build({rec_name(): rows}, sub="d")
        wt = self.windows_table(self.run_ok(man, pin, self.root / "od"))
        self.assertEqual(wt[CID]["reap_reconciled"], "1")
        rows = [session_start(WTS - 300)] + window_rows(WTS, CID, dup, extra=[rej], with_reap=False) + [reap(WTS + 910, 2)]
        _, pin, man = self.build({rec_name(): rows}, sub="e")
        wt = self.windows_table(self.run_ok(man, pin, self.root / "oe"))
        self.assertEqual(wt[CID]["session_boundary_reasons"], "reap_unreconciled")

    # ---- strata, bases, weights --------------------------------------------------------------
    def test_unequal_window_weighting_and_common_bases(self):
        """4.5: window_equal "1 / (W * n_w)" versus pooled "1 / N" differ by construction; rule_common
        is "the intersection of R- and V-eligibility at the same horizon, banded on the R baseline for
        both rules" (spread stays the measurement rule's); horizon_common is "the intersection of
        eligibility across all seven declared horizons"."""
        rows = [session_start(WTS - 300)]
        slope = 1e-5
        # windows 0..3: one BUY/UP trade each on an upward-drifting book (rev(h) = +slope*h)
        for k in range(4):
            w = WTS + 900 * k
            rows += window_rows(w, cid_of(k), [trade(w + 200.5, (w + 200.48) * 1000, cid=cid_of(k), wts=w, tx=tx_hash(10 + k))],
                                slope=slope)
        # window 4: sixteen BUY/UP trades on a downward-drifting book (rev(h) = -slope*h)
        w4 = WTS + 3600
        t4 = [trade(w4 + 200.5 + 7 * i, (w4 + 200.48 + 7 * i) * 1000, cid=cid_of(4), wts=w4, tx=tx_hash(100 + i)) for i in range(16)]
        rows += window_rows(w4, cid_of(4), t4, slope=-slope)
        # window 5: rule_common / horizon_common counterexamples (flat book)
        w5 = WTS + 4500
        A = book(w5 + 200.0, 0.50, 0.52, (w5 + 200.0) * 1000, cid_of(5), w5)             # in the dense grid already
        B = book(w5 + 200.4, 0.62, 0.64, (w5 + 200.6) * 1000, cid_of(5), w5)             # received before, venue-stamped after
        t_rc = trade(w5 + 200.5, (w5 + 200.3) * 1000, cid=cid_of(5), wts=w5, tx=tx_hash(200))
        t_late = trade(w5 + 850.5, (w5 + 850.4) * 1000, cid=cid_of(5), wts=w5, tx=tx_hash(201))   # h=60/300 beyond_window
        # L: received before t_vonly but venue-stamped after it, and LOCKED: R selects it (baseline undefined,
        # ineligible_book) while V skips it and uses the valid book at 500.0 -> V-eligible, not in rule_common
        L = book(w5 + 500.4, 0.52, 0.52, (w5 + 500.6) * 1000, cid_of(5), w5)
        t_vonly = trade(w5 + 500.5, (w5 + 500.3) * 1000, cid=cid_of(5), wts=w5, tx=tx_hash(202))
        rows += window_rows(w5, cid_of(5), [t_rc, t_late, t_vonly], extra=[B, L])
        rows.append(session_stop(w5 + 1300))
        del A
        _, pin, man = self.build({rec_name(): rows})
        out = self.run_ok(man, pin)
        own = e1_index(out / "csv" / "e1_R_own.csv")
        c_we = cell(own, "R", "clock", 1, "BUY", "UP", "[0.40,0.60)", "[480,900]", "pre_0920", "own", "window_equal")
        c_po = cell(own, "R", "clock", 1, "BUY", "UP", "[0.40,0.60)", "[480,900]", "pre_0920", "own", "pooled")
        self.assertEqual((c_we["cell_status"], c_we["n_notifications"], c_we["n_windows"]), ("ok", "20", "5"))
        self.assertAlmostEqual(float(c_we["mean"]), (4 * slope - slope) / 5, places=12)         # +6e-6
        self.assertAlmostEqual(float(c_po["mean"]), (4 * slope - 16 * slope) / 20, places=12)   # -6e-6
        self.assertAlmostEqual(float(c_we["median"]), slope, places=12)
        self.assertAlmostEqual(float(c_po["median"]), -slope, places=12)
        self.assertAlmostEqual(float(c_we["share_positive"]), 0.8, places=12)
        self.assertAlmostEqual(float(c_po["share_positive"]), 0.2, places=12)
        self.assertAlmostEqual(float(c_we["mean_rev_over_spread"]), (4 * slope - slope) / 5 / 0.02, places=9)
        c10 = cell(own, "R", "clock", 10, "BUY", "UP", "[0.40,0.60)", "[480,900]", "pre_0920", "own", "pooled")
        self.assertAlmostEqual(float(c10["mean"]), 10 * (4 * slope - 16 * slope) / 20, places=11)
        # window 5, R/own: the inverted row B is R's baseline (mid 0.63 -> band [0.60,0.80)); V/own uses A (0.51)
        self.assertEqual(cell(own, "R", "clock", 1, "BUY", "UP", "[0.60,0.80)", "[480,900]", "pre_0920", "own", "pooled")["n_notifications"], "1")
        vown = e1_index(out / "csv" / "e1_V_own.csv")
        self.assertEqual(cell(vown, "V", "clock", 1, "BUY", "UP", "[0.60,0.80)", "[480,900]", "pre_0920", "own", "pooled")["n_notifications"], "0")
        self.assertEqual(cell(vown, "V", "clock", 1, "BUY", "UP", "[0.40,0.60)", "[480,900]", "pre_0920", "own", "pooled")["n_notifications"], "21",
                         "the 20 weighting trades plus t_rc, which V bands on A's mid 0.51")
        # V/rule_common: the same notification is banded on R's baseline ([0.60,0.80)) although V's revision is reported
        vrc = e1_index(out / "csv" / "e1_V_rule_common.csv")
        self.assertEqual(cell(vrc, "V", "clock", 1, "BUY", "UP", "[0.60,0.80)", "[480,900]", "pre_0920", "rule_common", "pooled")["n_notifications"], "1")
        _, exv = read_csv(out / "csv" / "excl_V_rule_common.csv")
        row = [r for r in exv if r["horizon_type"] == "clock" and r["horizon"] == "1" and r["price_band"] == "[0.60,0.80)"
               and r["side"] == "BUY" and r["leg"] == "UP" and r["tte_band"] == "[480,900]" and r["era"] == "pre_0920"][0]
        self.assertEqual((row["n_inversion_present"], row["n_in_cell"]), ("1", "1"))
        # t_vonly: V/own holds it in [0.40,0.60) x [180,480); V/rule_common does not (R baseline undefined ->
        # banded `undefined` on R, counted not_in_basis); R/own counts the ineligible_book rejection
        self.assertEqual(cell(vown, "V", "clock", 1, "BUY", "UP", "[0.40,0.60)", "[180,480)", "pre_0920", "own", "pooled")["n_notifications"], "1")
        row = [r for r in exv if r["horizon_type"] == "clock" and r["horizon"] == "1" and r["price_band"] == "undefined"
               and r["side"] == "BUY" and r["leg"] == "UP" and r["tte_band"] == "undefined" and r["era"] == "pre_0920"][0]
        self.assertEqual((row["n_rev_defined"], row["n_not_in_basis"], row["n_in_cell"]), ("1", "1", "0"))
        _, exr_own = read_csv(out / "csv" / "excl_R_own.csv")
        row = [r for r in exr_own if r["horizon_type"] == "clock" and r["horizon"] == "1" and r["price_band"] == "undefined"
               and r["side"] == "BUY" and r["leg"] == "UP" and r["tte_band"] == "undefined" and r["era"] == "pre_0920"][0]
        self.assertEqual((row["baseline_undefined_ineligible_book"], row["n_inversion_present"]), ("1", "1"))
        # horizon_common: the late trade (h = 60, 300 beyond_window) is in own at h = 1 but not in horizon_common
        rhc = e1_index(out / "csv" / "e1_R_horizon_common.csv")
        n_own = int(cell(own, "R", "clock", 1, "BUY", "UP", "[0.40,0.60)", "[0,180)", "pre_0920", "own", "pooled")["n_notifications"])
        n_hc = int(cell(rhc, "R", "clock", 1, "BUY", "UP", "[0.40,0.60)", "[0,180)", "pre_0920", "horizon_common", "pooled")["n_notifications"])
        self.assertEqual((n_own, n_hc), (1, 0))
        _, exr = read_csv(out / "csv" / "excl_R_own.csv")
        late = [r for r in exr if r["horizon_type"] == "clock" and r["horizon"] == "300" and r["tte_band"] == "[0,180)"
                and r["side"] == "BUY" and r["leg"] == "UP" and r["price_band"] == "[0.40,0.60)" and r["era"] == "pre_0920"][0]
        self.assertEqual(late["h_undefined_beyond_window"], "1")

    def test_counts_only_side_leg_and_undefined_strata(self):
        """4.3: strata are "Taker side (BUY/SELL) x leg (UP/DN)"; 4.4 signs; a SELL on DN uses the DN
        book and the SELL sign; a baseline-undefined notification is kept in the `undefined` price
        stratum with its TTE band."""
        w = WTS
        rows = [session_start(w - 300), feed_start(w - 120, CID, w)]
        rows += dense_books(w, CID, slope=0.0, dn=(0.48, 0.50))
        # after 300.5 s the DN book moves down by 0.02: a SELL on DN has rev = -1 * (0.47 - 0.49) = +0.02
        rows = [r for r in rows if not (r.get("src") == "PM_BOOK" and r["leg"] == "DN" and r["t"] >= w + 301)]
        rows += [book(w + s, 0.46, 0.48, (w + s) * 1000, CID, w, "DN") for s in range(301, 900)]
        rows += [trade(w + 300.5, (w + 300.4) * 1000, side="SELL", leg="DN", tx=tx_hash(1)),
                 trade(w + 300.6, (w + 300.4) * 1000, side="BUY", leg="DN", tx=tx_hash(2)),
                 # UP leg: the latest UP book before this trade is locked -> baseline undefined -> `undefined` stratum
                 book(w + 600.2, 0.52, 0.52, (w + 600.2) * 1000, CID, w, "UP"),
                 trade(w + 600.5, (w + 600.4) * 1000, side="BUY", leg="UP", tx=tx_hash(3)),
                 reap(w + 910, 3)]
        _, pin, man = self.build({rec_name(): rows})
        out = self.run_ok(man, pin)
        idx = e1_index(out / "csv" / "e1_R_own.csv")
        sell = cell(idx, "R", "clock", 1, "SELL", "DN", "[0.40,0.60)", "[480,900]", "pre_0920", "own", "pooled")
        buy = cell(idx, "R", "clock", 1, "BUY", "DN", "[0.40,0.60)", "[480,900]", "pre_0920", "own", "pooled")
        self.assertEqual((sell["n_notifications"], buy["n_notifications"]), ("1", "1"))
        self.assertEqual((sell["cell_status"], sell["mean"]), ("counts_only", ""), "n < 20: counts only")
        # Counts-only cells intentionally hide values; independent nonblank signs have their own fixture.
        _, exr = read_csv(out / "csv" / "excl_R_own.csv")
        undef = [r for r in exr if r["horizon"] == "1" and r["horizon_type"] == "clock" and r["price_band"] == "undefined"
                 and r["side"] == "BUY" and r["leg"] == "UP"]
        self.assertEqual(sum(int(r["n_notifications_archive"]) for r in undef), 1)
        self.assertEqual([r["tte_band"] for r in undef if r["n_notifications_archive"] == "1"], ["undefined"])
        self.assertEqual(sum(int(r["baseline_undefined_ineligible_book"]) for r in undef), 1)
    # ---- outputs -----------------------------------------------------------------------------
    def test_output_keys_unique_sorted_and_denominators_reconcile(self):
        """4.5: "rows are sorted by the full output key"; the key "is unique per table"; 4.3: per
        stratum the archive count, each flag, the excluded union and the eligible count are reported
        "so that denominators reconcile"."""
        rows = [session_start(WTS - 300)]
        for k in range(3):
            w = WTS + 900 * k
            tr = [trade(w + 100.5 + 50 * i, (w + 100.4 + 50 * i) * 1000, side="BUY" if i % 2 else "SELL",
                        leg="UP" if i % 3 else "DN", cid=cid_of(k), wts=w, tx=tx_hash(k * 100 + i)) for i in range(8)]
            tr.append(trade(w - 3.0, (w - 3.0) * 1000, cid=cid_of(k), wts=w, tx=tx_hash(k * 100 + 99)))    # outside_nominal
            rows += window_rows(w, cid_of(k), tr, slope=2e-6 * (k - 1))
        _, pin, man = self.build({rec_name(): rows})
        out = self.run_ok(man, pin)
        e1_names = sorted(p.name for p in (out / "csv").glob("e1_*.csv"))
        self.assertEqual(e1_names, [f"e1_{r}_{b}.csv" for r in ("R", "V") for b in ("horizon_common", "own", "rule_common")])
        for name in e1_names:
            header, table = read_csv(out / "csv" / name)
            self.assertEqual(header, list(gm.E1_COLUMNS))
            keys = [tuple(r[c] for c in KEY) for r in table]
            self.assertEqual(len(keys), len(set(keys)), f"{name}: duplicate key")
            # Literal section 4 vocabularies, independent of production ranks/selectors.
            vocab = [
                ["R", "V"], ["clock", "event"], None, ["BUY", "SELL"], ["UP", "DN"],
                ["[0.00,0.05)", "[0.05,0.20)", "[0.20,0.40)", "[0.40,0.60)",
                 "[0.60,0.80)", "[0.80,0.95)", "[0.95,1.00]", "undefined"],
                ["[0,180)", "[180,480)", "[480,900]", "undefined"],
                ["pre_0920", "from_0920"], ["own", "rule_common", "horizon_common"],
                ["window_equal", "pooled"],
                ["n_notifications", "n_windows", "mean", "q25", "median", "q75", "share_positive", "mean_rev_over_spread"],
            ]
            ranks = [tuple(int(k[i]) if v is None else v.index(k[i]) for i,v in enumerate(vocab)) for k in keys]
            self.assertEqual(ranks, sorted(ranks), f"{name}: not sorted by the full output key")
            self.assertEqual(len(table), 7 * 2 * 2 * 8 * 4 * 2 * 2 * 8, f"{name}: the full declared grid is written")
            self.assertTrue(all(r["cell_status"] in ("ok", "counts_only", "empty") for r in table))
            for r in table:
                if r["cell_status"] == "empty":
                    self.assertEqual(r["value"], "0" if r["statistic"].startswith("n_") else "")
            rule, basis = name[3:-4].split("_", 1)
            idx = {tuple(r[c] for c in KEY): r["value"] for r in table}
            _, excl = read_csv(out / "csv" / f"excl_{rule}_{basis}.csv")
            ekeys = [tuple(r[c] for c in gm.LEDGER_KEY) for r in excl]
            self.assertEqual(len(ekeys), len(set(ekeys)))
            for r in excl:
                n = lambda c: int(r[c])
                self.assertEqual(n("n_notifications_archive"), n("n_excluded_union") + n("n_eligible"), r)
                self.assertEqual(n("n_eligible"), n("n_baseline_undefined") + n("n_baseline_defined"), r)
                self.assertEqual(n("n_baseline_undefined"), sum(n(f"baseline_undefined_{x}") for x in gm.BASELINE_REASONS), r)
                self.assertEqual(n("n_baseline_defined"), n("n_h_undefined") + n("n_rev_defined"), r)
                self.assertEqual(n("n_h_undefined"), sum(n(f"h_undefined_{x}") for x in gm.HORIZON_REASONS), r)
                self.assertEqual(n("n_rev_defined"), n("n_not_in_basis") + n("n_in_cell"), r)
                self.assertLessEqual(n("n_outside_nominal") + n("n_ts_missing") + n("n_session_boundary") + n("n_cutover")
                                     + n("n_observation_silence"), 5 * n("n_notifications_archive"))
                k = tuple(r[c] for c in gm.LEDGER_KEY)
                self.assertEqual(idx[(*k, "pooled", "n_notifications")], r["n_in_cell"], "cell count == ledger in-cell")
        _, exr = read_csv(out / "csv" / "excl_R_own.csv")
        self.assertEqual(sum(int(r["n_notifications_archive"]) for r in exr if r["horizon_type"] == "clock" and r["horizon"] == "1"), 27)
        self.assertEqual(sum(int(r["n_outside_nominal"]) for r in exr if r["horizon_type"] == "clock" and r["horizon"] == "1"), 3)

    def test_outputs_byte_identical_lf_and_manifest_copied(self):
        """7: "two runs must produce byte-identical outputs/csv/* and input_manifest.json"; 4.5: files
        are UTF-8, LF, no BOM; run_log.json is outside the byte-identity gate."""
        rows = [session_start(WTS - 300)]
        for k in range(2):
            w = WTS + 900 * k
            rows += window_rows(w, cid_of(k), [trade(w + 100.5 + 9 * i, (w + 100.4 + 9 * i) * 1000, cid=cid_of(k), wts=w,
                                                     tx=tx_hash(k * 50 + i)) for i in range(5)], slope=1e-6)
        _, pin, man = self.build({rec_name(): rows})
        out_a = self.run_ok(man, pin, self.root / "a")
        time.sleep(0.01)
        out_b = self.run_ok(man, pin, self.root / "b")
        names = sorted(p.relative_to(out_a) for p in out_a.rglob("*") if p.is_file())
        self.assertIn(Path("csv") / "e1_V_rule_common.csv", names)
        self.assertIn(Path("csv") / "ledger_windows.csv", names)
        self.assertIn(Path("csv") / "ledger_sessions.csv", names)
        self.assertIn(Path("input_manifest.json"), names)
        self.assertIn(Path("run_log.json"), names)
        for rel in names:
            a, b = (out_a / rel).read_bytes(), (out_b / rel).read_bytes()
            if rel.name == "run_log.json":
                continue
            self.assertEqual(a, b, f"{rel} differs between runs")
            self.assertNotIn(b"\r", a, f"{rel} must use LF line endings")
            self.assertFalse(a.startswith(b"\xef\xbb\xbf"), f"{rel} must not carry a BOM")
            a.decode("utf-8")
        self.assertEqual((out_a / "input_manifest.json").read_bytes(), man.read_bytes(), "byte-identical copy of the manifest")
        log = json.loads((out_a / "run_log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["admission"]["status"], "granted")
        self.assertEqual(log["n_windows"], 2)
        self.assertEqual(log["contract"]["freshness_cap_s"], 2.0)

    def test_days_subset_and_window_finalisation_across_files(self):
        """7: the --days subset selects admitted files by their file-name date; a window whose rows
        continue into the next daily file of the same session is finalised only after that file."""
        w = D18 - 900
        tr = [trade(w + 895.5, (w + 895.4) * 1000, cid=cid_of(1), wts=w, tx=tx_hash(1))]
        all_rows = [feed_start(w - 120, cid_of(1), w)] + dense_books(w, cid_of(1)) + tr
        before = [r for r in all_rows if r["t"] < D18]
        after = [r for r in all_rows if r["t"] >= D18] + [reap(w + 910, 1, cid_of(1), w)]
        d18_window = window_rows(D18, cid_of(2), [trade(D18 + 100.5, (D18 + 100.4) * 1000, cid=cid_of(2), wts=D18, tx=tx_hash(2))])
        files = {rec_name(day="20260917"): [session_start(WTS - 300)] + before,
                 rec_name(day="20260918"): after + d18_window + [session_stop(D18 + 2000)]}
        _, pin, man = self.build(files)
        out = self.run_ok(man, pin)
        wt = self.windows_table(out)
        self.assertEqual(wt[cid_of(1)]["n_eligible_R"], "1", "the trade at 23:59:55.5 has its h=1 book in the next file")
        self.assertEqual(wt[cid_of(2)]["n_eligible_R"], "1")
        out2 = self.run_ok(man, pin, self.root / "o2", ["--days", "20260918"])
        wt2 = self.windows_table(out2)
        self.assertEqual(wt2[cid_of(1)]["excluded_window"], "1", "reap-only context is represented but excluded (no PM observations)")
        self.assertEqual(wt2[cid_of(2)]["n_eligible_R"], "1")
        log = json.loads((out2 / "run_log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["days_processed"], ["20260918"])

    def test_synthetic_throughput_one_window_20k_books_1k_trades(self):
        """Streaming design check: one window with ~20k genuine books and 1k trades completes (no time
        bound asserted); the rate is printed to stderr for the run-time estimate."""
        w = WTS
        rows = [session_start(w - 300), feed_start(w - 120, CID, w)]
        rows += dense_books(w, CID, slope=1e-6, step=0.09)                          # ~11.3k rows per leg
        tr = [trade(w + 5.5 + 0.88 * i, (w + 5.48 + 0.88 * i) * 1000, side="BUY" if i % 2 else "SELL",
                    leg="UP" if i % 3 else "DN", tx=tx_hash(i)) for i in range(1000)]
        rows += tr + [reap(w + 910, 1000), session_stop(w + 1300)]
        _, pin, man = self.build({rec_name(): rows})
        t0 = time.perf_counter()
        out = self.run_ok(man, pin)
        elapsed = time.perf_counter() - t0
        log = json.loads((out / "run_log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["n_notifications"], 1000)
        self.assertGreater(log["lines_processed"], 20000)
        wt = self.windows_table(out)
        self.assertEqual(wt[CID]["n_eligible_R"], "1000")
        print(f"\n[throughput] {log['lines_processed']} lines in {elapsed:.2f} s = {log['lines_processed'] / elapsed:.0f} lines/s "
              f"(engine-only {log['lines_per_second']:.0f} lines/s incl. table writing)", file=sys.stderr)


class WeightingAtScaleTests(unittest.TestCase):
    """4.5 weights at scale (QMS #85): "implementations must not overflow on unequal window sizes ...
    means use normalized weights, and the quantile comparison stays exact."  All inputs synthetic."""

    @staticmethod
    def triangle(n_windows=750, rev=0.01, spread_of=lambda k: 0.02):
        """Window k (k = 1..n_windows) holds k notifications, each with revision `rev` and spread
        spread_of(k): 750 windows give 750 * 751 / 2 = 281,625 notifications."""
        values, spreads, wins = [], [], []
        for k in range(1, n_windows + 1):
            values += [rev] * k
            spreads += [spread_of(k)] * k
            wins += [k] * k
        return values, spreads, wins

    def test_750_unequal_windows_do_not_overflow(self):
        """QMS #85 counterexample: 750 windows holding 1, 2, ..., 750 notifications (281,625 in all),
        every rev 0.01, every spread 0.02.  The exact window_equal weights 1 / (750 * n_w) are carried
        as integers over L = lcm(1..750), a 1077-bit integer beyond float range; the unrepaired
        weighted_mean multiplied those integers by floats and raised "OverflowError: int too large to
        convert to float".  A constant cell has every location statistic equal to the constant: mean,
        q25, median, q75 = 0.01; share_positive = 1; mean_rev_over_spread = 0.01 / 0.02 = 0.5 -- under
        both weightings, through cell_statistics."""
        values, spreads, wins = self.triangle()
        self.assertEqual(len(values), 281625)
        weights, total = gm.window_equal_weights(wins)
        self.assertGreater(total.bit_length(), 1024, "the integer total is beyond float range")
        for k in (1, 2, 375, 749, 750):                                   # still exact: 1 / (W * n_w)
            self.assertEqual(Fraction(weights[wins.index(k)], total), Fraction(1, 750 * k))
        for weighting in ("window_equal", "pooled"):
            stats, status = gm.cell_statistics(values, spreads, wins, weighting)
            self.assertEqual((status, stats["n_notifications"], stats["n_windows"]), ("ok", 281625, 750))
            self.assertAlmostEqual(stats["mean"], 0.01, places=15)
            self.assertEqual((stats["q25"], stats["median"], stats["q75"]), (0.01, 0.01, 0.01))
            self.assertEqual(stats["share_positive"], 1.0)
            self.assertAlmostEqual(stats["mean_rev_over_spread"], 0.5, places=15)
            self.assertEqual([gm.fmt_value(stats[s]) for s in ("mean", "q25", "median", "q75", "share_positive",
                                                               "mean_rev_over_spread")],
                             ["0.01", "0.01", "0.01", "0.01", "1", "0.5"])

    def test_hand_computed_unequal_cell_window_equal_versus_pooled(self):
        """Hand-computed, every number dyadic so that window_equal results are exact floats.
        W = 8 windows, N = 23 (not counts_only: N >= 20, W >= 5); spread 0.25 everywhere.
          window A (n = 16): eight -0.25 and eight 0.0
          windows B..H (n = 1 each): 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875
        window_equal: each A notification 1 / (8 * 16) = 1/128, each of B..H 1 / (8 * 1) = 1/8.
          cumulative: -0.25 -> 8/128 = 1/16; 0.0 -> 1/8; 0.125 -> 1/4; 0.25 -> 3/8; 0.375 -> 1/2;
                      0.5 -> 5/8; 0.625 -> 3/4; 0.75 -> 7/8; 0.875 -> 1
          q25 = 0.125, median = 0.375, q75 = 0.625 (each lands EXACTLY on its boundary, >= q)
          mean = (1/8) * mean_A + (1/8) * (0.125 + ... + 0.875) = (1/8)(-0.125) + (1/8)(3.5) = 0.421875
          share_positive = 7/8 (A holds no positive; zeros are not positive)
          mean_rev_over_spread = mean / 0.25 = 1.6875
        pooled: each 1/23.
          cumulative: -0.25 -> 8/23; 0.0 -> 16/23; 0.125 -> 17/23; 0.25 -> 18/23; ...
          q25 = -0.25 (8/23 >= 1/4), median = 0.0 (8/23 < 1/2 <= 16/23), q75 = 0.25 (17/23 < 3/4 <= 18/23)
          mean = (8 * -0.25 + 3.5) / 23 = 1.5 / 23 = 3/46; share_positive = 7/23;
          mean_rev_over_spread = (8 * -1 + 14) / 23 = 6/23"""
        singles = [0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875]
        values = singles + [-0.25] * 8 + [0.0] * 8
        wins = ["B", "C", "D", "E", "F", "G", "H"] + ["A"] * 16
        spreads = [0.25] * 23
        we, st_we = gm.cell_statistics(values, spreads, wins, "window_equal")
        po, st_po = gm.cell_statistics(values, spreads, wins, "pooled")
        self.assertEqual((st_we, st_po, we["n_windows"], we["n_notifications"]), ("ok", "ok", 8, 23))
        self.assertEqual((we["mean"], we["q25"], we["median"], we["q75"], we["share_positive"], we["mean_rev_over_spread"]),
                         (0.421875, 0.125, 0.375, 0.625, 0.875, 1.6875))
        self.assertEqual((po["mean"], po["q25"], po["median"], po["q75"], po["share_positive"], po["mean_rev_over_spread"]),
                         (float(Fraction(3, 46)), -0.25, 0.0, 0.25, float(Fraction(7, 23)), float(Fraction(6, 23))))

    def test_quantile_exactly_at_a_cumulative_weight_boundary(self):
        """4.5: "Q(q) = the smallest observed value whose cumulative normalized weight is >= q".
        (i) Two windows, sizes 3 and 1: y = {1.0, 2.0, 3.0} weighted 1/(2*3) = 1/6 each, x = {4.0}
        weighted 1/(2*1) = 1/2.  Cumulative: 1.0 -> 1/6, 2.0 -> 1/3, 3.0 -> 1/2, 4.0 -> 1.  Q(1/2) = 3.0
        (exactly 1/2 >= 1/2), not 4.0; Q(1/3) = 2.0; an epsilon above 1/2 gives 4.0.  Mirrored with x
        smallest (x = {0.5}): cumulative 0.5 -> 1/2 exactly, so Q(1/2) = 0.5.
        (ii) A cell-sized case (W = 5, N = 20) where naive float accumulation of the normalized weights
        falls BELOW the boundary: sizes 1, 3, 4, 4, 8 with values 1..20 in window order.  After 6.0 the
        cumulative is 1/5 + 3/15 + 2/20 = 1/2 exactly, but 1/5 + 1/15 + 1/15 + 1/15 + 1/20 + 1/20 in
        floats is 0.49999999999999994, which would push the median to 7.0.  Exact: median = 6.0.
        q25: 1/5 < 1/4 <= 1/5 + 1/15 -> 2.0.  q75: after 11.0 the cumulative is 3/5 + 3/20 = 3/4
        exactly -> 11.0.  mean = (1/5)(1 + 3 + 6.5 + 10.5 + 16.5) = 7.5 (per-window means).
        pooled: q25 = 5.0, median = 10.0, q75 = 15.0, mean = 10.5."""
        wins = ["y", "y", "x", "y"]
        weights, total = gm.window_equal_weights(wins)
        self.assertEqual([Fraction(w, total) for w in weights], [Fraction(1, 6), Fraction(1, 6), Fraction(1, 2), Fraction(1, 6)])
        values = [3.0, 1.0, 4.0, 2.0]
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(1, 2)), 3.0)
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(1, 3)), 2.0)
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(1, 6)), 1.0)
        self.assertEqual(gm.weighted_quantile(values, weights, total, Fraction(1, 2) + Fraction(1, 10 ** 30)), 4.0)
        mirrored = [3.0, 1.0, 0.5, 2.0]
        self.assertEqual(gm.weighted_quantile(mirrored, weights, total, Fraction(1, 2)), 0.5)
        self.assertEqual(gm.weighted_quantile(mirrored, weights, total, Fraction(1, 2) + Fraction(1, 10 ** 30)), 1.0)
        sizes = [1, 3, 4, 4, 8]
        wins = [k for k, n in enumerate(sizes) for _ in range(n)]
        values = [float(v) for v in range(1, 21)]
        naive = 0.0
        for k in wins[:6]:
            naive += 1.0 / (5 * sizes[k])
        self.assertLess(naive, 0.5, "the counterexample is live: a float cumulative misses the boundary")
        we, status = gm.cell_statistics(values, [1.0] * 20, wins, "window_equal")
        self.assertEqual(status, "ok")
        self.assertEqual((we["q25"], we["median"], we["q75"]), (2.0, 6.0, 11.0))
        self.assertAlmostEqual(we["mean"], 7.5, places=14)
        po, _ = gm.cell_statistics(values, [1.0] * 20, wins, "pooled")
        self.assertEqual((po["q25"], po["median"], po["q75"], po["mean"]), (5.0, 10.0, 15.0, 10.5))

    def test_mean_rev_over_spread_on_unequal_windows(self):
        """4.5: "mean_rev_over_spread = weighted mean of rev_i / spread_i (a mean of ratios ...)".
        (i) Hand-computed, dyadic: W = 8, N = 23.  Window A (n = 16): eight rev 0.25 / spread 0.5
        (ratio 0.5) and eight rev -0.25 / spread 0.125 (ratio -2); windows B..H (n = 1): rev 0.125 /
        spread 0.25 (ratio 0.5).  window_equal = (1/8) * mean_A + (7/8) * 0.5 with
        mean_A = (8 * 0.5 + 8 * -2) / 16 = -0.75, so (1/8)(-0.75) + 0.4375 = 0.34375; pooled =
        (8 * 0.5 + 8 * -2 + 7 * 0.5) / 23 = -8.5 / 23 = -17/46.  The ratio of means would differ:
        window_equal mean rev = (1/8) * 0 + (7/8) * 0.125 = 0.109375 and mean spread =
        (1/8) * 0.3125 + (7/8) * 0.25 = 0.2578125, ratio 0.4242... != 0.34375.
        (ii) The 750-window triangle with rev 0.01 everywhere and spread 0.02 in odd windows (ratio 0.5),
        0.01 in even windows (ratio 1.0): window_equal = (375 * 0.5 + 375 * 1.0) / 750 = 0.75; pooled =
        (0.5 * 375^2 + 1.0 * 375 * 376) / 281,625 = 211,312.5 / 281,625 = 1127/1502.  Unrepaired, the
        window_equal call overflowed exactly as the mean did."""
        values = [0.25] * 8 + [-0.25] * 8 + [0.125] * 7
        spreads = [0.5] * 8 + [0.125] * 8 + [0.25] * 7
        wins = ["A"] * 16 + ["B", "C", "D", "E", "F", "G", "H"]
        we, _ = gm.cell_statistics(values, spreads, wins, "window_equal")
        po, _ = gm.cell_statistics(values, spreads, wins, "pooled")
        self.assertEqual(we["mean_rev_over_spread"], 0.34375)
        self.assertEqual(po["mean_rev_over_spread"], float(Fraction(-17, 46)))
        self.assertEqual(we["mean"], 0.109375)
        self.assertNotAlmostEqual(we["mean_rev_over_spread"], we["mean"] / 0.2578125, places=3)
        values, spreads, wins = self.triangle(spread_of=lambda k: 0.02 if k % 2 else 0.01)
        weights, total = gm.window_equal_weights(wins)
        self.assertAlmostEqual(gm.mean_rev_over_spread(values, spreads, weights, total), 0.75, places=14)
        pw, pt = gm.pooled_weights(len(values))
        self.assertAlmostEqual(gm.mean_rev_over_spread(values, spreads, pw, pt), 1127 / 1502, places=14)
        we, status = gm.cell_statistics(values, spreads, wins, "window_equal")
        self.assertEqual(status, "ok")
        self.assertAlmostEqual(we["mean_rev_over_spread"], 0.75, places=14)
        self.assertAlmostEqual(we["mean"], 0.01, places=15)



class ExactRevisionTests(unittest.TestCase):
    """QMS #91 B1: a revision between two quotes with the SAME midpoint is exactly zero.

    Real archive rows (recorder_1789555227_20260919.jsonl.gz, cid 0xe1bf0c08..., window_ts 1789779600):
    baseline bid 0.39 / ask 0.44 and 10-second endpoint bid 0.41 / ask 0.42.  Both midpoints are exactly
    0.415, so the SELL revision is exactly 0.  Binary floating point gives (0.39+0.44)/2 =
    0.41500000000000004 and a revision of +5.55e-17, which a strict `rev > 0` would count as positive
    (report section 4.5: zeros are not positive)."""

    BASE = {"bid": 0.39, "ask": 0.44}
    END = {"bid": 0.41, "ask": 0.42}

    def test_equal_midpoints_give_exact_zero_revision(self):
        r = gm.rev_from_rows("SELL", self.BASE, self.END)
        self.assertEqual(r, 0.0)
        self.assertFalse(r > 0)
        self.assertEqual(gm.rev_from_rows("BUY", self.BASE, self.END), 0.0)

    def test_float_path_shows_the_residue_the_exact_path_removes(self):
        # documents the defect: the float midpoint route produces a tiny positive SELL revision
        self.assertGreater(gm.rev("SELL", (0.39 + 0.44) / 2, (0.41 + 0.42) / 2), 0.0)

    def test_nonzero_revisions_keep_exact_sign_and_value(self):
        self.assertEqual(gm.rev_from_rows("BUY", {"bid": 0.50, "ask": 0.51}, {"bid": 0.51, "ask": 0.52}), 0.01)
        self.assertEqual(gm.rev_from_rows("SELL", {"bid": 0.50, "ask": 0.51}, {"bid": 0.51, "ask": 0.52}), -0.01)
        # sub-cent quotes exist in the capture (e.g. 0.991 / 0.999): half-tenth-cent moves are exact too
        self.assertEqual(gm.rev_from_rows("BUY", {"bid": 0.991, "ask": 0.999}, {"bid": 0.992, "ask": 0.999}), 0.0005)
        self.assertIsNone(gm.rev_from_rows("HOLD", self.BASE, self.END))

    def test_exact_spread(self):
        self.assertEqual(gm.spread_from_row(self.BASE), 0.05)          # float 0.44 - 0.39 = 0.04999999999999999
        self.assertEqual(gm.spread_from_row(self.END), 0.01)

    def test_zero_revision_is_not_positive_in_cell_statistics(self):
        """A cell of 4 windows x 5 notifications: per window one exact zero, two +0.01, two -0.01 ->
        share_positive = 2/5 = 0.4 exactly and median = 0 exactly (hand-computed)."""
        values, spreads, wins = [], [], []
        for w in range(4):
            for v in (gm.rev_from_rows("SELL", self.BASE, self.END), 0.01, 0.01, -0.01, -0.01):
                values.append(v); spreads.append(0.01); wins.append(w)
        st, status = gm.cell_statistics(values, spreads, wins, "window_equal")
        self.assertEqual(status, "counts_only")          # N=20 but W=4 < 5
        values += [0.0, 0.01, 0.01, -0.01, -0.01]; spreads += [0.01] * 5; wins += [4] * 5
        st, status = gm.cell_statistics(values, spreads, wins, "window_equal")
        self.assertEqual(status, "ok")
        self.assertEqual(st["share_positive"], 0.4)
        self.assertEqual(st["median"], 0.0)

if __name__ == "__main__":
    unittest.main()
