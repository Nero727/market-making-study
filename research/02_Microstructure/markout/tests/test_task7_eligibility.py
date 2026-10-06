"""Fixtures for task7_eligibility.py -- the shared, revision-free section-4 eligibility path.

Every test is a counterexample against a sentence of section 4 (or a QMS #85 ruling) of
TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md, named in its docstring, with expectations computed by
hand (never by calling the function under test).  Selector tests call the pure functions on
in-memory rows; stream tests write tiny synthetic recorder files (gzipped JSONL) into a temporary
directory.  No real data is read anywhere, no admission record or admission status is written, and
task7_gm_measurement.py is never imported.

Collected by ``python -m pytest -q`` from the repository root and runnable directly with
``python test_task7_eligibility.py`` (unittest).
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import tempfile
import time
import unittest

_CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "code")
for _sub in ("shared", "quality_check", "measurement", "presentation"):   # folder layout 2026-10-06
    sys.path.insert(0, os.path.join(_CODE, _sub))
import task7_eligibility as el  # noqa: E402

WTS = 1789603200                      # 2026-09-17 00:00:00Z, a multiple of 900
END = WTS + 900
SID_A = "1789555227"
SID_B = "1790145009"
CID = "0x" + "ab" * 32
TOK_UP = "62547196275576141189837569025050708285795892038003779754138664561255477827018"
TOK_DN = "11111111111111111111111111111111111111111111111111111111111111111111111111111"
ARGS = {"span_min": 15, "also_m5": False, "linger_s": 10.0, "prefetch_lead_s": 120.0, "discovery_poll_s": 8.0}
_ABSENT = object()


# --------------------------------------------------------------------------
# in-memory rows for the pure selectors
# --------------------------------------------------------------------------
def bk(t, bid=0.40, ask=0.42, exch=_ABSENT, k=_ABSENT, sid=None):
    """A bare book row; venue stamp = 1000 * receipt stamp unless given."""
    row = {"t": t, "exch": (t * 1000 if exch is _ABSENT else exch), "bid": bid, "ask": ask}
    if k is not _ABSENT:
        row["k"] = k
    if sid is not None:
        row["sid"] = sid
    return row


def obR(rows):
    return el.ordered_books(rows, "R")


def obV(rows):
    return el.ordered_books(rows, "V")


# --------------------------------------------------------------------------
# synthetic recorder files
# --------------------------------------------------------------------------
def cid_of(k):
    return "0x" + f"{k:064x}"


def ms(wts, x):
    """Venue milliseconds of the instant wts + x seconds (exact for x in quarter seconds)."""
    return wts * 1000 + int(round(x * 1000))


def session_start(t, sid):
    return {"t": t, "ev": "session_start", "schema_version": 3, "session_id": sid, "args": dict(ARGS)}


def session_stop(t, sid):
    return {"t": t, "ev": "session_stop", "session_id": sid}


def feed_start(t, cid, wts, end_ts=None, span=15, slug=None):
    return {"t": t, "ev": "feed_start", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid,
            "slug": slug if slug is not None else f"btc-updown-15m-{wts}", "window_ts": wts, "span": span,
            "end_ts": float(wts + 900) if end_ts is None else end_ts, "connected": True,
            "tokens_up_dn": [TOK_UP, TOK_DN]}


def pm_book(t, bid, ask, exch, cid, wts, leg, k=_ABSENT, span=15, slug=None):
    row = {"t": t, "m": 0, "src": "PM_BOOK", "cid": cid,
           "slug": slug if slug is not None else f"btc-updown-15m-{wts}", "wts": wts, "span": span, "leg": leg,
           "exch": exch, "bid": bid, "ask": ask, "bid_sz": 1.0, "ask_sz": 1.0, "bids": [], "asks": []}
    if k is not _ABSENT:
        row["k"] = k
    return row


def pm_trade(t, exch, cid, wts, n, leg="UP", side="BUY", inv=None, span=15, slug=None):
    row = {"t": t, "m": 0, "src": "PM_TRADE", "cid": cid,
           "slug": slug if slug is not None else f"btc-updown-15m-{wts}", "wts": wts, "span": span, "leg": leg,
           "tok": TOK_UP if leg == "UP" else TOK_DN, "exch": exch, "side": side, "px": 0.5, "sz": 10.0,
           "fee_bps": 0.0, "tx": "0x" + f"{n:064x}", "raw": {"market": cid}}
    if inv is not None:
        row["inv"] = inv
    return row


def counters(logged, rej_token=0, rej_field=0, no_txhash=0, inv_field=0):
    return {"logged": logged, "rej_token": rej_token, "rej_field": rej_field, "no_txhash": no_txhash,
            "inv_field": inv_field}


def reap(t, cid, wts, ctr):
    return {"t": t, "ev": "window_reap", "feed": f"PM:btc-updown-15m-{wts}", "cid": cid, "events": 1,
            "reconnects": 0, "trades": ctr}


def dense(wts, cid, start=-120, stop=900, up_from=None, skip_up=(), skip_dn=(), crossed_up=(), t_offset=0.0,
          span=15, slug=None):
    """Genuine books every 1 s on both legs for s in [start, stop): receipt t = wts + s + t_offset, venue
    stamp = 1000 * t; UP 0.50/0.52 (crossed 0.53/0.52 at crossed_up), DN 0.48/0.50."""
    rows = []
    for s in range(start, stop):
        x = s + t_offset
        t = float(wts) + x
        exch = ms(wts, x)
        if (up_from is None or s >= up_from) and s not in skip_up:
            bid, ask = (0.53, 0.52) if s in crossed_up else (0.50, 0.52)
            rows.append(pm_book(t, bid, ask, exch, cid, wts, "UP", span=span, slug=slug))
        if s not in skip_dn:
            rows.append(pm_book(t, 0.48, 0.50, exch, cid, wts, "DN", span=span, slug=slug))
    return rows


def by_time(rows):
    """File order = receipt order (stable for equal stamps)."""
    return sorted(rows, key=lambda r: r["t"])


def write_file(d, sid, day, rows):
    name = f"recorder_{sid}_{day}.jsonl.gz"
    path = os.path.join(d, name)
    with gzip.open(path, "wb") as fh:
        for r in rows:
            line = r if isinstance(r, (bytes, bytearray)) else json.dumps(r, separators=(",", ":")).encode()
            fh.write(line + b"\n")
    return el.InputFile(path, name, sid)


def line_of(rows, obj):
    """1-based line number of the row object `obj` in `rows`."""
    return next(i for i, r in enumerate(rows) if r is obj) + 1


def run(files, session_files=None):
    idx = el.index_last_rows(files, session_files)
    wins = list(el.iter_complete_windows(files, idx))
    evs = {w.cid: el.evaluate_window(w, idx.ledger) for w in wins}
    return idx, {w.cid: w for w in wins}, evs


def nt_at(ev, t):
    return next(n for n in ev["notifications"] if n["rules"]["R"]["origin"] == t)


def one_window(d, ctr=_ABSENT, n_reaps=1, extra=(), trade_xs=(300.25,), sid=SID_A, start_t=WTS - 200.0,
               dense_start=-120, with_feed=True, feed_t=WTS - 121.0):
    """One discovered window in one session file: feed_start, dense books, trades, reaps, lifecycle."""
    body = ([feed_start(feed_t, CID, WTS)] if with_feed else []) + dense(WTS, CID, start=dense_start)
    body += [pm_trade(WTS + x, ms(WTS, x), CID, WTS, n=i + 1) for i, x in enumerate(trade_xs)]
    body += list(extra)
    c = counters(len(trade_xs)) if ctr is _ABSENT else ctr
    body += [reap(WTS + 910.0 + 0.5 * j, CID, WTS, c) for j in range(n_reaps)]
    rows = [session_start(start_t, sid)] + by_time(body) + [session_stop(WTS + 920.0, sid)]
    return write_file(d, sid, "20260917", rows)


# ==========================================================================
# CONTRACT and the revision-free boundary
# ==========================================================================
class TestContract(unittest.TestCase):
    def test_declared_constants_pinned_by_hand(self):
        """Section 4 constants as the report states them (one CONTRACT block, section 7)."""
        c = el.CONTRACT
        self.assertEqual(c["freshness_cap_s"], 2.0)
        self.assertEqual(c["clock_horizons_s"], (1, 10, 60, 300))
        self.assertEqual(c["event_horizons_k"], (1, 5, 20))
        self.assertEqual(c["path_gap_s"], 2.0)
        self.assertEqual(c["observation_silence_s"], 60.0)
        self.assertEqual((c["era_split_receipt_s"], c["era_split_venue_ms"]), (1789862400, 1789862400000))
        self.assertEqual(c["cutover_receipt_s"], 1789555227)
        self.assertEqual(c["endpoint_reason_precedence"]["baseline"], ("no_row", "ineligible_book", "freshness"))
        self.assertEqual(c["endpoint_reason_precedence"]["clock"],
                         ("beyond_window", "no_row", "ineligible_book", "freshness", "path_gap"))
        self.assertEqual(c["endpoint_reason_precedence"]["event"],
                         ("no_row", "beyond_window", "ineligible_book", "path_gap"))
        self.assertEqual(c["reap_counter_keys"], ("logged", "rej_token", "rej_field", "no_txhash", "inv_field"))
        self.assertEqual(c["exclusion_flags_qms85"][-1], "identity_conflict")

    def test_module_is_revision_free(self):
        """Section 7: the shared path "contains no revision, weighting or statistic code"."""
        for name in ("rev", "sign_of", "cell_statistics", "weighted_mean", "weighted_quantile",
                     "window_equal_weights", "pooled_weights", "share_positive", "mean_rev_over_spread"):
            self.assertFalse(hasattr(el, name), name)
        with open(el.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("import task7_gm_measurement", src)
        self.assertNotIn("import task7_quality_report", src)


# ==========================================================================
# section 4.1 -- book eligibility and keepalives (A14)
# ==========================================================================
class TestBookEligibility(unittest.TestCase):
    def test_binding_qms84_counterexamples(self):
        """4.1 Binding: eligible iff bid, ask finite, numeric, non-boolean and 0 <= bid < ask <= 1."""
        self.assertTrue(el.book_eligible({"bid": 0.0, "ask": 1.0}))        # both closed edges
        for row in ({"bid": 0.5, "ask": 0.5},                               # locked
                    {"bid": 0.6, "ask": 0.5},                               # crossed
                    {"bid": False, "ask": 0.6},                             # False == 0 would pass if allowed
                    {"bid": 0.4, "ask": True},                              # True == 1 would pass if allowed
                    {"bid": float("nan"), "ask": 0.6},
                    {"bid": 0.4, "ask": float("inf")},
                    {"bid": -0.01, "ask": 0.5},
                    {"bid": 0.5, "ask": 1.01},
                    {"bid": None, "ask": 0.5},
                    {"ask": 0.5},
                    {"bid": "0.4", "ask": 0.5}):
            self.assertFalse(el.book_eligible(row), row)


class TestKeepaliveA14(unittest.TestCase):
    def test_classes(self):
        """A14: k exactly the int 1 is a keepalive; any other present k (true, 1.0, 0, null) is an anomaly."""
        self.assertEqual(el.keepalive_class({}), "genuine")
        self.assertEqual(el.keepalive_class({"k": 1}), "keepalive")
        for k in (True, 1.0, 0, None, "1"):
            self.assertEqual(el.keepalive_class({"k": k}), "keepalive_anomaly", k)
        self.assertFalse(el.is_genuine({"k": True}))
        self.assertFalse(el.is_keepalive({"k": True}))

    def test_ordered_books_counts(self):
        """A14 + 4.2 binding: keepalive, anomaly and unorderable rows are each counted, none ranked."""
        rows = [bk(1.0), bk(2.0, k=1), bk(3.0, k=True), {"t": None, "exch": 4000, "bid": 0.4, "ask": 0.42}]
        ob = obR(rows)
        self.assertEqual((ob.n_genuine, ob.n_keepalive, ob.n_keepalive_anomaly, ob.n_unorderable, len(ob)),
                         (2, 1, 1, 1, 1))
        self.assertEqual(obV(rows).n_unorderable, 0)       # orderable on the venue clock (exch 4000)
        self.assertEqual(len(obV(rows)), 2)

    def test_anomaly_never_selected_or_hiding(self):
        """A14: a k=true row is kept out of the genuine observations: it neither refreshes nor hides."""
        good, odd = bk(9.0, 0.40, 0.42), bk(9.5, 0.60, 0.50, k=True)     # the anomaly row is crossed
        base = el.select_baseline(obR([good, odd]), 10.0, "R")
        self.assertTrue(base.defined)
        self.assertIs(base.row, good)
        self.assertAlmostEqual(base.mid, 0.41)
        # counterexample: the same row without its marker is genuine, is selected and rejects the baseline
        plain = el.select_baseline(obR([good, bk(9.5, 0.60, 0.50)]), 10.0, "R")
        self.assertEqual((plain.defined, plain.reason), (False, "ineligible_book"))


# ==========================================================================
# section 4.2 -- endpoints (A1, A3)
# ==========================================================================
class TestBaselineA1(unittest.TestCase):
    def test_tied_book_does_not_hide_older_one(self):
        """A1: books at 9.5 and 10, notification at 10 -> the 9.5 book; the tie is counted (ts_tie)."""
        b95, b10 = bk(9.5, 0.40, 0.42), bk(10.0, 0.50, 0.52)
        base = el.select_baseline(obR([b95, b10]), 10.0, "R")
        self.assertTrue(base.defined)
        self.assertIs(base.row, b95)
        self.assertEqual(base.stamp, 9.5)
        self.assertAlmostEqual(base.mid, 0.41)
        self.assertAlmostEqual(base.spread, 0.02)
        self.assertEqual(base.flags["ts_tie"], 1)
        vb = el.select_baseline(obV([b95, b10]), 10000.0, "V")              # same on the venue clock
        self.assertIs(vb.row, b95)
        self.assertEqual(vb.flags["ts_tie"], 1)
        two = el.select_baseline(obR([b95, b10, bk(10.0, 0.30, 0.32)]), 10.0, "R")
        self.assertIs(two.row, b95)
        self.assertEqual(two.flags["ts_tie"], 2)

    def test_tied_invalid_book_neither_invalidates_nor_is_selected(self):
        """A1: an origin-tied row "never hides, replaces or invalidates a candidate"."""
        b95 = bk(9.5)
        base = el.select_baseline(obR([b95, bk(10.0, 0.60, 0.50)]), 10.0, "R")
        self.assertTrue(base.defined)
        self.assertIs(base.row, b95)

    def test_only_tied_row_is_no_row(self):
        """A1: the tied row is outside the candidate set: with no earlier row the reason is no_row."""
        base = el.select_baseline(obR([bk(10.0)]), 10.0, "R")
        self.assertEqual((base.defined, base.reason, base.flags["ts_tie"]), (False, "no_row", 1))

    def test_no_step_back_past_invalid_candidate(self):
        """4.1: "If it is ineligible ... the search does not step back to an older valid book." """
        base = el.select_baseline(obR([bk(9.0), bk(9.8, 0.60, 0.50), bk(10.0)]), 10.0, "R")
        self.assertEqual((base.defined, base.reason, base.flags["ts_tie"]), (False, "ineligible_book", 1))

    def test_freshness_inclusive_and_precedence(self):
        """4.1 freshness cap 2 s (inclusive); A3 precedence ineligible_book before freshness."""
        self.assertTrue(el.select_baseline(obR([bk(8.0)]), 10.0, "R").defined)        # exactly 2.0 s
        stale = el.select_baseline(obR([bk(7.5)]), 10.0, "R")                          # 2.5 s
        self.assertEqual((stale.defined, stale.reason), (False, "freshness"))
        both = el.select_baseline(obR([bk(7.5, 0.60, 0.50)]), 10.0, "R")
        self.assertEqual(both.reason, "ineligible_book")
        self.assertTrue(both.flags["freshness"])                                       # secondary check kept

    def test_pre_window_and_retrospective_flags(self):
        """4.3 pre_window_reference; 4.1 V retrospective = reference received after the notification."""
        base = el.select_baseline(obR([bk(9.5)]), 10.0, "R", window_start=9.6)
        self.assertTrue(base.flags["pre_window_reference"])
        late_received = bk(12.0, exch=9500.0)
        v = el.select_baseline(obV([late_received]), 10000.0, "V", receipt_origin=11.0)
        self.assertIs(v.row, late_received)
        self.assertTrue(v.flags["retrospective"])
        early = el.select_baseline(obV([bk(10.5, exch=9500.0)]), 10000.0, "V", receipt_origin=11.0)
        self.assertFalse(early.flags["retrospective"])


class TestClockHorizonA1(unittest.TestCase):
    def test_tie_at_origin_never_selected(self):
        """A1: "For clock horizons, the candidate interval is origin < stamp <= target." """
        only_tie = el.select_clock_horizon(obR([bk(10.0)]), 10.0, 1, "R", 1000.0)
        self.assertEqual((only_tie.defined, only_tie.reason, only_tie.flags["ts_tie"]), (False, "no_row", 1))
        b105 = bk(10.5, 0.50, 0.52)
        ep = el.select_clock_horizon(obR([bk(10.0), b105]), 10.0, 1, "R", 1000.0)
        self.assertTrue(ep.defined)
        self.assertIs(ep.row, b105)
        self.assertAlmostEqual(ep.mid, 0.51)
        self.assertEqual(ep.flags["ts_tie"], 1)

    def test_precedence(self):
        """A3 clock precedence: beyond_window, no_row, ineligible_book, freshness, path_gap."""
        self.assertEqual(el.select_clock_horizon(obR([]), 10.0, 1, "R", 11.0).reason, "beyond_window")
        self.assertEqual(el.select_clock_horizon(obR([]), 10.0, 1, "R", 11.5).reason, "no_row")
        self.assertEqual(el.select_clock_horizon(obR([bk(10.5, 0.6, 0.5)]), 10.0, 1, "R", 100.0).reason,
                         "ineligible_book")
        # rows every 0.5 s from 10.5 to 17.5; h = 10 -> target 20: latest 17.5 is 2.5 s old (freshness),
        # and the tail 17.5 -> 20 is also a path gap; the primary reason is freshness
        rows = [bk(10.5 + 0.5 * i) for i in range(15)]
        ep = el.select_clock_horizon(obR(rows), 10.0, 10, "R", 100.0)
        self.assertEqual(ep.reason, "freshness")
        self.assertTrue(ep.flags["path_gap"])
        # rows 10.5, 11.0, then 14.0 .. 20.0: the endpoint (20.0) is fresh but 11 -> 14 is a 3 s gap
        rows = [bk(10.5), bk(11.0)] + [bk(14.0 + 0.5 * i) for i in range(13)]
        self.assertEqual(el.select_clock_horizon(obR(rows), 10.0, 10, "R", 100.0).reason, "path_gap")

    def test_venue_clock_milliseconds(self):
        """4.2: under V "target_ms = origin_ms + 1000*h"."""
        ep = el.select_clock_horizon(obV([bk(10.5)]), 10000.0, 1, "V", 1000000.0)
        self.assertTrue(ep.defined)
        self.assertEqual((ep.stamp, ep.flags["target"]), (10500.0, 11000.0))


class TestEventHorizon(unittest.TestCase):
    def test_ranks_strictly_after_origin(self):
        """4.2 / A1: rank 1 = first genuine row strictly after the origin; the tie takes no rank."""
        b105 = bk(10.5)
        ep = el.select_event_horizon(obR([bk(10.0), b105, bk(11.0)]), 10.0, 1, "R", 100.0)
        self.assertIs(ep.row, b105)
        self.assertEqual(ep.flags["ts_tie"], 1)

    def test_invalid_kth_row_keeps_rank(self):
        """4.2: "An invalid k-th row makes that horizon undefined; it retains its rank"."""
        rows = [bk(10.5, 0.6, 0.5), bk(11.0), bk(11.5), bk(12.0), bk(12.5)]
        self.assertEqual(el.select_event_horizon(obR(rows), 10.0, 1, "R", 100.0).reason, "ineligible_book")
        k5 = el.select_event_horizon(obR(rows), 10.0, 5, "R", 100.0)
        self.assertIs(k5.row, rows[4])
        self.assertEqual(el.select_event_horizon(obR(rows), 10.0, 20, "R", 11.0).reason, "no_row")
        self.assertEqual(el.select_event_horizon(obR(rows), 10.0, 5, "R", 12.5).reason, "beyond_window")

    def test_no_freshness_cap_path_rule_governs(self):
        """4.2: "no freshness cap applies to an event horizon ... intervening silence is governed by the
        path rule"."""
        rows = [bk(10.5), bk(12.0), bk(13.5), bk(15.0)]                 # gaps 1.5 s, endpoint 5 s after origin
        self.assertTrue(el.select_event_horizon(obR(rows), 10.0, 4, "R", 100.0).defined)
        self.assertEqual(el.select_event_horizon(obR([bk(15.0)]), 10.0, 1, "R", 100.0).reason, "path_gap")


class TestPathGapBoundariesA6(unittest.TestCase):
    def setUp(self):
        # receipt 1..5 in session A, 6..10 in session B (venue = 1000 * receipt); 1 s apart, no time gap
        self.rows = [bk(float(i), sid=SID_A) for i in range(1, 6)] + [bk(float(i), sid=SID_B) for i in range(6, 11)]
        self.b = el.SessionBoundary(SID_A, SID_B, 5.2, 5.6, (0, 9), (1, 1))

    def test_lifecycle_transition_in_path_is_a_boundary(self):
        """A6: a session_stop -> session_start transition inside (origin, target] breaks the path."""
        self.assertFalse(el.path_gap(obR(self.rows), 4.5, 6.5, "R", ()))
        self.assertTrue(el.path_gap(obR(self.rows), 4.5, 6.5, "R", (self.b,)))
        self.assertTrue(el.path_gap(obV(self.rows), 4500.0, 6500.0, "V", (self.b,)))    # by membership

    def test_path_inside_one_session_is_not_broken(self):
        """A6: a boundary elsewhere does not touch a path entirely in the new session."""
        self.assertFalse(el.path_gap(obR(self.rows), 6.5, 8.5, "R", (self.b,), origin_sid=SID_B))
        self.assertFalse(el.path_gap(obV(self.rows), 6500.0, 8500.0, "V", (self.b,), origin_sid=SID_B))

    def test_origin_session_counts_as_member(self):
        """A6 membership: the notification's own session is a member of its path."""
        ob = obV(self.rows)
        self.assertFalse(el.path_gap(ob, 5500.0, 6500.0, "V", (self.b,)))             # path row 6000 is B only
        self.assertTrue(el.path_gap(ob, 5500.0, 6500.0, "V", (self.b,), origin_sid=SID_A))

    def test_ledger_exposes_only_stop_then_start(self):
        """A6: "The last observation of a session, the end of the selected input files ... are never
        boundaries"; a boundary needs the session_stop AND the next session's session_start."""
        led = el.SessionLedger()
        led.note_file(SID_A, "recorder_1789555227_20260917.jsonl.gz")
        led.note_lifecycle(SID_A, "session_start", 1.0, (0, 1), {"session_id": SID_A})
        led.note_lifecycle(SID_A, "session_stop", 9.0, (0, 50), {"session_id": SID_A})
        self.assertEqual(led.boundaries(), ())                       # no next session: no boundary
        led.note_file(SID_B, "recorder_1790145009_20260917.jsonl.gz")
        self.assertEqual(led.boundaries(), ())                       # B read but its start not seen
        led.note_lifecycle(SID_B, "session_start", 9.5, (1, 1), {"session_id": SID_B})
        self.assertEqual(led.boundaries(), (el.SessionBoundary(SID_A, SID_B, 9.0, 9.5, (0, 50), (1, 1)),))
        no_stop = el.SessionLedger()
        no_stop.note_lifecycle(SID_A, "session_start", 1.0, (0, 1), {})
        no_stop.note_lifecycle(SID_B, "session_start", 9.5, (1, 1), {})
        self.assertEqual(no_stop.boundaries(), ())                   # a stop is never inferred


class TestInversionPresent(unittest.TestCase):
    def test_clock_ordered_receipt_preceding_book(self):
        """4.2: set when the latest genuine receipt-preceding book's venue stamp is later than the trade's."""
        trade = {"t": 9.5, "exch": 9050.0}
        self.assertTrue(el.inversion_present(obR([bk(9.0, exch=9100.0)]), trade))
        # the book received exactly at 9.5 is not receipt-preceding (A1); the 9.0 book is, and is earlier
        self.assertFalse(el.inversion_present(obR([bk(9.0, exch=9000.0), bk(9.5, exch=9600.0)]), trade))
        # clock order, not file order: the file-later row received at 9.2 is the receipt-preceding one
        self.assertTrue(el.inversion_present(obR([bk(9.2, exch=9300.0), bk(9.0, exch=9000.0)]), trade))
        self.assertIsNone(el.inversion_present(obR([bk(9.0)]), {"t": 9.5, "exch": None}))
        self.assertIsNone(el.inversion_present(obR([]), trade))


# ==========================================================================
# section 4.3 -- era, bands, silence
# ==========================================================================
class TestEraAndBands(unittest.TestCase):
    def test_era_split_binding(self):
        """4.3 Binding: '<' 1789862400 s / 1789862400000 ms is pre_0920, '>=' is from_0920."""
        self.assertEqual(el.era_of(1789862399.999, "R"), "pre_0920")
        self.assertEqual(el.era_of(1789862400, "R"), "from_0920")
        self.assertEqual(el.era_of(1789862400.0, "R"), "from_0920")
        self.assertEqual(el.era_of(1789862399999, "V"), "pre_0920")
        self.assertEqual(el.era_of(1789862400000, "V"), "from_0920")

    def test_price_band_edges(self):
        """4.3 price bands [lo, hi) with the last closed at 1.00."""
        self.assertEqual(el.price_band(0.04999), "[0.00,0.05)")
        self.assertEqual(el.price_band(0.05), "[0.05,0.20)")
        self.assertEqual(el.price_band(0.94999), "[0.80,0.95)")
        self.assertEqual(el.price_band(0.95), "[0.95,1.00]")
        self.assertEqual(el.price_band(1.0), "[0.95,1.00]")
        for m in (1.0001, None, True, float("nan")):
            self.assertEqual(el.price_band(m), "undefined", m)

    def test_tte_band_edges(self):
        """4.3 TTE bands [0,180), [180,480), [480,900] by end_ts - origin on the rule's clock."""
        self.assertEqual(el.tte_band(1000, 820.0, "R"), "[180,480)")          # TTE 180
        self.assertEqual(el.tte_band(1000, 820.5, "R"), "[0,180)")            # TTE 179.5
        self.assertEqual(el.tte_band(1000, 520.0, "R"), "[480,900]")          # TTE 480
        self.assertEqual(el.tte_band(1000, 100.0, "R"), "[480,900]")          # TTE 900, closed
        self.assertEqual(el.tte_band(1000, 99.5, "R"), "undefined")           # TTE 900.5
        self.assertEqual(el.tte_band(1000, 820000.0, "V"), "[180,480)")       # 180 000 ms
        self.assertEqual(el.tte_band(1000, 820001.0, "V"), "[0,180)")         # 179 999 ms


class TestSilence(unittest.TestCase):
    def test_clock_order_not_file_order(self):
        """4.3: "any two rows consecutive in receipt-time order (ties by source sequence, never file
        order) are more than 60 s apart" -- file order 0, 59, 1, 62 has a 61 s step but no 61 s gap."""
        offsets = [0, 59, 1, 62] + list(range(110, 861, 50)) + [899]
        st = el.silence_stats(obR([bk(1000.0 + s) for s in offsets]), 1000.0, 1900.0)
        self.assertEqual(st["longest_gap_s"], 58.0)        # 1 -> 59 in clock order
        self.assertEqual(st["first_gap_s"], 0.0)
        self.assertEqual(st["trailing_gap_s"], 1.0)
        self.assertFalse(st["breach"])

    def test_edges_and_empty_leg(self):
        """4.3: first row later than window_ts + 60 s, or no genuine row at all, is a breach."""
        st = el.silence_stats(obR([bk(1061.0 + s) for s in range(0, 838, 30)]), 1000.0, 1900.0)
        self.assertEqual(st["first_gap_s"], 61.0)
        self.assertTrue(st["breach"])
        self.assertTrue(el.silence_stats(obR([]), 1000.0, 1900.0)["breach"])


# ==========================================================================
# strict lifecycle validators (A5, A12) and the nominal reap allowance
# ==========================================================================
class TestReapCounters(unittest.TestCase):
    def test_strict_domain(self):
        """A5: "booleans, strings, negatives and missing counters are invalid, not reconciled"."""
        self.assertEqual(el.reap_counter_problems(counters(3)), [])
        self.assertEqual(el.reap_counter_problems(counters(True)), ["logged"])
        self.assertEqual(el.reap_counter_problems(counters(3, rej_token=-1)), ["rej_token"])
        self.assertEqual(el.reap_counter_problems(counters(3, rej_field="0")), ["rej_field"])
        self.assertEqual(el.reap_counter_problems(counters(3.0)), ["logged"])
        missing = counters(3)
        del missing["inv_field"]
        self.assertEqual(el.reap_counter_problems(missing), ["inv_field"])
        self.assertEqual(el.reap_counter_problems(None), list(el.REAP_COUNTER_KEYS))

    def test_nominal_allowance_is_arithmetic_only(self):
        """Auditor QMS #85: the allowance end_ts + linger + discovery_poll + 0.25 s is a diagnostic."""
        self.assertEqual(el.reap_emission_allowance(1000.0, 10.0, 8.0), 1018.25)
        self.assertIsNone(el.reap_emission_allowance(1000.0, True, 8.0))
        self.assertIsNone(el.reap_emission_allowance(None, 10.0, 8.0))
        self.assertIsNone(el.reap_emission_allowance(1000.0, 10.0, float("nan")))


class TestWindowIdentityA12(unittest.TestCase):
    def fs(self, **kw):
        base = {"window_ts": WTS, "end_ts": float(END), "slug": f"btc-updown-15m-{WTS}", "span": 15,
                "tokens_up_dn": [TOK_UP, TOK_DN]}
        base.update(kw)
        return base

    def test_validated_identity(self):
        ident = el.validate_window_identity(CID, [self.fs(), self.fs()], [(WTS, 15, f"btc-updown-15m-{WTS}")])
        self.assertTrue(ident.valid)
        self.assertEqual((ident.window_ts, ident.end_ts, ident.end_ts_source, ident.span),
                         (WTS, 1789604100.0, "feed_start", 15))
        self.assertEqual(ident.tokens_up_dn, (TOK_UP, TOK_DN))

    def test_conflicting_repeated_metadata_never_resolved(self):
        """A12: conflicting repeated discovery metadata excludes; "never resolved by choosing one record"."""
        ident = el.validate_window_identity(CID, [self.fs(), self.fs(end_ts=float(END + 5))])
        self.assertFalse(ident.valid)
        self.assertIn("conflicting_end_ts", ident.reasons)
        self.assertIsNone(ident.end_ts)
        # the same number written as 1789604100 and 1789604100.0 is the same metadata, not a conflict
        self.assertTrue(el.validate_window_identity(CID, [self.fs(), self.fs(end_ts=END)]).valid)
        # a repeated record differing only in its token pair is a conflict too
        swapped = el.validate_window_identity(CID, [self.fs(), self.fs(tokens_up_dn=[TOK_DN, TOK_UP])])
        self.assertEqual(swapped.reasons, ("conflicting_tokens_up_dn",))

    def test_invalid_fields(self):
        """A12: an invalid identity excludes the window (bool span, string span, token pair, m15)."""
        self.assertIn("invalid_span", el.validate_window_identity(CID, [self.fs(span=True)]).reasons)
        self.assertIn("invalid_span", el.validate_window_identity(CID, [self.fs(span="15")]).reasons)
        self.assertIn("invalid_tokens_up_dn",
                      el.validate_window_identity(CID, [self.fs(tokens_up_dn=[TOK_UP, TOK_UP])]).reasons)
        m5 = el.validate_window_identity(CID, [self.fs(span=5, slug=f"btc-updown-5m-{WTS}",
                                                       end_ts=float(WTS + 300))])
        self.assertEqual(m5.reasons, ("span_not_m15", "slug_not_m15_of_window_ts"))
        self.assertEqual(el.validate_window_identity(CID, [self.fs(end_ts=float(END + 1))]).reasons,
                         ("end_ts_not_window_ts_plus_span",))
        other = el.validate_window_identity(CID, [self.fs()], [(END, 15, f"btc-updown-15m-{END}")])
        self.assertEqual(other.reasons, ("rows_conflict_with_discovery",))

    def test_fallback_only_from_validated_m15(self):
        """A12: "end_ts may fall back to window_ts + 60*span from the rows only when the identity is
        validated and unambiguously m15; otherwise the window is excluded"."""
        ok = el.validate_window_identity(CID, [], [(WTS, 15, f"btc-updown-15m-{WTS}")])
        self.assertEqual((ok.valid, ok.end_ts, ok.end_ts_source, ok.tokens_up_dn),
                         (True, 1789604100.0, "rows_fallback_m15", None))
        self.assertEqual(el.validate_window_identity(CID, [], [(WTS, 5, f"btc-updown-5m-{WTS}")]).reasons,
                         ("span_not_m15", "slug_not_m15_of_window_ts"))
        self.assertEqual(el.validate_window_identity(CID, [], [(WTS, True, f"btc-updown-15m-{WTS}")]).reasons,
                         ("invalid_span",))
        self.assertEqual(el.validate_window_identity(
            CID, [], [(WTS, 15, f"btc-updown-15m-{WTS}"), (END, 15, f"btc-updown-15m-{END}")]).reasons,
            ("conflicting_row_identity",))
        self.assertEqual(el.validate_window_identity(CID, [], []).reasons, ("no_identity_evidence",))


class TestFilesAndLines(unittest.TestCase):
    def test_contract_file_order(self):
        """4.2: "files are ordered chronologically by session id and then by the date in the file name"."""
        a1 = el.InputFile("x", "recorder_1789555227_20260918.jsonl.gz", SID_A)
        a0 = el.InputFile("x", "recorder_1789555227_20260917.jsonl.gz", SID_A)
        b0 = el.InputFile("x", "recorder_1790145009_20260916.jsonl.gz", SID_B)
        self.assertEqual(el.contract_file_order([b0, a1, a0]), [a0, a1, b0])
        with self.assertRaises(ValueError):
            el.require_contract_order([b0, a0])
        with self.assertRaises(ValueError):
            el.recorder_file_key(el.InputFile("x", "recorder_1789555227_20260917.jsonl.gz", SID_B))

    def test_line_cid_regex_and_parse_agree(self):
        """A13 index: the regex fast path and the parse path attribute rows identically."""
        line = json.dumps(pm_book(1.0, 0.4, 0.42, 1000, CID, WTS, "UP"), separators=(",", ":")).encode()
        self.assertEqual(el.line_cid(line), CID)
        rej = json.dumps({"t": 1.0, "src": "PM_TRADE_REJECT", "why": "token", "cid": None,
                          "raw": {"market": CID}}, separators=(",", ":")).encode()
        self.assertEqual(el.line_cid(rej), CID)                       # raw.market, through the parse path
        self.assertEqual(el.line_cid(b'{"t":1.0,"src":"PM_BOOK","cid":"0xcd","bi'), "0xcd")   # truncated line
        self.assertIsNone(el.line_cid(b'{"t":1.0,"src":"BIN","px":1.0}'))


# ==========================================================================
# stream tests: index pass + complete windows + evaluation
# ==========================================================================
class TestA6SessionBoundaryStream(unittest.TestCase):
    def test_last_book_is_not_a_boundary(self):
        """A6: notification at 898.25 s, valid book at 899 s, reap at 910 s, session_stop at 920 s: the V
        1-second horizon is DEFINED and no boundary is invented at the last book."""
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d, trade_xs=(898.25,))
            idx, wins, evs = run([f])
        self.assertEqual(idx.ledger.boundaries(), ())
        ev = evs[CID]
        nt = ev["notifications"][0]
        v1 = nt["rules"]["V"]["horizons"]["clock_1"]
        self.assertTrue(v1.defined)
        self.assertEqual(v1.stamp, float(ms(WTS, 899)))
        self.assertEqual(v1.row["leg"], "UP")
        r1 = nt["rules"]["R"]["horizons"]["clock_1"]
        self.assertTrue(r1.defined)
        self.assertEqual(r1.stamp, WTS + 899.0)
        self.assertFalse(ev["excluded"])
        # counterexample: projecting a stop onto the last book (899) would break the R 1-s path
        ob = el.ordered_books(wins[CID].books["UP"], "R")
        fake = el.SessionBoundary(SID_A, SID_B, WTS + 899.0, WTS + 899.5, None, None)
        self.assertTrue(el.path_gap(ob, WTS + 898.25, WTS + 899.25, "R", (fake,), origin_sid=SID_A))

    def test_input_exhaustion_is_not_session_termination(self):
        """A6: "exhausting the selected input is not session termination": the file ends at the last book
        (no reap, no stop); the path rule invents no boundary, so the endpoints stay defined.  At window
        level 4.3 still applies to the extrema of what was read: last_row_t = 899 s < end_ts = 900 s, so the
        nominal interval lies outside them, and the reap is missing."""
        with tempfile.TemporaryDirectory() as d:
            body = [feed_start(WTS - 121.0, CID, WTS)] + dense(WTS, CID) + [
                pm_trade(WTS + 898.25, ms(WTS, 898.25), CID, WTS, n=1)]
            f = write_file(d, SID_A, "20260917", [session_start(WTS - 200.0, SID_A)] + by_time(body))
            idx, _, evs = run([f])
        self.assertEqual(idx.ledger.boundaries(), ())
        ev = evs[CID]
        self.assertTrue(ev["notifications"][0]["rules"]["V"]["horizons"]["clock_1"].defined)
        self.assertEqual(ev["session_boundary_reasons"], ["interval_outside_session_span", "reap_missing"])
        self.assertEqual(ev["session_boundary_detail"]["session_extrema"]["last_row_t"], WTS + 899.0)

    def test_real_transition_inside_path_is_a_boundary(self):
        """A6: a session_stop (500.2 s) followed by the next session's session_start (500.8 s) inside a
        horizon path breaks it on both clocks, although no time gap exceeds 2 s; a path wholly inside the
        new session is untouched; the window is split across sessions (4.3)."""
        with tempfile.TemporaryDirectory() as d:
            body_a = [feed_start(WTS - 121.0, CID, WTS)] + dense(WTS, CID, stop=500) + [
                pm_trade(WTS + 495.25, ms(WTS, 495.25), CID, WTS, n=1)]
            rows_a = [session_start(WTS - 200.0, SID_A)] + by_time(body_a) + [session_stop(WTS + 500.2, SID_A)]
            body_b = [feed_start(WTS + 500.9, CID, WTS)] + dense(WTS, CID, start=500, t_offset=0.5) + [
                pm_trade(WTS + 600.25, ms(WTS, 600.25), CID, WTS, n=2), reap(WTS + 910.0, CID, WTS, counters(1))]
            rows_b = [session_start(WTS + 500.8, SID_B)] + by_time(body_b) + [session_stop(WTS + 920.0, SID_B)]
            fa = write_file(d, SID_A, "20260917", rows_a)
            fb = write_file(d, SID_B, "20260917", rows_b)
            idx, _, evs = run([fa, fb])
        b = idx.ledger.boundaries()
        self.assertEqual(len(b), 1)
        self.assertEqual((b[0].stop_sid, b[0].start_sid, b[0].stop_t, b[0].start_t),
                         (SID_A, SID_B, WTS + 500.2, WTS + 500.8))
        ev = evs[CID]
        in_a = nt_at(ev, WTS + 495.25)
        for r in ("R", "V"):
            ep = in_a["rules"][r]["horizons"]["clock_10"]
            self.assertEqual((ep.defined, ep.reason), (False, "path_gap"), r)
            self.assertTrue(in_a["rules"][r]["horizons"]["clock_1"].defined, r)     # 496.25 < stop
        in_b = nt_at(ev, WTS + 600.25)
        for r in ("R", "V"):
            self.assertTrue(in_b["rules"][r]["horizons"]["clock_10"].defined, r)
        self.assertEqual(ev["session_boundary_reasons"], ["observations_split_across_sessions"])
        self.assertTrue(ev["excluded"])


class TestA13CompleteWindows(unittest.TestCase):
    def build(self, d):
        """W1 (CID) books every 1 s, a notification at 500.0 s, reap at 910 s; W2 (next window) runs to
        1799 s, so both clocks pass end_ts + 302 s; then 20 W1 books are recorded LATE (receipt 1300 s)
        with venue stamps 499.025 .. 499.975 s, between the 499 s book and the notification's 500 s."""
        w2, cid2 = WTS + 900, cid_of(2)
        trade = pm_trade(WTS + 500.0, ms(WTS, 500.0), CID, WTS, n=1)
        body = ([feed_start(WTS - 121.0, CID, WTS)] + dense(WTS, CID) + [trade, reap(WTS + 910.0, CID, WTS, counters(1))]
                + [feed_start(w2 - 121.0, cid2, w2)] + dense(w2, cid2) + [reap(w2 + 910.0, cid2, w2, counters(0))])
        late = [pm_book(WTS + 1300.0 + 0.01 * i, 0.60, 0.62, ms(WTS, 499.025 + 0.05 * i), CID, WTS, "UP")
                for i in range(20)]
        rows = [session_start(WTS - 200.0, SID_A)] + by_time(body + late) + [session_stop(w2 + 920.0, SID_A)]
        return rows, late, write_file(d, SID_A, "20260917", rows)

    def test_late_books_are_part_of_the_window(self):
        """A13: "a window's endpoints and exclusions are computed only after every row of that window in
        the admitted input has been read"; the V baseline is the latest late book (venue 499.975 s)."""
        with tempfile.TemporaryDirectory() as d:
            rows, late, f = self.build(d)
            idx, wins, evs = run([f])
        last_late_line = line_of(rows, late[19])
        self.assertEqual(idx.last[CID], (0, max(line_of(rows, r) for r in late)))
        w = wins[CID]
        self.assertEqual(len(w.books["UP"]), 1020 + 20)
        nt = evs[CID]["notifications"][0]
        vb = nt["rules"]["V"]["baseline"]
        self.assertTrue(vb.defined)
        self.assertEqual(vb.row["id"], (0, last_late_line))
        self.assertEqual(vb.stamp, float(ms(WTS, 499.975)))
        self.assertAlmostEqual(vb.mid, 0.61)
        self.assertTrue(nt["rules"]["V"]["retrospective"])          # received after the notification
        rb = nt["rules"]["R"]["baseline"]                           # receipt clock: the 499 s book
        dense_499 = next(r for r in rows if r.get("src") == "PM_BOOK" and r["cid"] == CID and r["leg"] == "UP"
                         and r["t"] == WTS + 499.0)
        self.assertEqual(rb.row["id"], (0, line_of(rows, dense_499)))
        self.assertEqual(rb.flags["ts_tie"], 1)
        # counterexample: without the late rows the V baseline would be the 499 s book
        early = [r for r in w.books["UP"] if r["id"][1] not in {line_of(rows, x) for x in late}]
        vb_early = el.select_baseline(el.ordered_books(early, "V"), float(ms(WTS, 500.0)), "V")
        self.assertEqual(vb_early.row["id"], (0, line_of(rows, dense_499)))
        # late-row diagnostics: books and trades separately
        self.assertEqual(w.late["after_end_plus_margin"], {"books": 20, "trades": 0})
        self.assertEqual(w.late["after_reap"], {"books": 20, "trades": 0})
        self.assertEqual(w.late["after_stream_passed_end_plus_margin"], {"books": 20, "trades": 0})
        self.assertAlmostEqual(w.late["last_row_t_minus_end_ts"], 400.19, places=6)

    def test_later_row_refuses_instead_of_dropping(self):
        """A13: "or refuses the run when any later relevant row appears ... Silently dropping or merely
        counting late rows is not permitted." An index that ends W1 at its reap must raise."""
        with tempfile.TemporaryDirectory() as d:
            rows, late, f = self.build(d)
            idx = el.index_last_rows([f])
            reap_line = next(i for i, r in enumerate(rows, 1) if r.get("ev") == "window_reap" and r["cid"] == CID)
            idx.last[CID] = (0, reap_line)
            with self.assertRaises(el.IncompleteInput):
                list(el.iter_complete_windows([f], idx))

    def test_changed_input_refused(self):
        """A13: the stream pass refuses input that differs from the index pass."""
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d)
            idx = el.index_last_rows([f])
            with gzip.open(f.path, "ab") as fh:
                fh.write(b'{"t":1.0,"src":"BIN","px":1.0}\n')
            with self.assertRaises(el.IncompleteInput):
                list(el.iter_complete_windows([f], idx))


class TestA5A4Lifecycle(unittest.TestCase):
    def reasons(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d, **kw)
            _, _, evs = run([f])
        return evs[CID]

    def test_valid_reap_reconciles_including_reject_by_market(self):
        """A5: one session-scoped reap whose five counters equal the session's rows; a PM_TRADE_REJECT
        without cid is attributed by raw.market and counted in rej_token."""
        rej = {"t": WTS + 400.0, "src": "PM_TRADE_REJECT", "why": "token", "cid": None, "wts": WTS, "tok": "1",
               "raw": {"market": CID}}
        ev = self.reasons(ctr=counters(1, rej_token=1), extra=[rej])
        self.assertEqual(ev["session_boundary_reasons"], [])
        self.assertIs(ev["flags"]["session_boundary"], False)
        self.assertEqual(ev["session_boundary_detail"]["reap_rows"], counters(1, rej_token=1))

    def test_invalid_counters_are_unreconciled(self):
        """A5: "booleans, strings, negatives and missing counters are invalid, not reconciled"."""
        self.assertTrue(True == 1)                                   # noqa: E712 -- why a bool must be refused
        missing = counters(1)
        del missing["inv_field"]
        for ctr, bad in ((counters(True), ["logged"]), (counters(1, rej_token=-1), ["rej_token"]),
                         (counters(1, rej_field="0"), ["rej_field"]), (missing, ["inv_field"])):
            ev = self.reasons(ctr=ctr)
            self.assertEqual(ev["session_boundary_reasons"], ["reap_unreconciled"], ctr)
            self.assertEqual(ev["session_boundary_detail"]["reap_invalid_counters"], bad)
            self.assertTrue(ev["flags"]["session_boundary"])
            self.assertTrue(ev["excluded"])

    def test_mismatch_duplicate_missing(self):
        """4.3: "its required reap is missing, duplicated or unreconciled"."""
        ev = self.reasons(ctr=counters(2))
        self.assertEqual(ev["session_boundary_reasons"], ["reap_unreconciled"])
        self.assertEqual(ev["session_boundary_detail"]["reap_mismatched_counters"], ["logged"])
        self.assertEqual(self.reasons(n_reaps=2)["session_boundary_reasons"], ["reap_duplicated"])
        self.assertEqual(self.reasons(n_reaps=0)["session_boundary_reasons"], ["reap_missing"])

    def test_reap_from_the_other_session(self):
        """A5: the required reap comes "from the single session that contributed the window's rows".
        (i) rows in A, A stops at 905 s, B reaps at 915 s: A's reap is missing, B's is foreign -> excluded.
        (ii) A reaps (valid) and B also reaps: the required reap exists; B's is listed as foreign only."""
        for a_reaps, expect in ((False, ["reap_missing"]), (True, [])):
            with tempfile.TemporaryDirectory() as d:
                body = [feed_start(WTS - 121.0, CID, WTS)] + dense(WTS, CID) + [
                    pm_trade(WTS + 300.25, ms(WTS, 300.25), CID, WTS, n=1)]
                if a_reaps:
                    body.append(reap(WTS + 910.0, CID, WTS, counters(1)))
                stop_a = WTS + (912.0 if a_reaps else 905.0)
                fa = write_file(d, SID_A, "20260917",
                                [session_start(WTS - 200.0, SID_A)] + by_time(body) + [session_stop(stop_a, SID_A)])
                fb = write_file(d, SID_B, "20260917", [session_start(stop_a + 1.0, SID_B),
                                                      reap(WTS + 915.0, CID, WTS, counters(0)),
                                                      session_stop(WTS + 930.0, SID_B)])
                _, _, evs = run([fa, fb], {SID_A: [fa.name], SID_B: [fb.name]})
            ev = evs[CID]
            self.assertEqual(ev["session_boundary_reasons"], expect, a_reaps)
            self.assertEqual([r["session_id"] for r in ev["reaps"]["foreign"]], [SID_B])
            self.assertEqual(len(ev["reaps"]["contributing"]), 1 if a_reaps else 0)
            self.assertEqual(ev["excluded"], not a_reaps)
            self.assertEqual(ev["session_boundary_detail"]["session_extrema"]["provenance"], "full_session")
            if not a_reaps:                       # A stopped at 905 s, before the nominal 918.25 s allowance
                self.assertTrue(ev["session_boundary_detail"]["session_stop_before_nominal_allowance"])

    def test_extrema_provenance_and_interval(self):
        """A4: extrema "with their provenance (full session versus selected context) recorded"; a session
        that starts after window_ts leaves the nominal interval outside its extrema."""
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d)
            for listing, prov in (({SID_A: [f.name]}, "full_session"),
                                  ({SID_A: [f.name, "recorder_1789555227_20260918.jsonl.gz"]}, "selected_context"),
                                  (None, "selected_context")):
                _, _, evs = run([f], listing)
                ex = evs[CID]["session_boundary_detail"]["session_extrema"]
                self.assertEqual((ex["first_row_t"], ex["last_row_t"], ex["provenance"]),
                                 (WTS - 200.0, WTS + 920.0, prov))
            g = one_window(d, sid="1789555228", start_t=WTS + 10.0, feed_t=WTS + 11.0, dense_start=12)
            _, _, evs = run([g])
        self.assertEqual(evs[CID]["session_boundary_reasons"], ["interval_outside_session_span"])


class TestA12AndA14Stream(unittest.TestCase):
    def test_conflicting_feed_start_excludes(self):
        """A12: conflicting repeated feed_start -> identity_conflict, the window is excluded."""
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d, extra=[feed_start(WTS - 100.0, CID, WTS, end_ts=float(END + 5))])
            _, _, evs = run([f])
        ev = evs[CID]
        self.assertTrue(ev["flags"]["identity_conflict"])
        self.assertIn("conflicting_end_ts", ev["identity"].reasons)
        self.assertTrue(ev["excluded"])
        self.assertIsNone(ev["flags"]["cutover"])
        self.assertFalse(ev["notifications"][0]["rules"]["R"]["evaluated"])
        pop = el.population_counts([ev])
        self.assertEqual((pop["rules"]["R"]["flags"]["identity_conflict"], pop["rules"]["R"]["excluded_union"],
                          pop["rules"]["R"]["eligible"]), (1, 1, 0))

    def test_fallback_end_ts_without_feed_start(self):
        """A12: validated m15 identity with no feed_start in the input -> end_ts = window_ts + 900."""
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d, with_feed=False)
            _, _, evs = run([f])
        ev = evs[CID]
        self.assertEqual((ev["identity"].valid, ev["identity"].end_ts, ev["identity"].end_ts_source),
                         (True, 1789604100.0, "rows_fallback_m15"))
        self.assertFalse(ev["excluded"])
        self.assertTrue(ev["notifications"][0]["rules"]["R"]["evaluated"])

    def test_invalid_span_excludes(self):
        """A12: an invalid span (JSON true) never manufactures a usable window."""
        with tempfile.TemporaryDirectory() as d:
            body = dense(WTS, CID, span=True, slug=f"btc-updown-15m-{WTS}") + [
                pm_trade(WTS + 300.25, ms(WTS, 300.25), CID, WTS, n=1, span=True, slug=f"btc-updown-15m-{WTS}"),
                reap(WTS + 910.0, CID, WTS, counters(1))]
            f = write_file(d, SID_A, "20260917", [session_start(WTS - 200.0, SID_A)] + by_time(body)
                           + [session_stop(WTS + 920.0, SID_A)])
            _, _, evs = run([f])
        ev = evs[CID]
        self.assertEqual(ev["identity"].reasons, ("invalid_span",))
        self.assertTrue(ev["excluded"])

    def test_keepalive_anomaly_counted_and_not_selected(self):
        """A14 in the stream: the k=true row at 500.5 s is counted as an anomaly and never the baseline."""
        odd = pm_book(WTS + 500.5, 0.10, 0.90, ms(WTS, 500.5), CID, WTS, "UP", k=True)
        with tempfile.TemporaryDirectory() as d:
            f = one_window(d, trade_xs=(500.75,), extra=[odd])
            _, _, evs = run([f])
        ev = evs[CID]
        self.assertEqual(ev["book_counts"]["UP"]["keepalive_anomaly"], 1)
        base = ev["notifications"][0]["rules"]["R"]["baseline"]
        self.assertEqual((base.defined, base.stamp), (True, WTS + 500.0))
        self.assertEqual(el.population_counts([ev])["windows"]["keepalive_anomaly_rows"], 1)


# ==========================================================================
# the section-4.3 population ledger -- every flag, hand-computed totals
# ==========================================================================
class TestPopulationLedger(unittest.TestCase):
    """Seven windows in one session, every exclusion flag represented (UP-leg notifications; venue stamp =
    1000 * receipt stamp, so R and V agree except where stated):
      C  (wts 1789554600, contains the cutover instant): c1 at 100 s; c2 at -50 s (outside_nominal too)
      W1 clean: a 100 (all 7 defined), b 700 (clock_300 beyond), c 880 (clock_60/300 beyond, event_20 no_row),
         d -50 (outside_nominal), e 300 with exch null (V ts_missing; all 7 defined under R)
      W2 baseline cases: UP books only from 30 s, none at 300/301, crossed at 199:
         f 10 (no_row), g 302 (freshness, 3 s), h 199.5 (ineligible_book)
      W3 horizon cases: UP crossed at 401, none at 608-610 and 702-704:
         i 400.5: clock_1/event_1 ineligible_book, clock_300 path_gap (607 -> 611)
         j 600.5: clock_10 freshness (607 is 3.5 s old), clock_60/event_20 path_gap, clock_300 beyond
         k 700.5: clock_10/clock_60/event_5/event_20 path_gap (701 -> 705), clock_300 beyond
      W4 no reap (session_boundary) and a 61 s DN gap (observation_silence): m 100
      W5 61 s DN gap only: n 100
      W6 two feed_starts disagreeing on end_ts (identity_conflict): o 100
    """

    def test_ledger_identities_close_with_every_flag(self):
        sid = "1789554400"
        wc = 1789554600
        w1, w2, w3, w4, w5, w6 = (WTS + 900 * i for i in range(6))
        cids = {name: cid_of(100 + i) for i, name in enumerate(("C", "W1", "W2", "W3", "W4", "W5", "W6"))}
        body = []
        tx = iter(range(1, 1000))

        def win(name, wts, trades, reap_logged=None, inv_field=0, extra_feed=None, **dense_kw):
            cid = cids[name]
            body.append(feed_start(wts - 121.0, cid, wts))
            if extra_feed is not None:
                body.append(feed_start(wts - 100.0, cid, wts, end_ts=extra_feed))
            body.extend(dense(wts, cid, **dense_kw))
            for x, exch, inv in trades:
                body.append(pm_trade(float(wts) + x, ms(wts, x) if exch is _ABSENT else exch, cid, wts, n=next(tx),
                                     inv=inv))
            if reap_logged is not None:
                body.append(reap(wts + 910.0, cid, wts, counters(reap_logged, inv_field=inv_field)))

        t = lambda x: (x, _ABSENT, None)   # noqa: E731 -- a plain trade at offset x
        win("C", wc, [t(100), t(-50)], 2)
        win("W1", w1, [t(100), t(700), t(880), t(-50), (300, None, ["exch"])], 5, inv_field=1)
        win("W2", w2, [t(10), t(302), t(199.5)], 3, up_from=30, skip_up=(300, 301), crossed_up=(199,))
        win("W3", w3, [t(400.5), t(600.5), t(700.5)], 3, crossed_up=(401,), skip_up=(608, 609, 610, 702, 703, 704))
        win("W4", w4, [t(100)], None, skip_dn=tuple(range(201, 261)))
        win("W5", w5, [t(100)], 1, skip_dn=tuple(range(201, 261)))
        win("W6", w6, [t(100)], 1, extra_feed=float(w6 + 905))
        rows = [session_start(wc - 200.0, sid)] + by_time(body) + [session_stop(w6 + 920.0, sid)]
        with tempfile.TemporaryDirectory() as d:
            f = write_file(d, sid, "20260916", rows)
            idx, _, evs = run([f])
        self.assertEqual(idx.ledger.boundaries(), ())
        flags = {name: evs[cid]["flags"] for name, cid in cids.items()}
        self.assertEqual(flags["C"], {"session_boundary": False, "cutover": True, "observation_silence": False,
                                      "identity_conflict": False})
        self.assertEqual(flags["W4"], {"session_boundary": True, "cutover": False, "observation_silence": True,
                                       "identity_conflict": False})
        self.assertEqual(flags["W6"], {"session_boundary": None, "cutover": None, "observation_silence": None,
                                       "identity_conflict": True})
        pop = el.population_counts(evs.values())
        win_ = pop["windows"]
        self.assertEqual((win_["n_windows"], win_["excluded_union"], win_["retained"], win_["notifications"],
                          win_["notifications_in_excluded_windows"]), (7, 4, 3, 16, 5))
        self.assertEqual(win_["flags"], {"session_boundary": 1, "cutover": 1, "observation_silence": 2,
                                         "identity_conflict": 1})
        self.assertEqual(win_["flags_undetermined"], {"session_boundary": 1, "cutover": 1,
                                                      "observation_silence": 1, "identity_conflict": 0})
        self.assertEqual(win_["session_boundary_reasons"]["reap_missing"], 1)
        expect = {
            "R": {"archive": 16, "excluded_union": 6, "eligible": 10, "baseline_undefined": 3, "baseline_defined": 7,
                  "flags": {"outside_nominal": 2, "ts_missing": 0, "session_boundary": 1, "cutover": 2,
                            "observation_silence": 2, "identity_conflict": 1},
                  "horizon_common": 2},
            "V": {"archive": 16, "excluded_union": 7, "eligible": 9, "baseline_undefined": 3, "baseline_defined": 6,
                  "flags": {"outside_nominal": 2, "ts_missing": 1, "session_boundary": 1, "cutover": 2,
                            "observation_silence": 2, "identity_conflict": 1},
                  "horizon_common": 1},
        }
        for r, exp in expect.items():
            L = pop["rules"][r]
            for k, v in exp.items():
                self.assertEqual(L[k], v, (r, k))
            self.assertEqual(L["baseline_undefined_by_reason"], {"no_row": 1, "ineligible_book": 1, "freshness": 1})
        # (h_defined, h_undefined, reasons) under R; V is R minus e, which is defined at every horizon
        z_clock = {"beyond_window": 0, "no_row": 0, "ineligible_book": 0, "freshness": 0, "path_gap": 0}
        z_event = {"no_row": 0, "beyond_window": 0, "ineligible_book": 0, "path_gap": 0}
        horizons_r = {
            "clock_1": (6, 1, dict(z_clock, ineligible_book=1)),
            "clock_10": (5, 2, dict(z_clock, freshness=1, path_gap=1)),
            "clock_60": (4, 3, dict(z_clock, beyond_window=1, path_gap=2)),
            "clock_300": (2, 5, dict(z_clock, beyond_window=4, path_gap=1)),
            "event_1": (6, 1, dict(z_event, ineligible_book=1)),
            "event_5": (6, 1, dict(z_event, path_gap=1)),
            "event_20": (4, 3, dict(z_event, no_row=1, path_gap=2)),
        }
        for key, (hd, hu, reasons) in horizons_r.items():
            for r, minus in (("R", 0), ("V", 1)):
                H = pop["rules"][r]["horizons"][key]
                self.assertEqual((H["h_defined"], H["h_undefined"], H["h_undefined_by_reason"]),
                                 (hd - minus, hu, reasons), (r, key))
                self.assertEqual(H["own"], hd - minus)
                self.assertEqual(H["rule_common"], hd - 1, (r, key))
                self.assertEqual(H["horizon_common"], 2 - minus)
        self.assertTrue(all(c["closed"] for c in pop["identities"]))
        dr, dv = pop["rules"]["R"]["diagnostics"], pop["rules"]["V"]["diagnostics"]
        self.assertEqual(dr["inversion_present_archive"], {"true": 0, "false": 14, "undetermined": 2})
        self.assertEqual(dr["inversion_present_eligible"], {"true": 0, "false": 8, "undetermined": 2})
        self.assertEqual(dv["inversion_present_eligible"], {"true": 0, "false": 8, "undetermined": 1})
        self.assertEqual((dr["baseline_ts_tie_notifications"], dv["baseline_ts_tie_notifications"]), (5, 4))
        self.assertEqual(dv["retrospective"], {"true": 0, "false": 6, "undetermined": 0})
        self.assertEqual(dr["pre_window_reference"], 0)

    def test_eligible_notification_without_baseline_is_refused(self):
        """4.3: "eligible = baseline_undefined + baseline_defined" can only close when every eligible
        notification carries an evaluated baseline; an evaluation that lacks one is refused, not counted."""
        rule = {"origin": 1.0, "ts_missing": False, "outside_nominal": False, "baseline": None,
                "horizons": None, "pre_window_reference": None, "retrospective": None}
        ev = {"flags": {f: False for f in el.WINDOW_FLAGS}, "excluded": False, "session_boundary_reasons": [],
              "book_counts": {}, "notifications": [{"id": (0, 1), "side": "BUY", "leg": "UP",
                                                    "inversion_present": False, "rules": {"R": rule, "V": rule}}]}
        with self.assertRaises(RuntimeError):
            el.population_counts([ev])
        excluded = dict(ev, flags=dict(ev["flags"], cutover=True), excluded=True)   # excluded: never reaches it
        pop = el.population_counts([excluded])
        self.assertEqual((pop["rules"]["R"]["excluded_union"], pop["rules"]["R"]["eligible"]), (1, 0))


# ==========================================================================
# throughput (completion only; the figure is reported, not bounded)
# ==========================================================================
class TestThroughput(unittest.TestCase):
    def test_50000_rows(self):
        """A13 streaming over a 51,552-row synthetic file: index pass, complete windows, evaluation and
        ledger complete; rows per second is printed for the record, with no time bound."""
        body = []
        for w in range(25):
            wts, cid = WTS + 900 * w, cid_of(1000 + w)
            body.append(feed_start(wts - 121.0, cid, wts))
            body.extend(dense(wts, cid))
            body.extend(pm_trade(wts + 100.5 + 30 * j, ms(wts, 100.5 + 30 * j), cid, wts, n=w * 100 + j + 1)
                        for j in range(20))
            body.append(reap(wts + 910.0, cid, wts, counters(20)))
        rows = [session_start(WTS - 200.0, SID_A)] + by_time(body) + [session_stop(WTS + 900 * 25 + 20.0, SID_A)]
        self.assertEqual(len(rows), 51552)
        with tempfile.TemporaryDirectory() as d:
            f = write_file(d, SID_A, "20260917", rows)
            t0 = time.perf_counter()
            idx = el.index_last_rows([f])
            pop = el.population_counts(el.evaluate_window(w, idx.ledger) for w in el.iter_complete_windows([f], idx))
            elapsed = time.perf_counter() - t0
        self.assertEqual((pop["windows"]["n_windows"], pop["windows"]["notifications"]), (25, 500))
        self.assertEqual(pop["rules"]["R"]["eligible"], 500)
        self.assertTrue(all(c["closed"] for c in pop["identities"]))
        print(f"\n[task7_eligibility throughput] {len(rows)} rows in {elapsed:.2f} s = "
              f"{len(rows) / elapsed:,.0f} rows/s (index + stream + evaluate + ledger)", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
