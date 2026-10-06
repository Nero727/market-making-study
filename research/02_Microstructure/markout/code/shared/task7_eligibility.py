#!/usr/bin/env python3
"""Task 7 -- the shared, revision-free section-4 eligibility path (Ruling, QMS #85).

PURPOSE
    One implementation of everything in section 4 of the task-7 report
    ``TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md`` that does not compute a
    revision: book eligibility, stamps and clock ordering, the endpoint
    selectors (baseline, clock horizons, recorded-observation horizons), the
    horizon path rule, session membership and lifecycle-evidenced session
    boundaries, strict lifecycle validation (window_reap counters and window
    identity), the section-4.3 window-exclusion ledger with overlapping flags and
    the excluded union, the contract `inversion_present`, era and bands, and the
    final R / V / horizon / common-set populations.  It also holds the one named
    CONTRACT block of declared section-4 constants.

    Section 7 (Ruling, QMS #85): "task7_eligibility.py holds everything in section 4
    that does not compute a revision ... It contains no revision, weighting or
    statistic code. Both task7_quality_report.py and task7_gm_measurement.py use
    it, so the population the quality report presents for admission is the
    population E1 would measure; the quality report imports nothing else from the
    E1 side."

REVISION-FREE
    Nothing here computes a revision (a signed difference of mids), a weight or a
    statistic.  Endpoints carry the selected row, its stamp, its mid
    m = (bid + ask) / 2 and its spread ask - bid (section 4.1), never a difference
    of two mids.  The statistics vocabulary in CONTRACT is declared constants only.

WHO IMPORTS IT
    task7_quality_report.py (the section-3.7 quality report; diagnostic,
    uncertified) and task7_gm_measurement.py (E1, behind the admission
    interlock).  Standard library only.  It reads no archive by itself: callers
    pass InputFile records (path, name, session id) that they have already
    verified against the frozen-archive pin (section 7).  It never writes a file.

SECTIONS IMPLEMENTED
    4.1  elementary observation, book eligibility (Binding QMS #84), keepalives
         (A14), selection before eligibility (A1), freshness, mid / spread.
    4.2  clocks, unorderable stamps (Binding QMS #84), strictness (A1), source
         sequence, clock order (Binding QMS #84), inversion_present, clock and
         event horizons, horizon path rule, session boundary (A6), complete
         per-window input (A13).
    4.3  nominal interval, session boundaries (A4/A5), window identity (A12),
         cutover, observation silence, era split (Binding QMS #84), strata bands,
         and the notification-level exclusion ledger whose denominators reconcile.
    4.5  the frozen primary-reason precedence of the endpoint-rejection census
         (A3) and the declared vocabularies (no statistic is computed here).
    7    the shared eligibility path and the one CONTRACT block.

QMS #85 RULINGS IMPLEMENTED (quoted in CONTRACT["rulings_qms85"])
    A1 strictness at the origin; A3 primary-reason census; A4 session extrema with
    provenance; A5 one session-scoped reap with five strict counters; A6 session
    boundaries from lifecycle evidence only; A12 validated window identity and the
    m15 fallback; A13 complete per-window input; A14 keepalive anomalies; the
    shared eligibility path; the reap timing allowance as a nominal diagnostic.

STREAMING (A13)
    index_last_rows(files)              cheap first pass: per cid, the
                                        (file index, line) of its LAST row; the
                                        session ledger (lifecycle rows, receipt
                                        extrema per session)
    iter_complete_windows(files, index) second pass; yields a CompleteWindow
                                        exactly when the stream passes that cid's
                                        last row; refuses (IncompleteInput) any
                                        row of a cid after it was yielded
    evaluate_window(window, ledger)     window flags and per-notification
                                        endpoints under R and V (no revision)
    population_counts(evaluations)      the section-4.3 ledger with closing
                                        denominator identities

Every declared constant of section 4 lives in the named CONTRACT block below
and nowhere else in this module.
"""
from __future__ import annotations

import bisect
import gzip
import hashlib
import io
import json
import math
import re
from collections import Counter, defaultdict, namedtuple
from contextlib import contextmanager

# --------------------------------------------------------------------------
# CONTRACT -- section 4, line by line.  Every key and value down to
# "bindings_qms84" is copied unchanged from task7_gm_measurement.py (canonical-LF
# sha256 c4449b4f0bfa1852f2475776e24f4bb92e694785fa3eaa9f0d41f289b884c31e); the
# keys after it are added for the QMS #85 rulings.  No other declared constant
# exists in this module; everything else is derived from this block or the data.
# --------------------------------------------------------------------------
CONTRACT = {
    "contract_section": "4 (E1 first) of TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md",
    "approval": "Astra QMS #84: approved for implementation with four binding clarifications; "
                "approval to implement is not source admission and authorizes no empirical result",
    # section 4.1 "Freshness cap, both rules: 2 s between the reference's own clock stamp and the
    # event origin on the same clock."  section 4.2 clock horizons: "freshness: target - stamp <= 2 s".
    # Read as inclusive on both: a reference exactly 2.000 s old passes the cap.
    "freshness_cap_s": 2.0,
    # section 4.2 "Clock horizons h in {1, 10, 60, 300} s after the origin on the rule's clock."
    "clock_horizons_s": (1, 10, 60, 300),
    # section 4.2 "Event horizons k in {1, 5, 20}: the k-th genuine row ... strictly after the origin".
    "event_horizons_k": (1, 5, 20),
    # section 4.2 path rule: "any gap of more than 2 s anywhere along it" (strictly more than).
    "path_gap_s": 2.0,
    # section 4.3 observation-silence exclusion: "more than 60 s apart" / "later than window_ts + 60 s" /
    # "earlier than end_ts - 60 s" (strictly); "The 60 s is a declared constant."
    "observation_silence_s": 60.0,
    # section 4.3 price bands on the banding rule's baseline mid; "the two outer bands reported but not
    # interpreted"; every band is [lo, hi) except the last, closed at 1.00.
    "price_bands": (
        {"label": "[0.00,0.05)", "lo": 0.00, "hi": 0.05, "closed_hi": False},
        {"label": "[0.05,0.20)", "lo": 0.05, "hi": 0.20, "closed_hi": False},
        {"label": "[0.20,0.40)", "lo": 0.20, "hi": 0.40, "closed_hi": False},
        {"label": "[0.40,0.60)", "lo": 0.40, "hi": 0.60, "closed_hi": False},
        {"label": "[0.60,0.80)", "lo": 0.60, "hi": 0.80, "closed_hi": False},
        {"label": "[0.80,0.95)", "lo": 0.80, "hi": 0.95, "closed_hi": False},
        {"label": "[0.95,1.00]", "lo": 0.95, "hi": 1.00, "closed_hi": True},
    ),
    # section 4.3 "TTE bands by end_ts - origin on the banding rule's clock: [0,180), [180,480), [480,900] s
    # -- the last band is closed at 900 so that a notification exactly at window_ts (TTE = 900 s) is banded."
    "tte_bands_s": (
        {"label": "[0,180)", "lo": 0, "hi": 180, "closed_hi": False},
        {"label": "[180,480)", "lo": 180, "hi": 480, "closed_hi": False},
        {"label": "[480,900]", "lo": 480, "hi": 900, "closed_hi": True},
    ),
    # section 4.3 quality-era split (Binding QMS #84): "The split instant is 2026-09-20T00:00:00Z, i.e.
    # 1789862400 s on the receipt clock and 1789862400000 ms on the venue clock ... era = pre_0920 iff its
    # origin on the rule's clock is < that instant and era = from_0920 iff >= it".
    "era_split_utc": "2026-09-20T00:00:00Z",
    "era_split_receipt_s": 1789862400,
    "era_split_venue_ms": 1789862400000,
    "era_labels": ("pre_0920", "from_0920"),
    # section 4.3 "Cutover window. The window containing 2026-09-16 10:40:27Z is excluded (cutover)."
    "cutover_utc": "2026-09-16T10:40:27Z",
    "cutover_receipt_s": 1789555227,
    # section 4.5 "A cell with n_notifications < 20 or n_windows < 5 is counts_only".
    "counts_only_if_n_notifications_below": 20,
    "counts_only_if_n_windows_below": 5,
    # section 4.5 "derived statistics as decimal strings with 6 significant digits (Python format(x, '.6g'),
    # -0 normalized to 0)".
    "sig_digits": 6,
    # section 4.2 "Polymarket venue timestamps (exch on books and trades) are milliseconds; recorder receipt
    # timestamps (t) are seconds"; window boundaries are compared as 1000*window_ts, 1000*end_ts under V.
    "venue_ms_per_s": 1000,
    # unit conversion for the nominal interval fallback end_ts = window_ts + span_min * 60 when a window's
    # feed_start (which carries end_ts) is not in the processed files.
    "seconds_per_minute": 60,
    # frozen vocabularies (section 4.1, 4.3, 4.5)
    "rules": ("R", "V"),
    "sides": ("BUY", "SELL"),
    "legs": ("UP", "DN"),
    "horizon_types": ("clock", "event"),
    "weighting": ("window_equal", "pooled"),
    "eligibility_basis": ("own", "rule_common", "horizon_common"),
    "statistics": ("n_notifications", "n_windows", "mean", "q25", "median", "q75", "share_positive",
                   "mean_rev_over_spread"),
    # section 4.5 quantiles: weighted inverse empirical CDF at these points (exact rationals)
    "quantile_points": {"q25": (1, 4), "median": (1, 2), "q75": (3, 4)},
    "cell_status": ("ok", "counts_only", "empty"),
    # section 4.3 "A notification whose baseline is undefined cannot be banded and is kept in an explicit
    # `undefined` stratum."
    "undefined_label": "undefined",
    # section 4.3 notification-level exclusion flags (overlapping, reported separately)
    "exclusion_flags": ("outside_nominal", "ts_missing", "session_boundary", "cutover", "observation_silence"),
    # section 4.2 endpoint rejection reasons (baseline_undefined / h_undefined) and per-clock book counts
    "endpoint_reasons": ("ineligible_book", "freshness", "ts_tie", "ts_missing", "ts_unorderable", "path_gap",
                         "beyond_window", "no_row"),
    # the four QMS #84 bindings, as implemented
    "bindings_qms84": (
        "4.1 book eligibility: bid and ask finite, numeric, non-boolean (JSON true/false is never a price) "
        "and 0 <= bid < ask <= 1; anything else is ineligible",
        "4.2 unorderable stamps: a book row whose stamp on a rule's clock is missing, null, non-numeric, "
        "boolean or non-finite takes no rank on that clock, is never a reference and is not a row for the "
        "path rule on that clock (counted ts_unorderable per clock); a notification whose origin stamp is "
        "unorderable on a rule's clock is excluded under that rule (ts_missing) and reported under the other",
        "4.2 clock order, not file order: every ordering, elapsed-time and silence calculation under a rule "
        "uses that rule's timestamp first and the source sequence only to break ties; a receipt backstep in "
        "the tape is a separate diagnostic count and never manufactures a gap, a silence breach or a path gap",
        "4.3 quality-era split at exactly 1789862400 s / 1789862400000 ms on the rule's clock, '<' pre_0920, "
        "'>=' from_0920, no calendar rounding",
    ),
    # ---- added for the QMS #85 rulings (the keys above are unchanged) ----------------------------------
    # section 4.3 / A12: the QMS #84 flag list above plus identity_conflict ("Conflicting repeated discovery
    # metadata or an invalid identity excludes the window (identity_conflict)").  Overlapping, each reported.
    "exclusion_flags_qms85": ("outside_nominal", "ts_missing", "session_boundary", "cutover",
                              "observation_silence", "identity_conflict"),
    # the window-level subset of those flags (every notification of the window carries them)
    "window_exclusion_flags": ("session_boundary", "cutover", "observation_silence", "identity_conflict"),
    # section 4.5 (Ruling QMS #85, A3): "Each undefined endpoint is reported under one primary reason by a
    # frozen precedence -- baseline: no_row, ineligible_book, freshness; clock horizon: beyond_window, no_row,
    # ineligible_book, freshness, path_gap; event horizon: no_row, beyond_window, ineligible_book, path_gap."
    "endpoint_reason_precedence": {
        "baseline": ("no_row", "ineligible_book", "freshness"),
        "clock": ("beyond_window", "no_row", "ineligible_book", "freshness", "path_gap"),
        "event": ("no_row", "beyond_window", "ineligible_book", "path_gap"),
    },
    # section 4.5 (A3): "`ts_tie` is a diagnostic count, not a rejection reason (A1)."
    "endpoint_diagnostic_counts": ("ts_tie",),
    # section 4.3 session-boundary sub-reasons: "any of its nominal interval ... lies outside a single
    # session's [first_row_t, last_row_t], or its observations are split across sessions, or its required
    # reap is missing, duplicated or unreconciled"; no_observations = no PM row at all.
    "session_boundary_reasons": ("no_observations", "observations_split_across_sessions",
                                 "interval_outside_session_span", "reap_missing", "reap_duplicated",
                                 "reap_unreconciled"),
    # section 4.3 (A5): "whose five counters (logged, rej_token, rej_field, no_txhash, inv_field) are
    # non-negative integers -- booleans, strings, negatives and missing counters are invalid, not reconciled"
    "reap_counter_keys": ("logged", "rej_token", "rej_field", "no_txhash", "inv_field"),
    # section 4.3 (A4): "[first_row_t, last_row_t] are the receipt-time extrema over the whole session, with
    # their provenance (full session versus selected context) recorded"
    "extrema_provenance": ("full_session", "selected_context"),
    # section 4.1 (A14): genuine rows; keepalives (k exactly the integer 1); keepalive markers that are
    # present but not exactly the integer 1 (kept out of the genuine observations, counted as an anomaly)
    "keepalive_classes": ("genuine", "keepalive", "keepalive_anomaly"),
    # section 4.3 (A12) "unambiguously m15": section 3.1 "Scope: m15 only"; the recorder's m15 slug is
    # f"btc-updown-{span}m-{window_ts}" (recorder_v3_proposed.py discover_active_market, slug_prefix).
    "m15_span_min": 15,
    "m15_slug_prefix": "btc-updown-15m-",
    # NOT a section-4 choice: a fact of the recorder code, used only by the nominal diagnostic reap allowance
    # (recorder_v3_proposed.py, canonical-LF sha256 7ecf436b... = the deployed build pin, line 901
    # "self._stop.wait(0.25)").
    "recorder_main_loop_wait_s": 0.25,
    # the QMS #85 rulings this module implements, quoted from the report (ASCII-normalised: an em dash
    # is written --, a middle dot *)
    "rulings_qms85": (
        "A1 (4.1): a book stamped exactly at the origin is outside the candidate set: it is counted (ts_tie) "
        "but never hides an older strictly-earlier book.",
        "A1 (4.2 strictness): A baseline reference must be stamped strictly before the event origin on the "
        "rule's clock; a post-notification reference must be stamped strictly after it. Strictness is part of "
        "the position constraint, not of validation: a row whose stamp equals the origin is outside the "
        "candidate set for both roles, is counted (ts_tie) as a diagnostic, and never hides, replaces or "
        "invalidates a candidate.",
        "A14 (4.1): a keepalive marker that is present but is not exactly the integer 1 (for example a JSON "
        "boolean) conservatively keeps the row out of the genuine observations and is counted as a schema "
        "anomaly; it is not certified as a valid keepalive.",
        "A6 (4.2): A session boundary is a recorded session transition established by lifecycle evidence: the "
        "session_stop of one recorder session and the session_start of the next (3.6a), with session "
        "membership taken from the recorded session id of each row. The last observation of a session, the "
        "end of the selected input files, and daily file rotation are never boundaries; exhausting the "
        "selected input is not session termination.",
        "A13 (4.2): No maximum arrival delay is assumed: a window's endpoints and exclusions are computed only "
        "after every row of that window in the admitted input has been read. An implementation either "
        "processes the complete per-window input (for example after an index pass that locates each window's "
        "last row) or refuses the run when any later relevant row appears. Silently dropping or merely "
        "counting late rows is not permitted.",
        "A4/A5 (4.3): [first_row_t, last_row_t] are the receipt-time extrema over the whole session, with "
        "their provenance (full session versus selected context) recorded; extrema do not prove continuous "
        "coverage, which the observation-silence rule tests. The required reap is exactly one window_reap "
        "from the single session that contributed the window's rows, whose five counters (logged, rej_token, "
        "rej_field, no_txhash, inv_field) are non-negative integers -- booleans, strings, negatives and "
        "missing counters are invalid, not reconciled -- equal to that session's row counts.",
        "A12 (4.3): A window's identity (cid, window_ts, end_ts, slug, span, token pair) comes from validated "
        "discovery (feed_start). Conflicting repeated discovery metadata or an invalid identity excludes the "
        "window (identity_conflict); it is never resolved by choosing one record. end_ts may fall back to "
        "window_ts + 60*span from the rows only when the identity is validated and unambiguously m15; "
        "otherwise the window is excluded.",
        "A3 (4.5): Each undefined endpoint is reported under one primary reason by a frozen precedence -- "
        "baseline: no_row, ineligible_book, freshness; clock horizon: beyond_window, no_row, ineligible_book, "
        "freshness, path_gap; event horizon: no_row, beyond_window, ineligible_book, path_gap. It is a "
        "primary-reason census: secondary failing checks are not all retained in the ledgers. ts_tie is a "
        "diagnostic count, not a rejection reason (A1).",
        "Shared eligibility path (7): task7_eligibility.py holds everything in section 4 that does not compute "
        "a revision ... It contains no revision, weighting or statistic code.",
        "Reap allowance (auditor, QMS #85): The nominal reap timing allowance is a diagnostic, not a "
        "guaranteed deadline: discovery HTTP/tick runtime is unbounded.",
    ),
}

# --------------------------------------------------------------------------
# derived lookups (not constants: every value here is read from CONTRACT)
# --------------------------------------------------------------------------
RULES = CONTRACT["rules"]
LEGS = CONTRACT["legs"]
SIDES = CONTRACT["sides"]
UNDEFINED = CONTRACT["undefined_label"]
HORIZONS = tuple([("clock", h) for h in CONTRACT["clock_horizons_s"]]
                 + [("event", k) for k in CONTRACT["event_horizons_k"]])
HORIZON_KEYS = tuple(f"{htype}_{h}" for htype, h in HORIZONS)
PRICE_BAND_LABELS = tuple(b["label"] for b in CONTRACT["price_bands"])
TTE_BAND_LABELS = tuple(b["label"] for b in CONTRACT["tte_bands_s"])
ERA_LABELS = CONTRACT["era_labels"]
REAP_COUNTER_KEYS = CONTRACT["reap_counter_keys"]
EXCLUSION_FLAGS = CONTRACT["exclusion_flags_qms85"]
WINDOW_FLAGS = CONTRACT["window_exclusion_flags"]
PRECEDENCE = CONTRACT["endpoint_reason_precedence"]

# recorder file naming (EventLog: recorder_<session_id>_<YYYYMMDD>.jsonl, gzip-rotated to .jsonl.gz)
RECORDER_NAME_RE = re.compile(r"^recorder_(\d+)_(\d{8})\.jsonl(?:\.gz)?$")
LIFECYCLE_EVENTS = ("session_start", "session_stop")


class IncompleteInput(Exception):
    """Raised when the complete per-window input cannot be guaranteed (A13): a row of a window
    appears after the window was finalised, the two passes disagree on a row's window, or the
    input changed between the index pass and the stream pass.  The run must be refused."""


# --------------------------------------------------------------------------
# elementary predicates
# --------------------------------------------------------------------------
def is_number(x) -> bool:
    """A real number (int or float) that is not a bool (JSON true/false is never a number here)."""
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_finite_number(x) -> bool:
    """A finite real number that is not a bool."""
    return is_number(x) and math.isfinite(x)


def is_strict_int(x) -> bool:
    """An int that is not a bool (bool is an int subclass: True == 1 must never pass)."""
    return isinstance(x, int) and not isinstance(x, bool)


def is_uint256_decimal(s) -> bool:
    """Canonical uint256 decimal string: str(int(s)) == s and 0 <= int(s) < 2**256 (as the QA script)."""
    if not isinstance(s, str) or not s.isascii() or not s.isdigit():
        return False
    v = int(s)
    return str(v) == s and 0 <= v < (1 << 256)


def tokens_pair_valid(toks) -> bool:
    """tokens_up_dn must be a LIST of exactly two distinct canonical uint256 decimals (as the QA script)."""
    return (isinstance(toks, list) and len(toks) == 2 and toks[0] != toks[1]
            and all(is_uint256_decimal(x) for x in toks))


def _hashable(v):
    try:
        hash(v)
        return v
    except TypeError:
        return repr(v)


def _sid_order(sid):
    """Sort key of a recorded session id: numerically when it is a decimal string (session ids are unix
    start times), else lexically after every numeric id."""
    s = str(sid)
    return (0, int(s), s) if s.isdigit() else (1, 0, s)


# --------------------------------------------------------------------------
# section 4.1 -- keepalives and book eligibility
# --------------------------------------------------------------------------
def keepalive_class(row) -> str:
    """Section 4.1: "Keepalive rows (`k = 1`) are never genuine: they neither refresh a reference nor
    hide an invalid one."  Ruling (QMS #85, A14): "a keepalive marker that is present but is not exactly
    the integer `1` (for example a JSON boolean) conservatively keeps the row out of the genuine
    observations and is counted as a schema anomaly; it is not certified as a valid keepalive."

    Returns "genuine" (no `k` key), "keepalive" (`k` is exactly the int 1, not a bool, not 1.0) or
    "keepalive_anomaly" (`k` present with any other value, including true, 1.0, 0 and null).
    """
    if "k" not in row:
        return "genuine"
    k = row["k"]
    if type(k) is int and k == 1:                 # exactly the integer 1; True and 1.0 are not
        return "keepalive"
    return "keepalive_anomaly"


def is_genuine(row) -> bool:
    """Section 4.1 / A14: a genuine observation (neither a keepalive nor a keepalive anomaly)."""
    return keepalive_class(row) == "genuine"


def is_keepalive(row) -> bool:
    """Section 4.1: a valid keepalive (`k` exactly the int 1).  A row for which this is False is NOT
    thereby genuine (A14): use is_genuine() to decide whether a row is an observation."""
    return keepalive_class(row) == "keepalive"


def book_eligible(row) -> bool:
    """Section 4.1 (Binding QMS #84): "A book row is eligible iff both `bid` and `ask` are
    finite, numeric and non-boolean (a JSON `true`/`false` is never a price) and satisfy
    `0 <= bid < ask <= 1`. Any other row -- a side missing or null, a non-numeric or boolean
    value, a NaN or infinity, a price outside [0, 1], or bid >= ask (locked or crossed) -- is
    ineligible." """
    bid, ask = row.get("bid"), row.get("ask")
    return is_finite_number(bid) and is_finite_number(ask) and 0.0 <= bid < ask <= 1.0


def mid_of(row):
    """Section 4.1: "Mid: m = (bid + ask) / 2 of an eligible reference." """
    return (row["bid"] + row["ask"]) / 2.0


def spread_of(row):
    """Section 4.1: "spread = ask - bid." """
    return row["ask"] - row["bid"]


# --------------------------------------------------------------------------
# section 4.2 -- clocks, stamps and the ordered book sequence
# --------------------------------------------------------------------------
def clock_scale(clock) -> int:
    """Units of one second on the rule's clock: 1 under R (receipt seconds), 1000 under V (venue ms)."""
    if clock == "R":
        return 1
    if clock == "V":
        return CONTRACT["venue_ms_per_s"]
    raise ValueError(f"unknown clock {clock!r}; rules are {RULES}")


def stamp(row, clock):
    """Section 4.2 (Binding QMS #84): the row's stamp on the rule's clock -- `t` (receipt seconds)
    under R, `exch` (venue milliseconds) under V -- or None when it is unorderable: "missing, null,
    non-numeric, boolean or non-finite". """
    if clock == "R":
        v = row.get("t")
    elif clock == "V":
        v = row.get("exch")
    else:
        raise ValueError(f"unknown clock {clock!r}; rules are {RULES}")
    return float(v) if is_finite_number(v) else None


class OrderedBooks:
    """The genuine, orderable PM_BOOK rows of one (cid, leg) sorted by (stamp, source sequence) on one
    clock, with the counts of what was left out and the positions of path gaps.

    stamps[i]           the i-th row's stamp on this clock (sorted, ties by sequence)
    seqs[i]             its source sequence (position in the rows passed in, file-then-line order)
    rows[i]             the row itself
    eligible[i]         book_eligible(row)
    sids[i]             the row's recorded session id (row["sid"]; None when absent)
    run_starts          indices where the session id differs from the previous row's (0 first)
    gap_starts          sorted indices i >= 1 with stamps[i] - stamps[i-1] > path_gap cap (clock units)
    n_genuine           genuine rows (orderable or not) -- keepalives and anomalies are not genuine
    n_keepalive         valid keepalives (k exactly 1)
    n_keepalive_anomaly keepalive markers that are not exactly the int 1 (A14 schema anomaly)
    n_unorderable       genuine rows unorderable on this clock (ts_unorderable)
    """
    __slots__ = ("clock", "stamps", "seqs", "rows", "eligible", "sids", "run_starts", "gap_starts",
                 "n_genuine", "n_keepalive", "n_keepalive_anomaly", "n_unorderable")

    def __init__(self, clock):
        self.clock = clock
        self.stamps = []
        self.seqs = []
        self.rows = []
        self.eligible = []
        self.sids = []
        self.run_starts = []
        self.gap_starts = []
        self.n_genuine = 0
        self.n_keepalive = 0
        self.n_keepalive_anomaly = 0
        self.n_unorderable = 0

    def __len__(self):
        return len(self.stamps)

    def sids_between(self, i0, i1):
        """The recorded session ids of the ordered rows i0..i1 inclusive (None excluded)."""
        out = set()
        if i1 < i0 or not self.run_starts:
            return out
        r = bisect.bisect_right(self.run_starts, i0) - 1
        while r < len(self.run_starts) and self.run_starts[r] <= i1:
            sid = self.sids[self.run_starts[r]]
            if sid is not None:
                out.add(sid)
            r += 1
        return out


def ordered_books(rows, clock) -> OrderedBooks:
    """Section 4.2: "Book-to-book ties on either clock are ordered by [the file-then-line sequence],
    and the same ordering is used for baseline selection, as-of selection and event counting."
    Binding (QMS #84): "Every ordering ... under a rule uses that rule's timestamp first and the
    source sequence only to break ties"; an unorderable row "is counted (ts_unorderable, per clock)
    and excluded from that clock's ordered sequence -- it takes no rank".  Section 4.1: keepalive rows
    are never genuine; A14: a keepalive anomaly is kept out of the genuine observations and counted.

    `rows` must be in source order (file-then-line); a row's sequence is its position in `rows`.
    """
    ob = OrderedBooks(clock)
    items = []
    for seq, row in enumerate(rows):
        kc = keepalive_class(row)
        if kc == "keepalive":                     # section 4.1: keepalives are never genuine
            ob.n_keepalive += 1
            continue
        if kc == "keepalive_anomaly":             # A14: kept out of the genuine observations, counted
            ob.n_keepalive_anomaly += 1
            continue
        ob.n_genuine += 1
        s = stamp(row, clock)
        if s is None:                             # section 4.2 binding: unorderable on this clock -> no rank
            ob.n_unorderable += 1
            continue
        items.append((s, seq, row))
    items.sort(key=lambda it: (it[0], it[1]))    # clock first, source sequence breaks ties
    cap = CONTRACT["path_gap_s"] * clock_scale(clock)
    prev = None
    for i, (s, seq, row) in enumerate(items):
        sid = row.get("sid")
        ob.stamps.append(s)
        ob.seqs.append(seq)
        ob.rows.append(row)
        ob.eligible.append(book_eligible(row))
        ob.sids.append(sid)
        if i == 0 or sid != ob.sids[i - 1]:
            ob.run_starts.append(i)
        if prev is not None and s - prev > cap:   # section 4.2 path rule: a gap of more than 2 s between rows
            ob.gap_starts.append(i)
        prev = s
    return ob


# --------------------------------------------------------------------------
# section 4.2 -- endpoints, path rule and session boundaries
# --------------------------------------------------------------------------
Endpoint = namedtuple("Endpoint", "defined index row stamp mid spread reason flags")

# A lifecycle-evidenced session transition (A6): the session_stop of `stop_sid` followed by the
# session_start of the next session `start_sid`, with their receipt stamps and row identities.
SessionBoundary = namedtuple("SessionBoundary", "stop_sid start_sid stop_t start_t stop_row start_row")


def _undefined(reason, flags):
    return Endpoint(False, None, None, None, None, None, reason, flags)


def boundary_in_path(books: OrderedBooks, origin, target, clock, boundaries, origin_sid=None):
    """Section 4.2 path rule, boundary clause: "if the half-open interval (origin, target] ... contains a
    session boundary".  Ruling (QMS #85, A6): "A session boundary is a recorded session transition
    established by lifecycle evidence: the session_stop of one recorder session and the session_start of
    the next (3.6a), with session membership taken from the recorded session id of each row."

    `boundaries` are SessionBoundary records -- ONLY lifecycle-evidenced transitions (SessionLedger).
    A boundary lies in the path when either
      (a) R clock only: the transition interval [stop_t, start_t] (the receipt stamps of the lifecycle
          rows; they carry no venue stamp) meets (origin, target], i.e. stop_t <= target and
          start_t > origin; or
      (b) either clock, by membership: the members of the path -- the notification's own session
          `origin_sid` and the sessions of the genuine ordered rows stamped in (origin, target] -- include
          a session at or before the stopping session and a session at or after the starting one.
    The last observation of a session and the end of the selected input are never boundaries.
    """
    if not boundaries:
        return False
    i0 = bisect.bisect_right(books.stamps, origin)
    i1 = bisect.bisect_right(books.stamps, target) - 1
    members = books.sids_between(i0, i1)
    if origin_sid is not None:
        members.add(origin_sid)
    keys = [_sid_order(s) for s in members]
    for b in boundaries:
        if clock == "R" and is_finite_number(b.stop_t) and is_finite_number(b.start_t):
            if b.stop_t <= target and b.start_t > origin:     # (a) lifecycle transition inside the path
                return True
        old = any(k <= _sid_order(b.stop_sid) for k in keys)
        new = any(k >= _sid_order(b.start_sid) for k in keys)
        if old and new:                                       # (b) the path's members straddle it
            return True
    return False


def path_gap(books: OrderedBooks, origin, target, clock, boundaries=(), include_tail=True,
             origin_sid=None) -> bool:
    """Section 4.2 horizon path rule: "On the rule's clock, if the half-open interval (origin, target]
    (clock horizons) or (origin, stamp_k] (event horizons) contains a session boundary, or any gap of
    more than 2 s anywhere along it -- from the origin to the first genuine row after it, between
    consecutive genuine rows, and, for clock horizons, from the last genuine row at or before the target
    to the target itself; invalid-but-genuine rows count as rows for this purpose -- the horizon is
    undefined (path_gap)."

    `boundaries` are ONLY lifecycle-evidenced session transitions (A6; see boundary_in_path);
    `include_tail` is False for event horizons, whose target is itself a row; `origin_sid` is the
    notification's recorded session id.  Returns True when the path is broken.
    """
    if boundary_in_path(books, origin, target, clock, boundaries, origin_sid):
        return True
    cap = CONTRACT["path_gap_s"] * clock_scale(clock)
    i0 = bisect.bisect_right(books.stamps, origin)         # first genuine row strictly after the origin
    i1 = bisect.bisect_right(books.stamps, target) - 1     # last genuine row at or before the target
    if i1 < i0:                                            # no genuine row inside (origin, target]
        return (target - origin) > cap
    if books.stamps[i0] - origin > cap:                    # origin -> first row after it
        return True
    g = bisect.bisect_right(books.gap_starts, i0)          # consecutive-row gaps starting after i0 ...
    if g < len(books.gap_starts) and books.gap_starts[g] <= i1:   # ... and ending at or before i1
        return True
    if include_tail and target - books.stamps[i1] > cap:   # last row at or before target -> target
        return True
    return False


def select_baseline(books: OrderedBooks, origin, clock, window_start=None, receipt_origin=None) -> Endpoint:
    """Section 4.1: R -- "Reference = the latest genuine PM_BOOK row of the same (cid, leg) received
    before t"; V -- "the latest genuine PM_BOOK row ... whose venue timestamp is strictly earlier than
    exch".  "Selection before eligibility. Under either rule the latest genuine observation stamped
    strictly before the origin is selected first and then validated against that eligibility
    definition. If it is ineligible, the notification is rejected for that rule -- the search does not
    step back to an older valid book."  Ruling (QMS #85, A1): "a book stamped exactly at the origin is
    outside the candidate set: it is counted (ts_tie) but never hides an older strictly-earlier book."

    Candidate = the latest row with stamp STRICTLY < origin (rows stamped == origin are only counted in
    flags["ts_tie"]); it is validated for eligibility and freshness (origin - stamp <= 2 s, inclusive).
    Frozen primary-reason precedence (A3): no_row, ineligible_book, freshness.  flags keeps the result of
    every check on the selected candidate (the ledgers count the primary reason only).

    Flags (section 4.1 / 4.3): `pre_window_reference` when `window_start` (on this clock) is given and the
    candidate is stamped before it; `retrospective` (V only) when `receipt_origin` (the notification's
    receipt `t`) is given and the candidate was received after it -- True / False, or None when either
    receipt stamp is unorderable.
    """
    flags = {"ts_tie": 0, "ineligible_book": False, "freshness": False,
             "pre_window_reference": None, "retrospective": None}
    lo = bisect.bisect_left(books.stamps, origin)
    hi = bisect.bisect_right(books.stamps, origin)
    flags["ts_tie"] = hi - lo                     # A1: origin-tied rows are outside the candidate set, counted
    i = lo - 1                                    # latest row stamped strictly before the origin
    if i < 0:
        return _undefined("no_row", flags)
    s = books.stamps[i]
    row = books.rows[i]
    cap = CONTRACT["freshness_cap_s"] * clock_scale(clock)
    flags["ineligible_book"] = not books.eligible[i]            # section 4.1 eligibility
    flags["freshness"] = (origin - s) > cap                      # section 4.1 freshness cap, inclusive at 2 s
    if window_start is not None:
        flags["pre_window_reference"] = s < window_start         # section 4.3 pre_window_reference
    if clock == "V" and receipt_origin is not None:
        bt = stamp(row, "R")
        flags["retrospective"] = (bt > receipt_origin) if bt is not None else None   # section 4.1 retrospective
    for reason in PRECEDENCE["baseline"][1:]:    # ineligible_book, then freshness (no_row handled above)
        if flags[reason]:
            return _undefined(reason, flags)
    return Endpoint(True, i, row, s, mid_of(row), spread_of(row), None, flags)


def select_clock_horizon(books: OrderedBooks, origin, h, clock, window_end, session_boundaries=(),
                         origin_sid=None) -> Endpoint:
    """Section 4.2: "Clock horizons h in {1, 10, 60, 300} s after the origin on the rule's clock.
    Target = origin + h. m_h = mid of the latest genuine row of the same (cid, leg) stamped in
    (origin, target] -- strictly after the origin and at or before the target -- then validated
    (eligible book; freshness: target - stamp <= 2 s). No row => undefined (h_undefined), never filled,
    never clamped. A pre-origin row is never a post reference."  "If the target ... is >= end_ts of the
    nominal window, the horizon is undefined (beyond_window). Nothing is clamped."  Ruling (QMS #85, A1):
    "For clock horizons, the candidate interval is origin < stamp <= target."

    Under V "target_ms = origin_ms + 1000*h" and `window_end` is 1000*end_ts; under R the arithmetic is
    in seconds.  Origin-tied rows are counted (flags["ts_tie"]), never selected.  Frozen primary-reason
    precedence (A3): beyond_window, no_row, ineligible_book, freshness, path_gap.
    """
    scale = clock_scale(clock)
    target = origin + h * scale
    lo = bisect.bisect_left(books.stamps, origin)
    i0 = bisect.bisect_right(books.stamps, origin)         # first row strictly after the origin
    flags = {"target": target, "ts_tie": i0 - lo, "ineligible_book": False, "freshness": False,
             "path_gap": False, "beyond_window": False}
    if target >= window_end:                      # section 4.2: target at or beyond end_ts -> beyond_window
        flags["beyond_window"] = True
        return _undefined("beyond_window", flags)
    j = bisect.bisect_right(books.stamps, target) - 1      # latest row at or before the target
    if j < i0:                                             # no row in (origin, target]
        return _undefined("no_row", flags)
    s = books.stamps[j]
    row = books.rows[j]
    cap = CONTRACT["freshness_cap_s"] * scale
    flags["ineligible_book"] = not books.eligible[j]       # section 4.1 eligibility
    flags["freshness"] = (target - s) > cap                 # section 4.2 "target - stamp <= 2 s"
    flags["path_gap"] = path_gap(books, origin, target, clock, session_boundaries, include_tail=True,
                                 origin_sid=origin_sid)
    for reason in PRECEDENCE["clock"][2:]:        # ineligible_book, freshness, path_gap
        if flags[reason]:
            return _undefined(reason, flags)
    return Endpoint(True, j, row, s, mid_of(row), spread_of(row), None, flags)


def select_event_horizon(books: OrderedBooks, origin, k, clock, window_end, session_boundaries=(),
                         origin_sid=None) -> Endpoint:
    """Section 4.2: "Event horizons k in {1, 5, 20}: the k-th genuine row of the same (cid, leg)
    strictly after the origin in the rule's clock (ties by sequence), then validated for book
    eligibility and strictness only -- no freshness cap applies to an event horizon, whose endpoint
    is stamp_k; intervening silence is governed by the path rule."  "Rank all genuine rows strictly
    after the origin, including invalid books; the k-th row is selected and validated. An invalid
    k-th row makes that horizon undefined; it retains its rank and does not alter the ranks of
    later rows."  "If ... stamp_k is >= end_ts of the nominal window, the horizon is undefined
    (beyond_window)."  Origin-tied rows take no rank (A1) and are counted in flags["ts_tie"].
    Frozen primary-reason precedence (A3): no_row, beyond_window, ineligible_book, path_gap.
    """
    lo = bisect.bisect_left(books.stamps, origin)
    i0 = bisect.bisect_right(books.stamps, origin)         # rank 1 = first genuine row strictly after the origin
    flags = {"ts_tie": i0 - lo, "ineligible_book": False, "path_gap": False, "beyond_window": False}
    idx = i0 + k - 1
    if idx >= len(books.stamps):
        return _undefined("no_row", flags)
    s = books.stamps[idx]
    row = books.rows[idx]
    flags["stamp_k"] = s
    if s >= window_end:                                     # section 4.2 beyond_window
        flags["beyond_window"] = True
        return _undefined("beyond_window", flags)
    flags["ineligible_book"] = not books.eligible[idx]      # section 4.1 eligibility of the k-th row
    flags["path_gap"] = path_gap(books, origin, s, clock, session_boundaries, include_tail=False,
                                 origin_sid=origin_sid)
    for reason in PRECEDENCE["event"][2:]:        # ineligible_book, path_gap
        if flags[reason]:
            return _undefined(reason, flags)
    return Endpoint(True, idx, row, s, mid_of(row), spread_of(row), None, flags)


def inversion_present(books_receipt_ordered: OrderedBooks, trade):
    """Section 4.2: "`inversion_present` is defined against the latest genuine receipt-preceding book
    of the same (cid, leg): it is set when that book's venue stamp is later than the notification's
    venue stamp. It is preserved on the notification under both rules whatever reference is finally
    used."  `books_receipt_ordered` is the clock-ordered (R) sequence; "receipt-preceding" is read as
    received strictly before the notification's `t` (A1).  Returns True / False, or None when it cannot
    be determined (no receipt-preceding book, or an unorderable receipt or venue stamp on either side).
    """
    t = stamp(trade, "R")
    x = stamp(trade, "V")
    if t is None or x is None:
        return None
    i = bisect.bisect_left(books_receipt_ordered.stamps, t) - 1    # latest book received strictly before t
    if i < 0:
        return None
    bx = stamp(books_receipt_ordered.rows[i], "V")
    if bx is None:
        return None
    return bx > x


# --------------------------------------------------------------------------
# section 4.3 -- era, bands, observation silence
# --------------------------------------------------------------------------
def era_of(origin, clock) -> str:
    """Section 4.3 (Binding QMS #84): "A notification is era = pre_0920 iff its origin on the rule's
    clock is < [1789862400 s / 1789862400000 ms] and era = from_0920 iff >= it (origin t under R,
    origin exch under V); there is no fractional-second ambiguity and no calendar-day rounding." """
    split = CONTRACT["era_split_receipt_s"] if clock == "R" else CONTRACT["era_split_venue_ms"]
    return ERA_LABELS[0] if origin < split else ERA_LABELS[1]


def _band(value, bands, scale=1):
    for b in bands:
        lo, hi = b["lo"] * scale, b["hi"] * scale
        if lo <= value < hi or (b["closed_hi"] and value == hi):
            return b["label"]
    return UNDEFINED


def price_band(mid) -> str:
    """Section 4.3: "Price bands on the banding rule's baseline mid: [0.00,0.05), [0.05,0.20),
    [0.20,0.40), [0.40,0.60), [0.60,0.80), [0.80,0.95), [0.95,1.00]"; a notification whose baseline
    is undefined "is kept in an explicit `undefined` stratum". """
    if mid is None or not is_finite_number(mid):
        return UNDEFINED
    return _band(mid, CONTRACT["price_bands"])


def tte_band(end_ts, origin, clock) -> str:
    """Section 4.3: "TTE bands by end_ts - origin on the banding rule's clock: [0,180), [180,480),
    [480,900] s -- the last band is closed at 900 so that a notification exactly at window_ts
    (TTE = 900 s) is banded."  Under V the arithmetic is in milliseconds (1000*end_ts - origin_ms)
    against the band edges scaled by 1000.
    """
    if end_ts is None or origin is None:
        return UNDEFINED
    scale = clock_scale(clock)
    return _band(end_ts * scale - origin, CONTRACT["tte_bands_s"], scale)


def silence_stats(ob_receipt: OrderedBooks, wts, end_ts):
    """Section 4.3 observation-silence exclusion for one (window, leg): "coverage is evaluated over the
    whole nominal interval [window_ts, end_ts) on receipt time, edges included: if the first genuine
    book row of the leg is later than window_ts + 60 s, or the last is earlier than end_ts - 60 s, or
    any two rows consecutive in receipt-time order (ties by source sequence, never file order) are more
    than 60 s apart, or the leg has no genuine row at all, the window is excluded
    (observation_silence)".  Uses the receipt-ordered genuine books (clock order, never file order)."""
    thr = CONTRACT["observation_silence_s"]
    if end_ts is None:
        return {"rows_in_interval": 0, "first_gap_s": None, "longest_gap_s": None, "trailing_gap_s": None,
                "breach": True, "note": "nominal interval undefined"}
    span = end_ts - wts
    stamps = ob_receipt.stamps
    i0 = bisect.bisect_left(stamps, wts)          # first genuine row at or after window_ts
    i1 = bisect.bisect_left(stamps, end_ts)       # rows strictly before end_ts
    n_in = i1 - i0
    if n_in == 0:                                 # no genuine row at all -> excluded
        return {"rows_in_interval": 0, "first_gap_s": span, "longest_gap_s": span, "trailing_gap_s": span,
                "breach": True}
    first_gap = stamps[i0] - wts                  # leading edge
    trailing = end_ts - stamps[i1 - 1]            # trailing edge
    longest = 0.0
    prev = stamps[i0]
    for i in range(i0 + 1, i1):                   # consecutive rows in receipt-time order (ties by sequence)
        d = stamps[i] - prev
        if d > longest:
            longest = d
        prev = stamps[i]
    breach = first_gap > thr or trailing > thr or longest > thr     # strictly more than 60 s
    return {"rows_in_interval": n_in, "first_gap_s": first_gap, "longest_gap_s": longest,
            "trailing_gap_s": trailing, "breach": breach}


# --------------------------------------------------------------------------
# section 4.3 -- strict lifecycle validators (A5, A12) and the reap allowance diagnostic
# --------------------------------------------------------------------------
def reap_counter_problems(counters):
    """Section 4.3 (Ruling QMS #85, A5): the five window_reap counters "(logged, rej_token, rej_field,
    no_txhash, inv_field) are non-negative integers -- booleans, strings, negatives and missing counters
    are invalid, not reconciled".  Returns the names of the counters that are not a non-negative int
    (a bool is rejected although it is an int subclass; a missing key too); all five when `counters`
    is not a JSON object.  An empty list means every counter is in its domain."""
    if not isinstance(counters, dict):
        return list(REAP_COUNTER_KEYS)
    bad = []
    for k in REAP_COUNTER_KEYS:
        v = counters.get(k)
        if not is_strict_int(v) or v < 0:
            bad.append(k)
    return bad


def reap_emission_allowance(end_ts, linger_s, discovery_poll_s):
    """NOMINAL DIAGNOSTIC ALLOWANCE for a window_reap -- never a guaranteed deadline.

    The recorder logs window_reap from its discovery tick (recorder_v3_proposed.py, build pin
    7ecf436b..., RollingManager.tick step 4, lines 738-741: ``if now > feed.mkt["end_ts"] +
    self.linger_s`` ... ``"ev": "window_reap"``); ticks run only when ``now >= next_discovery`` with
    ``next_discovery = now + a.discovery_poll_s`` (Recorder.run lines 870-874) inside a 0.25 s wait loop
    (line 901, ``self._stop.wait(0.25)``).  The nominal allowance is therefore
    end_ts + linger_s + discovery_poll_s + 0.25 s, with linger_s and discovery_poll_s read from the
    session_start header.  Auditor (QMS #85): "The nominal reap timing allowance is a diagnostic, not a
    guaranteed deadline: discovery HTTP/tick runtime is unbounded."  A reap after it is reported as a
    diagnostic, never as a defect, and a missing reap is never inferred from it.  Returns None when any
    input is not a finite non-bool number.
    """
    if not all(is_finite_number(x) for x in (end_ts, linger_s, discovery_poll_s)):
        return None
    return end_ts + linger_s + discovery_poll_s + CONTRACT["recorder_main_loop_wait_s"]


WindowIdentity = namedtuple("WindowIdentity", "valid cid window_ts end_ts end_ts_source slug span tokens_up_dn "
                                              "n_feed_starts reasons")
IDENTITY_FIELDS = ("window_ts", "end_ts", "slug", "span", "tokens_up_dn")


def _identity_field_problems(fs):
    """Domain problems of one feed_start's identity fields (A12 "invalid identity")."""
    bad = []
    wts = fs.get("window_ts")
    if not (is_strict_int(wts) and wts >= 0):
        bad.append("invalid_window_ts")
    end = fs.get("end_ts")
    if not is_finite_number(end):
        bad.append("invalid_end_ts")
    span = fs.get("span")
    if not (is_strict_int(span) and span > 0):
        bad.append("invalid_span")
    slug = fs.get("slug")
    if not (isinstance(slug, str) and slug):
        bad.append("invalid_slug")
    if not tokens_pair_valid(fs.get("tokens_up_dn")):
        bad.append("invalid_tokens_up_dn")
    return bad


def _identity_value_key(v):
    """Comparison key of one identity field value: numbers by numeric value (1789604100 and 1789604100.0
    agree), booleans kept apart from numbers (true never equals 1), lists element-wise, else the literal."""
    if isinstance(v, bool):
        return ("bool", v)
    if isinstance(v, (int, float)):
        return ("num", float(v))
    if isinstance(v, list):
        return ("list", tuple(_identity_value_key(x) for x in v))
    return ("other", repr(v))


def _m15_problems(wts, span, slug, end_ts=None):
    """Why an (otherwise valid) identity is not unambiguously m15: span must be CONTRACT m15_span_min,
    the slug the recorder's m15 slug of window_ts, and (when given) end_ts = window_ts + 60*span."""
    bad = []
    if span != CONTRACT["m15_span_min"]:
        bad.append("span_not_m15")
    if slug != f"{CONTRACT['m15_slug_prefix']}{wts}":
        bad.append("slug_not_m15_of_window_ts")
    if end_ts is not None and end_ts != wts + CONTRACT["seconds_per_minute"] * span:
        bad.append("end_ts_not_window_ts_plus_span")
    return bad


def validate_window_identity(cid, feed_starts, row_identities=()):
    """Section 4.3, Ruling (QMS #85, A12): "A window's identity (cid, window_ts, end_ts, slug, span, token
    pair) comes from validated discovery (feed_start). Conflicting repeated discovery metadata or an
    invalid identity excludes the window (identity_conflict); it is never resolved by choosing one record.
    end_ts may fall back to window_ts + 60*span from the rows only when the identity is validated and
    unambiguously m15; otherwise the window is excluded."

    `feed_starts`    EVERY feed_start record of the cid in the input (dicts with the identity fields)
    `row_identities` the (wts, span, slug) tuples carried by the cid's PM_BOOK / PM_TRADE rows (an
                     iterable or a Counter of them)
    With feed_starts: every record must have valid fields (window_ts non-bool int >= 0, end_ts finite,
    span non-bool int > 0, slug non-empty string, tokens_up_dn a list of two distinct canonical uint256
    decimals); all records must agree on every identity field (conflicts are named per field); the
    agreed identity must be m15 (span 15, slug btc-updown-15m-<window_ts>, end_ts = window_ts + 60*span);
    and the rows' (wts, span, slug) must equal it.  Without any feed_start: the rows must carry exactly
    one (wts, span, slug) tuple that is valid and unambiguously m15; then end_ts = window_ts + 60*span
    (end_ts_source "rows_fallback_m15") and the token pair is unknown (None).
    Returns a WindowIdentity; `valid` is False whenever `reasons` is non-empty.
    """
    reasons = []
    recs = list(feed_starts)
    rows = list(row_identities.keys()) if isinstance(row_identities, Counter) else list(row_identities)
    rows = list(dict.fromkeys(_hashable(r) for r in rows))    # distinct, first-seen order
    if recs:
        for fs in recs:
            for p in _identity_field_problems(fs):
                if p not in reasons:
                    reasons.append(p)
        for field in IDENTITY_FIELDS:                         # conflicting repeated discovery metadata
            vals = {_identity_value_key(fs.get(field)) for fs in recs}
            if len(vals) > 1:
                reasons.append(f"conflicting_{field}")
        if reasons:
            return WindowIdentity(False, cid, None, None, None, None, None, None, len(recs), tuple(reasons))
        fs = recs[0]                                          # all records agree: any one states the identity
        wts, end, span, slug = fs["window_ts"], float(fs["end_ts"]), fs["span"], fs["slug"]
        reasons.extend(_m15_problems(wts, span, slug, end))
        for r in rows:
            if r != (wts, span, slug):
                reasons.append("rows_conflict_with_discovery")
                break
        if reasons:
            return WindowIdentity(False, cid, None, None, None, None, None, None, len(recs), tuple(reasons))
        return WindowIdentity(True, cid, wts, end, "feed_start", slug, span, tuple(fs["tokens_up_dn"]),
                              len(recs), ())
    # no feed_start in the input: the m15 fallback from the rows' own identity fields
    if not rows:
        return WindowIdentity(False, cid, None, None, None, None, None, None, 0, ("no_identity_evidence",))
    if len(rows) > 1:
        return WindowIdentity(False, cid, None, None, None, None, None, None, 0, ("conflicting_row_identity",))
    r = rows[0]
    if not (isinstance(r, tuple) and len(r) == 3):
        return WindowIdentity(False, cid, None, None, None, None, None, None, 0, ("invalid_row_identity",))
    wts, span, slug = r
    if not (is_strict_int(wts) and wts >= 0):
        reasons.append("invalid_window_ts")
    if not (is_strict_int(span) and span > 0):
        reasons.append("invalid_span")
    if not (isinstance(slug, str) and slug):
        reasons.append("invalid_slug")
    if not reasons:
        reasons.extend(_m15_problems(wts, span, slug))
    if reasons:
        return WindowIdentity(False, cid, None, None, None, None, None, None, 0, tuple(reasons))
    end = float(wts + CONTRACT["seconds_per_minute"] * span)
    return WindowIdentity(True, cid, wts, end, "rows_fallback_m15", slug, span, None, 0, ())


# --------------------------------------------------------------------------
# input files and the session ledger (A4, A6)
# --------------------------------------------------------------------------
InputFile = namedtuple("InputFile", "path name session_id sha256", defaults=(None,))


def recorder_file_key(f):
    """Section 4.2: "files are ordered chronologically by session id and then by the date in the file
    name (never by hash)".  The name must be recorder_<session>_<YYYYMMDD>.jsonl[.gz] and its session
    must equal the file's recorded session id."""
    m = RECORDER_NAME_RE.match(str(f.name))
    if not m:
        raise ValueError(f"not a recorder file name: {f.name!r}")
    if m.group(1) != str(f.session_id):
        raise ValueError(f"file {f.name!r}: session id {f.session_id!r} differs from the name's {m.group(1)!r}")
    return (_sid_order(m.group(1)), m.group(2))


def contract_file_order(files):
    """The files in contract order (session id, then file-name date)."""
    return sorted(files, key=recorder_file_key)


def require_contract_order(files):
    """Refuse input that is not in contract order or lists a file twice."""
    keys = [recorder_file_key(f) for f in files]
    if keys != sorted(keys):
        raise ValueError("input files are not in contract order (session id, then file-name date): "
                         + ", ".join(str(f.name) for f in files))
    if len({str(f.name) for f in files}) != len(files):
        raise ValueError("an input file is listed twice")


class SessionLedger:
    """Session membership, receipt-time extrema and lifecycle-evidenced boundaries.

    Built from the session_start / session_stop rows and the recorded session id of each file (a
    row's session is the session id of the file it is in).  Ruling (QMS #85, A6): "A session boundary
    is a recorded session transition established by lifecycle evidence: the session_stop of one
    recorder session and the session_start of the next ... The last observation of a session, the end
    of the selected input files, and daily file rotation are never boundaries; exhausting the selected
    input is not session termination."  boundaries() therefore exposes a boundary ONLY where a
    session_stop of a session is followed by the session_start of the next session (the next session id
    among the sessions known to the ledger -- `session_files` plus those read).
    Ruling (QMS #85, A4): extrema(sid) are the receipt-time extrema of the rows read, with provenance
    "full_session" when every file listed for the session in `session_files` was read, else
    "selected_context" (also when no listing was given).  Extrema do not prove continuous coverage.
    """

    def __init__(self, session_files=None):
        self.session_files = {str(k): list(v) for k, v in (session_files or {}).items()}
        self.files_read = defaultdict(list)
        self.min_t = {}
        self.max_t = {}
        self.n_rows_with_t = Counter()
        self.previous_t = {}
        self.t_backsteps = Counter()
        self.starts = defaultdict(list)           # sid -> [(t, (file index, line), row)]
        self.stops = defaultdict(list)
        self.header_sid_mismatch = Counter()

    def note_file(self, sid, name):
        self.files_read[str(sid)].append(str(name))

    def note_t(self, sid, t):
        sid = str(sid)
        self.n_rows_with_t[sid] += 1
        if sid in self.previous_t and t < self.previous_t[sid]:
            self.t_backsteps[sid] += 1
        self.previous_t[sid] = t
        if sid not in self.min_t or t < self.min_t[sid]:
            self.min_t[sid] = t
        if sid not in self.max_t or t > self.max_t[sid]:
            self.max_t[sid] = t

    def note_lifecycle(self, sid, ev, t, row_id, row):
        sid = str(sid)
        tf = float(t) if is_finite_number(t) else None
        if ev == "session_start":
            self.starts[sid].append((tf, row_id, row))
        elif ev == "session_stop":
            self.stops[sid].append((tf, row_id, row))
        else:
            raise ValueError(f"not a lifecycle event: {ev!r}")
        rs = row.get("session_id")
        if rs is not None and str(rs) != sid:
            self.header_sid_mismatch[sid] += 1

    def session_ids(self):
        ids = set(self.session_files) | set(self.files_read) | set(self.starts) | set(self.stops)
        return sorted(ids, key=_sid_order)

    def provenance(self, sid):
        listed = self.session_files.get(str(sid))
        if listed and set(listed) <= set(self.files_read.get(str(sid), ())):
            return "full_session"
        return "selected_context"

    def extrema(self, sid):
        """(first_row_t, last_row_t, provenance) of a session on receipt time (A4)."""
        sid = str(sid)
        return self.min_t.get(sid), self.max_t.get(sid), self.provenance(sid)

    def boundaries(self):
        """The lifecycle-evidenced session transitions (A6), in session order."""
        ids = self.session_ids()
        out = []
        for a, b in zip(ids, ids[1:]):
            if self.stops.get(a) and self.starts.get(b):
                stop = self.stops[a][-1]          # the session's last session_stop row
                start = self.starts[b][0]         # the next session's first session_start row
                out.append(SessionBoundary(a, b, stop[0], start[0], stop[1], start[1]))
        return tuple(out)

    def header_args(self, sid):
        """The `args` object of the session's first session_start row ({} when absent)."""
        rows = self.starts.get(str(sid))
        if rows and isinstance(rows[0][2].get("args"), dict):
            return rows[0][2]["args"]
        return {}

    def stop_t(self, sid):
        rows = self.stops.get(str(sid))
        return rows[-1][0] if rows else None

    def summary(self):
        out = {}
        for sid in self.session_ids():
            lo, hi, prov = self.extrema(sid)
            out[sid] = {"first_row_t": lo, "last_row_t": hi, "provenance": prov,
                        "files_listed": list(self.session_files.get(sid, [])),
                        "files_read": list(self.files_read.get(sid, [])),
                        "n_rows_with_t": self.n_rows_with_t[sid],
                        "t_backsteps": self.t_backsteps[sid],
                        "n_session_start": len(self.starts.get(sid, [])),
                        "n_session_stop": len(self.stops.get(sid, [])),
                        "stop_t": self.stop_t(sid), "header_session_id_mismatch": self.header_sid_mismatch[sid]}
        return out


# --------------------------------------------------------------------------
# line scanning shared by both passes (A13)
# --------------------------------------------------------------------------
_UNPARSED = object()
_NO_FAST = object()
# The recorder writes json.dumps(payload, separators=(",", ":")) (EventLog.log); "cid" is a top-level key
# of PM_BOOK / PM_TRADE / PM_TRADE_REJECT rows and of feed_start / pm_subscribe / window_open / window_reap
# events, and of nothing nested (verified against recorder_v3_proposed.py).  The regex fast path is used
# only when the line contains exactly one "cid" token whose value is a plain JSON string; every other line
# is fully parsed.  PM_TRADE_REJECT lines are always parsed (their cid may come from raw.market).
_CID_RE = re.compile(rb'"cid"\s*:\s*"([^"\\]*)"')


def _parse(raw):
    try:
        o = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    return o if isinstance(o, dict) else None


def row_cid(o):
    """The window (cid) a parsed row belongs to: its top-level `cid` string; for a PM_TRADE_REJECT
    without one, raw.market (as task7_gm_measurement.py and task7_quality_report.py).  None otherwise."""
    cid = o.get("cid")
    if cid is None and o.get("src") == "PM_TRADE_REJECT" and isinstance(o.get("raw"), dict):
        cid = o["raw"].get("market")
    return cid if isinstance(cid, str) else None


def _fast_cid(raw):
    if b"PM_TRADE_REJECT" in raw:
        return _NO_FAST
    n = raw.count(b'"cid"')
    if n == 0:
        return None
    if n > 1:
        return _NO_FAST
    m = _CID_RE.search(raw)
    if m is None:
        return _NO_FAST
    try:
        return m.group(1).decode("utf-8")
    except UnicodeDecodeError:
        return _NO_FAST


def line_cid(raw, parsed=_UNPARSED):
    """The cid a raw line is attributed to, identically in the index pass and the stream pass: the
    regex fast path (exactly one "cid" token with a plain string value, not a PM_TRADE_REJECT line),
    else row_cid() of the parsed line (None for a malformed line)."""
    c = _fast_cid(raw)
    if c is not _NO_FAST:
        return c
    o = _parse(raw) if parsed is _UNPARSED else parsed
    return row_cid(o) if o is not None else None


class _DigestReader(io.RawIOBase):
    """Hash the actual compressed input bytes read, without a second open/TOCTOU gap."""

    def __init__(self, source):
        self.source = source
        self.digest = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, buffer):
        n = self.source.readinto(buffer)
        if n:
            self.digest.update(memoryview(buffer)[:n])
        return n


@contextmanager
def _open_lines(path, expected_sha256=None):
    """At EOF, a supplied raw-byte pin must match the bytes consumed by this pass.

    A mismatch refuses the caller's run before publication. This is an accidental
    mutation guard, not protection against someone changing Python code in process.
    """
    with open(path, "rb") as source:
        reader = _DigestReader(source)
        with io.BufferedReader(reader) as buffered:
            stream = gzip.GzipFile(fileobj=buffered, mode="rb") if str(path).endswith(".gz") else buffered
            try:
                yield stream
                # Consume any unread raw trailer before checking the compressed-file pin.
                while buffered.read(1 << 20):
                    pass
                if expected_sha256 is not None and reader.digest.hexdigest() != expected_sha256:
                    raise IncompleteInput(f"input bytes differ from verified sha256: {path}")
            finally:
                if stream is not buffered:
                    stream.close()


class RowIndex:
    """Result of index_last_rows: `last` maps every cid to the (file index, 1-based line number) of its
    LAST row of any kind; `ledger` is the SessionLedger; `n_lines[i]` the line count of file i."""
    __slots__ = ("file_names", "last", "ledger", "n_lines", "stats")

    def __init__(self, file_names, last, ledger, n_lines, stats):
        self.file_names = file_names
        self.last = last
        self.ledger = ledger
        self.n_lines = n_lines
        self.stats = stats


def index_last_rows(files, session_files=None) -> RowIndex:
    """Ruling (QMS #85, A13): "An implementation either processes the complete per-window input (for
    example after an index pass that locates each window's last row) or refuses the run".

    Cheap first pass over `files` (InputFile records, contract order) in file-then-line order.  For every
    cid it records the (file index, line number) of its LAST row of any kind carrying that cid.  The cid
    is read with a regex on the raw line where possible (see _CID_RE: exactly one "cid" token with a plain
    string value). Every line is parsed before contributing any session coverage.
    The same pass builds the SessionLedger (A4, A6): session_start / session_stop
    rows and receipt-time extrema of valid parsed objects with finite `t` only.
    `session_files` ({sid: [names]}, the archive's
    complete listing per session) decides the extrema provenance.
    """
    files = list(files)
    require_contract_order(files)
    ledger = SessionLedger(session_files)
    last = {}
    n_lines = []
    stats = Counter()
    for fi, f in enumerate(files):
        sid = str(f.session_id)
        ledger.note_file(sid, f.name)
        n = 0
        with _open_lines(f.path, f.sha256) as fh:
            for ln, raw in enumerate(fh, 1):
                n += 1
                o = _parse(raw)
                cid = _fast_cid(raw)
                if cid is _NO_FAST:
                    cid = row_cid(o) if o is not None else None
                    stats["cid_parsed"] += 1
                else:
                    stats["cid_regex"] += 1
                t = o.get("t") if o is not None else None
                if is_finite_number(t):
                    ledger.note_t(sid, float(t))
                if b"session_st" in raw:
                    if o is not None and o.get("ev") in LIFECYCLE_EVENTS:
                        ledger.note_lifecycle(sid, o["ev"], o.get("t"), (fi, ln), o)
                if o is None:
                    stats["malformed_lines_among_parsed"] += 1
                if cid is not None:
                    last[cid] = (fi, ln)
        n_lines.append(n)
    return RowIndex([str(f.name) for f in files], last, ledger, n_lines, stats)


# --------------------------------------------------------------------------
# complete per-window input (A13)
# --------------------------------------------------------------------------
class CompleteWindow:
    """Every row of one window (cid) in the input, collected by iter_complete_windows.

    books                 leg -> PM_BOOK rows in source order (keepalives and anomalies included; each row
                          trimmed to t, exch, bid, ask, leg, sid, id=(file index, line), seq, and k if present)
    trades                PM_TRADE rows in source order (t, exch, side, leg, sid, id, seq, tx, inv, px, sz)
    feed_starts           every feed_start of the cid (identity fields, sid, id, t)
    reaps                 every window_reap of the cid (sid, id, seq, t, trades = the raw counters object)
    row_identities        Counter of the (wts, span, slug) carried by PM_BOOK / PM_TRADE rows
    observation_sessions  sessions that contributed PM rows (PM_BOOK, PM_TRADE, PM_TRADE_REJECT), in order
    pm_rows_by_session    PM rows per session; trade_rows_by_session, null_tx_by_session, inv_by_session and
                          rejects_by_session (sid -> why -> rows) are the reap reconciliation counts
    lifecycle_counts      other events carrying the cid: (ev, sid) -> rows
    other_counts          other rows carrying the cid
    n_rows, n_malformed_lines, first_row, last_row (ids), last_row_t (receipt t of the last row or None),
    max_row_t             receipt-time maximum over the window's rows
    identity              validate_window_identity(...) of the window (A12)
    late                  diagnostics of rows recorded late (books and trades separately): receipt t after
                          end_ts + 302 s (302 = max clock horizon + freshness cap), after the window's first
                          reap in stream order, and after the stream had passed end_ts + 302 s on BOTH clocks
                          (the former E1 finalisation rule -- what a delay assumption would have dropped);
                          last_row_t_minus_end_ts and max_row_t_minus_end_ts
    """
    __slots__ = ("cid", "books", "trades", "feed_starts", "reaps", "row_identities", "observation_sessions",
                 "pm_rows_by_session", "trade_rows_by_session", "null_tx_by_session", "inv_by_session",
                 "rejects_by_session", "lifecycle_counts", "other_counts", "n_rows", "n_malformed_lines",
                 "first_row", "last_row", "last_row_t", "max_row_t", "identity", "late")


class _WindowBuffer:
    __slots__ = ("w", "_kind", "_t", "_seq", "_smt", "_smx", "_first_reap_seq")

    def __init__(self, cid):
        w = CompleteWindow()
        w.cid = cid
        w.books = {}
        w.trades = []
        w.feed_starts = []
        w.reaps = []
        w.row_identities = Counter()
        w.observation_sessions = []
        w.pm_rows_by_session = Counter()
        w.trade_rows_by_session = Counter()
        w.null_tx_by_session = Counter()
        w.inv_by_session = Counter()
        w.rejects_by_session = defaultdict(Counter)
        w.lifecycle_counts = Counter()
        w.other_counts = Counter()
        w.n_rows = 0
        w.n_malformed_lines = 0
        w.first_row = None
        w.last_row = None
        w.last_row_t = None
        w.max_row_t = None
        w.identity = None
        w.late = None
        self.w = w
        self._kind, self._t, self._seq, self._smt, self._smx = [], [], [], [], []
        self._first_reap_seq = None

    def _observation(self, sid):
        w = self.w
        if sid not in w.pm_rows_by_session:
            w.observation_sessions.append(sid)
        w.pm_rows_by_session[sid] += 1

    def add(self, o, sid, row_id, seq, smax_t, smax_x):
        w = self.w
        w.n_rows += 1
        if w.first_row is None:
            w.first_row = row_id
        w.last_row = row_id
        if o is None:                                 # malformed line attributed by the regex fast path
            w.n_malformed_lines += 1
            w.last_row_t = None
            return
        t = o.get("t")
        tf = float(t) if is_finite_number(t) else None
        w.last_row_t = tf
        if tf is not None and (w.max_row_t is None or tf > w.max_row_t):
            w.max_row_t = tf
        src = o.get("src")
        if src == "PM_BOOK":
            self._observation(sid)
            leg = _hashable(o.get("leg"))
            w.row_identities[_hashable((o.get("wts"), o.get("span"), o.get("slug")))] += 1
            row = {"t": t, "exch": o.get("exch"), "bid": o.get("bid"), "ask": o.get("ask"), "leg": leg,
                   "sid": sid, "id": row_id, "seq": seq}
            if "k" in o:
                row["k"] = o["k"]
            w.books.setdefault(leg, []).append(row)
            self._note_late(0, tf, seq, smax_t, smax_x)
        elif src == "PM_TRADE":
            self._observation(sid)
            w.row_identities[_hashable((o.get("wts"), o.get("span"), o.get("slug")))] += 1
            w.trade_rows_by_session[sid] += 1
            if o.get("tx") is None:
                w.null_tx_by_session[sid] += 1
            if "inv" in o:
                w.inv_by_session[sid] += 1
            w.trades.append({"t": t, "exch": o.get("exch"), "side": o.get("side"), "leg": _hashable(o.get("leg")),
                             "wts": o.get("wts"),
                             "sid": sid, "id": row_id, "seq": seq, "tx": o.get("tx"), "inv": "inv" in o,
                             "px": o.get("px"), "sz": o.get("sz")})
            self._note_late(1, tf, seq, smax_t, smax_x)
        elif src == "PM_TRADE_REJECT":
            self._observation(sid)
            w.rejects_by_session[sid][str(o.get("why"))] += 1
        elif src is not None:
            w.other_counts[f"src:{src}"] += 1
        else:
            ev = o.get("ev")
            if ev == "feed_start":
                fs = {k: o.get(k) for k in IDENTITY_FIELDS}
                fs.update({"sid": sid, "id": row_id, "t": t})
                w.feed_starts.append(fs)
            elif ev == "window_reap":
                w.reaps.append({"sid": sid, "id": row_id, "seq": seq, "t": t, "trades": o.get("trades")})
                if self._first_reap_seq is None:
                    self._first_reap_seq = seq
            elif ev is not None:
                w.lifecycle_counts[(str(ev), sid)] += 1
            else:
                w.other_counts["unclassified"] += 1

    def _note_late(self, kind, tf, seq, smax_t, smax_x):
        self._kind.append(kind)
        self._t.append(tf)
        self._seq.append(seq)
        self._smt.append(smax_t)
        self._smx.append(smax_x)

    def complete(self) -> CompleteWindow:
        w = self.w
        w.rejects_by_session = {sid: Counter(c) for sid, c in w.rejects_by_session.items()}
        w.identity = validate_window_identity(w.cid, w.feed_starts, w.row_identities)
        names = ("books", "trades")
        late = {"margin_s": max(CONTRACT["clock_horizons_s"]) + CONTRACT["freshness_cap_s"],
                "after_end_plus_margin": None, "after_reap": {n: 0 for n in names},
                "after_stream_passed_end_plus_margin": None,
                "last_row_t_minus_end_ts": None, "max_row_t_minus_end_ts": None}
        for kind, seq in zip(self._kind, self._seq):
            if self._first_reap_seq is not None and seq > self._first_reap_seq:
                late["after_reap"][names[kind]] += 1
        if w.identity.valid:
            end = w.identity.end_ts
            thr = end + late["margin_s"]
            thr_x = thr * CONTRACT["venue_ms_per_s"]
            a = {n: 0 for n in names}
            s = {n: 0 for n in names}
            for kind, tf, smt, smx in zip(self._kind, self._t, self._smt, self._smx):
                if tf is not None and tf > thr:
                    a[names[kind]] += 1
                if smt >= thr and smx >= thr_x:       # E1 would already have finalised the window
                    s[names[kind]] += 1
            late["after_end_plus_margin"] = a
            late["after_stream_passed_end_plus_margin"] = s
            if w.last_row_t is not None:
                late["last_row_t_minus_end_ts"] = w.last_row_t - end
            if w.max_row_t is not None:
                late["max_row_t_minus_end_ts"] = w.max_row_t - end
        w.late = late
        self._kind = self._t = self._seq = self._smt = self._smx = None
        return w


def iter_complete_windows(files, index: RowIndex, stats=None):
    """Ruling (QMS #85, A13): "No maximum arrival delay is assumed: a window's endpoints and exclusions
    are computed only after every row of that window in the admitted input has been read."

    Streaming generator over the same `files` as `index` (file-then-line order).  Each row carrying a
    cid is buffered in its window; a CompleteWindow is yielded exactly when the stream passes that cid's
    last row (index.last), so every row of the window in the input is included however late it was
    recorded, and memory is bounded by real behaviour (a window is held from its first to its last row).
    Refusal, never silent dropping: IncompleteInput is raised when a row of an already yielded cid
    appears, when the regex attribution and the parsed row disagree, when a file's line count differs
    from the index pass, or when a window is still open at the end.  `stats` (a Counter, optional)
    receives stream counts (lines, malformed lines, PM_TRADE rows without a window).
    """
    files = list(files)
    if [str(f.name) for f in files] != list(index.file_names):
        raise ValueError("iter_complete_windows needs the same files, in the same order, as the index pass")
    if stats is None:
        stats = Counter()
    due = defaultdict(list)
    for cid, pos in index.last.items():
        due[pos].append(cid)
    open_ = {}
    done = set()
    seq = 0
    smax_t = -math.inf                                # stream maxima BEFORE the current row (both clocks)
    smax_x = -math.inf
    for fi, f in enumerate(files):
        sid = str(f.session_id)
        n = 0
        with _open_lines(f.path, f.sha256) as fh:
            for ln, raw in enumerate(fh, 1):
                n += 1
                seq += 1
                stats["lines"] += 1
                o = _parse(raw)
                cid = line_cid(raw, o)
                if o is None:
                    stats["malformed_lines"] += 1
                elif row_cid(o) != cid:
                    raise IncompleteInput(f"{f.name} line {ln}: regex cid {cid!r} differs from parsed cid "
                                          f"{row_cid(o)!r}; the index cannot be trusted")
                if cid is not None:
                    if cid in done:                   # A13: a later relevant row -> refuse, never drop
                        raise IncompleteInput(f"{f.name} line {ln}: row of window {cid} after the window was "
                                              f"finalised at its indexed last row {index.last.get(cid)}")
                    buf = open_.get(cid)
                    if buf is None:
                        buf = open_[cid] = _WindowBuffer(cid)
                    buf.add(o, sid, (fi, ln), seq, smax_t, smax_x)
                elif o is not None and o.get("src") == "PM_TRADE":
                    stats["pm_trade_rows_without_window"] += 1
                if o is not None:
                    t = o.get("t")
                    if is_finite_number(t) and t > smax_t:
                        smax_t = float(t)
                    if o.get("src") is not None:
                        x = o.get("exch")
                        if is_finite_number(x) and x > smax_x:
                            smax_x = float(x)
                for c in due.pop((fi, ln), ()):
                    buf = open_.pop(c, None)
                    if buf is None:
                        raise IncompleteInput(f"{f.name} line {ln}: indexed last row of {c} carries no row of it")
                    done.add(c)
                    yield buf.complete()
        expected = index.n_lines[fi] if fi < len(index.n_lines) else None
        if n != expected:
            raise IncompleteInput(f"{f.name}: {n} lines now, {expected} in the index pass; the input changed")
    if open_ or due:
        raise IncompleteInput(f"windows still open at the end of the input: {sorted(open_)[:5]} "
                              f"(index positions not reached: {sorted(due)[:5]})")


# --------------------------------------------------------------------------
# per-window evaluation (revision-free) -- sections 4.1-4.3
# --------------------------------------------------------------------------
def _reap_rows(window: CompleteWindow, sid):
    """The session's row counts that its window_reap counters must equal (A5)."""
    rej = window.rejects_by_session.get(sid, {})
    return {"logged": window.trade_rows_by_session.get(sid, 0),
            "rej_token": rej.get("token", 0),
            "rej_field": rej.get("field", 0),
            "no_txhash": window.null_tx_by_session.get(sid, 0),
            "inv_field": window.inv_by_session.get(sid, 0)}


def _session_args(session_args, ledger, sid):
    if session_args is not None:
        a = session_args.get(sid) or {}
    else:
        a = ledger.header_args(sid)
    return a.get("linger_s"), a.get("discovery_poll_s")


def evaluate_window(window: CompleteWindow, ledger: SessionLedger, session_args=None):
    """The revision-free section-4 evaluation of one complete window.

    Window level (section 4.3; flags overlap and each is reported; True / False, or None when it cannot
    be determined because the window's identity is invalid -- the window is then excluded by
    identity_conflict):
      identity_conflict    A12: the identity is not validated (validate_window_identity).
      session_boundary     "a window is boundary-affected iff any of its nominal interval, on receipt time,
                           lies outside a single session's [first_row_t, last_row_t], or its observations are
                           split across sessions, or its required reap is missing, duplicated or
                           unreconciled"; A4: the extrema come from the ledger with their provenance; A5:
                           "The required reap is exactly one window_reap from the single session that
                           contributed the window's rows, whose five counters ... are non-negative integers
                           ... equal to that session's row counts."  Sub-reasons in
                           CONTRACT["session_boundary_reasons"].  A reap from a session that contributed no
                           row is not the required reap: it is listed under reaps["foreign"] and does not
                           by itself set the flag.
      cutover              "The window containing 2026-09-16 10:40:27Z is excluded (cutover)."
      observation_silence  per leg in clock order (silence_stats).
    Notification level, per rule R / V: ts_missing, outside_nominal ("its origin on the rule's clock lies
    in [window_ts, end_ts)"), the baseline Endpoint (mid, spread), the seven horizon Endpoints,
    pre_window_reference, retrospective (V), era, the price and TTE bands under own banding; per
    notification the contract inversion_present and the R banding labels used by rule_common.  The
    boundaries passed to the path rule are ledger.boundaries() only (A6).  Endpoints and mids are
    returned; no difference of mids is ever formed.  `session_args` ({sid: {"linger_s", "discovery_poll_s"}})
    feed only the nominal reap allowance diagnostic; by default they come from the session_start headers.
    """
    ident = window.identity if window.identity is not None else validate_window_identity(
        window.cid, window.feed_starts, window.row_identities)
    valid = ident.valid
    wts, end = (ident.window_ts, ident.end_ts) if valid else (None, None)
    boundaries = ledger.boundaries()

    legs = list(LEGS) + [leg for leg in window.books if leg not in LEGS]
    ordered = {(leg, r): ordered_books(window.books.get(leg, []), r) for leg in legs for r in RULES}
    empty = {r: OrderedBooks(r) for r in RULES}
    book_counts = {}
    for leg in legs:
        obr, obv = ordered[(leg, "R")], ordered[(leg, "V")]
        book_counts[leg] = {"rows": len(window.books.get(leg, [])), "genuine": obr.n_genuine,
                            "keepalive": obr.n_keepalive, "keepalive_anomaly": obr.n_keepalive_anomaly,
                            "unorderable_R": obr.n_unorderable, "unorderable_V": obv.n_unorderable}

    # ---- session_boundary (section 4.3, A4/A5)
    sb_reasons = []
    interval_undetermined = False
    sids = list(window.observation_sessions)
    detail = {"observation_sessions": sids, "session_extrema": None, "reap_rows": None,
              "reap_invalid_counters": [], "reap_mismatched_counters": []}
    reaps_info = {"contributing": [], "foreign": []}
    if not sids:
        sb_reasons.append("no_observations")
    elif len(sids) > 1:
        sb_reasons.append("observations_split_across_sessions")      # section 4.3 "split across sessions"
    else:
        sid = sids[0]
        lo, hi, prov = ledger.extrema(sid)
        detail["session_extrema"] = {"session_id": sid, "first_row_t": lo, "last_row_t": hi, "provenance": prov}
        if not valid:
            interval_undetermined = True                              # no nominal interval to compare
        elif lo is None or hi is None or not (lo <= wts and end <= hi):
            sb_reasons.append("interval_outside_session_span")       # nominal interval outside the extrema
        own = [r for r in window.reaps if r["sid"] == sid]
        rows = _reap_rows(window, sid)
        detail["reap_rows"] = rows
        if len(own) == 0:
            sb_reasons.append("reap_missing")                         # required reap missing
        elif len(own) > 1:
            sb_reasons.append("reap_duplicated")                      # required reap duplicated
        else:
            counters = own[0]["trades"]
            bad = reap_counter_problems(counters)                     # A5 strict counter domain
            mismatched = [] if bad else [k for k in REAP_COUNTER_KEYS if counters[k] != rows[k]]
            detail["reap_invalid_counters"] = bad
            detail["reap_mismatched_counters"] = mismatched
            if bad or mismatched:
                sb_reasons.append("reap_unreconciled")                # invalid or unequal counters
    contributing = set(sids) if len(sids) == 1 else set()
    for r in window.reaps:
        linger, poll = _session_args(session_args, ledger, r["sid"])
        allowance = reap_emission_allowance(end, linger, poll) if valid else None
        info = {"session_id": r["sid"], "id": r["id"], "t": r["t"],
                "invalid_counters": reap_counter_problems(r["trades"]),
                "nominal_allowance_t": allowance,
                "after_nominal_allowance": (r["t"] > allowance) if (allowance is not None
                                                                     and is_finite_number(r["t"])) else None}
        reaps_info["contributing" if r["sid"] in contributing else "foreign"].append(info)
    if "reap_missing" in sb_reasons:
        sid = sids[0]
        linger, poll = _session_args(session_args, ledger, sid)
        allowance = reap_emission_allowance(end, linger, poll) if valid else None
        stop = ledger.stop_t(sid)
        detail["missing_reap_nominal_allowance_t"] = allowance
        detail["session_stop_before_nominal_allowance"] = (stop <= allowance) if (
            stop is not None and allowance is not None) else None
    if sb_reasons:
        session_boundary = True
    elif interval_undetermined:
        session_boundary = None
    else:
        session_boundary = False

    # ---- cutover and observation silence (section 4.3)
    if valid:
        cut = CONTRACT["cutover_receipt_s"]
        cutover = wts <= cut < end
        silence = {leg: silence_stats(ordered[(leg, "R")], wts, end) for leg in LEGS}
        observation_silence = any(silence[leg]["breach"] for leg in LEGS)
    else:
        cutover = None
        silence = None
        observation_silence = None
    flags = {"session_boundary": session_boundary, "cutover": cutover,
             "observation_silence": observation_silence, "identity_conflict": not valid}
    excluded = any(v is True for v in flags.values())

    # ---- notifications (sections 4.1-4.3), both rules, no revision
    notifications = []
    for tr in window.trades:
        leg = tr["leg"]
        sid = tr["sid"]
        books_r = ordered.get((leg, "R"), empty["R"])
        inv = inversion_present(books_r, tr)                         # preserved under both rules
        receipt_origin = stamp(tr, "R")
        rules = {}
        for r in RULES:
            origin = stamp(tr, r)
            e = {"origin": origin, "ts_missing": origin is None, "outside_nominal": None, "era": None,
                 "evaluated": False, "baseline": None, "horizons": None, "pre_window_reference": None,
                 "retrospective": None, "price_band": UNDEFINED, "tte_band": UNDEFINED}
            rules[r] = e
            if origin is None:                    # section 4.2 binding: unorderable origin -> ts_missing under r
                continue
            e["era"] = era_of(origin, r)
            if not valid:                         # A12: no usable nominal interval; window excluded
                continue
            scale = clock_scale(r)
            w_start, w_end = wts * scale, end * scale
            e["outside_nominal"] = not (w_start <= origin < w_end)   # section 4.3 nominal interval
            books = ordered.get((leg, r), empty[r])
            base = select_baseline(books, origin, r, window_start=w_start,
                                   receipt_origin=receipt_origin if r == "V" else None)
            e["baseline"] = base
            e["evaluated"] = True
            if base.defined:
                e["tte_band"] = tte_band(end, origin, r)
                e["pre_window_reference"] = base.flags["pre_window_reference"]
                if r == "V":
                    e["retrospective"] = base.flags["retrospective"]
                e["price_band"] = price_band(base.mid)
            hz = {}
            for key, (htype, h) in zip(HORIZON_KEYS, HORIZONS):
                if htype == "clock":
                    hz[key] = select_clock_horizon(books, origin, h, r, w_end, boundaries, origin_sid=sid)
                else:
                    hz[key] = select_event_horizon(books, origin, h, r, w_end, boundaries, origin_sid=sid)
            e["horizons"] = hz
        notifications.append({"id": tr["id"], "sid": sid, "side": tr["side"], "leg": leg,
                              "inversion_present": inv, "rules": rules,
                              "rule_common_banding": {"price_band": rules["R"]["price_band"],
                                                      "tte_band": rules["R"]["tte_band"]}})
    return {"cid": window.cid, "identity": ident, "flags": flags, "excluded": excluded,
            "session_boundary_reasons": sb_reasons, "session_boundary_detail": detail,
            "reaps": reaps_info, "silence": silence, "book_counts": book_counts,
            "late": window.late, "n_malformed_lines": window.n_malformed_lines,
            "notifications": notifications}


# --------------------------------------------------------------------------
# the section-4.3 population ledger
# --------------------------------------------------------------------------
def _new_rule_ledger():
    return {
        "archive": 0,
        "flags": {f: 0 for f in EXCLUSION_FLAGS},
        "excluded_union": 0,
        "eligible": 0,
        "baseline_undefined": 0,
        "baseline_undefined_by_reason": {x: 0 for x in PRECEDENCE["baseline"]},
        "baseline_defined": 0,
        "diagnostics": {"inversion_present_archive": {"true": 0, "false": 0, "undetermined": 0},
                        "inversion_present_eligible": {"true": 0, "false": 0, "undetermined": 0},
                        "baseline_ts_tie_notifications": 0, "baseline_ts_tie_rows": 0,
                        "pre_window_reference": 0,
                        "retrospective": {"true": 0, "false": 0, "undetermined": 0},
                        "side_not_buy_sell_eligible": 0, "leg_not_up_dn_eligible": 0},
        "horizons": {key: {"h_defined": 0, "h_undefined": 0,
                           "h_undefined_by_reason": {x: 0 for x in PRECEDENCE[key.split("_")[0]]},
                           "own": 0, "rule_common": 0, "horizon_common": 0}
                     for key in HORIZON_KEYS},
        "horizon_common": 0,
    }


def _tri(v):
    return "undetermined" if v is None else ("true" if v else "false")


def population_counts(evaluations):
    """Section 4.3: "Each table reports, per stratum, the number of notifications in the archive, the
    number carrying each exclusion flag (flags overlap and are reported separately), the size of the
    excluded union, and the number eligible, so that denominators reconcile. Exclusion is at the
    NOTIFICATION level; endpoint rejection (4.2) is reported separately as baseline_undefined /
    h_undefined."  Section 4.5 bases: own (each rule's and horizon's own eligible population),
    rule_common (R- and V-eligible at the same horizon), horizon_common (eligible at all seven horizons
    of one rule).  Primary reasons only (A3).

    Aggregates any iterable of evaluate_window results (unstratified; strata are E1's).  Returns
    {"windows": before/after window exclusions, "rules": {R, V: ledger}, "identities": the checks}.
    Raises RuntimeError unless every identity closes: archive = excluded_union + eligible;
    eligible = baseline_undefined + baseline_defined; baseline_defined = h_undefined + h_defined per
    horizon; each by-reason split sums to its total; windows = excluded + retained.
    """
    windows = {"n_windows": 0, "flags": {f: 0 for f in WINDOW_FLAGS},
               "flags_undetermined": {f: 0 for f in WINDOW_FLAGS}, "excluded_union": 0, "retained": 0,
               "notifications": 0, "notifications_in_excluded_windows": 0, "keepalive_anomaly_rows": 0,
               "session_boundary_reasons": {x: 0 for x in CONTRACT["session_boundary_reasons"]}}
    per = {r: _new_rule_ledger() for r in RULES}
    nh = len(HORIZONS)
    for ev in evaluations:
        wf = ev["flags"]
        windows["n_windows"] += 1
        for f in WINDOW_FLAGS:
            if wf[f] is True:
                windows["flags"][f] += 1
            elif wf[f] is None:
                windows["flags_undetermined"][f] += 1
        for x in ev["session_boundary_reasons"]:
            windows["session_boundary_reasons"][x] += 1
        windows["excluded_union" if ev["excluded"] else "retained"] += 1
        windows["keepalive_anomaly_rows"] += sum(c["keepalive_anomaly"] for c in ev["book_counts"].values())
        for nt in ev["notifications"]:
            windows["notifications"] += 1
            if ev["excluded"]:
                windows["notifications_in_excluded_windows"] += 1
            defined = {r: [False] * nh for r in RULES}
            for r in RULES:
                L = per[r]
                e = nt["rules"][r]
                L["archive"] += 1
                inv = _tri(nt["inversion_present"])
                L["diagnostics"]["inversion_present_archive"][inv] += 1
                on = {"outside_nominal": e["outside_nominal"] is True, "ts_missing": e["ts_missing"] is True}
                for f in WINDOW_FLAGS:
                    on[f] = wf[f] is True
                for f in EXCLUSION_FLAGS:          # overlapping flags, each counted
                    if on[f]:
                        L["flags"][f] += 1
                if any(on.values()):               # the excluded union
                    L["excluded_union"] += 1
                    continue
                L["eligible"] += 1
                L["diagnostics"]["inversion_present_eligible"][inv] += 1
                if nt["side"] not in SIDES:
                    L["diagnostics"]["side_not_buy_sell_eligible"] += 1
                if nt["leg"] not in LEGS:
                    L["diagnostics"]["leg_not_up_dn_eligible"] += 1
                base = e["baseline"]
                if base is None:
                    raise RuntimeError(f"eligible notification {nt['id']} under {r} has no evaluated baseline")
                if base.flags["ts_tie"]:
                    L["diagnostics"]["baseline_ts_tie_notifications"] += 1
                    L["diagnostics"]["baseline_ts_tie_rows"] += base.flags["ts_tie"]
                if not base.defined:
                    L["baseline_undefined"] += 1
                    L["baseline_undefined_by_reason"][base.reason] += 1
                    continue
                L["baseline_defined"] += 1
                if e["pre_window_reference"]:
                    L["diagnostics"]["pre_window_reference"] += 1
                if r == "V":
                    L["diagnostics"]["retrospective"][_tri(e["retrospective"])] += 1
                for hi, key in enumerate(HORIZON_KEYS):
                    ep = e["horizons"][key]
                    H = L["horizons"][key]
                    if ep.defined:
                        H["h_defined"] += 1
                        H["own"] += 1
                        defined[r][hi] = True
                    else:
                        H["h_undefined"] += 1
                        H["h_undefined_by_reason"][ep.reason] += 1
            for hi, key in enumerate(HORIZON_KEYS):
                if all(defined[r][hi] for r in RULES):          # rule_common: R and V at the same horizon
                    for r in RULES:
                        per[r]["horizons"][key]["rule_common"] += 1
            for r in RULES:
                if all(defined[r]):                             # horizon_common: all seven of one rule
                    per[r]["horizon_common"] += 1
                    for key in HORIZON_KEYS:
                        per[r]["horizons"][key]["horizon_common"] += 1
    checks = []

    def check(name, lhs, rhs):
        checks.append({"identity": name, "lhs": lhs, "rhs": rhs, "closed": lhs == rhs})

    check("windows: n_windows = excluded_union + retained", windows["n_windows"],
          windows["excluded_union"] + windows["retained"])
    for r in RULES:
        L = per[r]
        check(f"{r}: archive = excluded_union + eligible", L["archive"], L["excluded_union"] + L["eligible"])
        check(f"{r}: eligible = baseline_undefined + baseline_defined", L["eligible"],
              L["baseline_undefined"] + L["baseline_defined"])
        check(f"{r}: baseline_undefined = sum by reason", L["baseline_undefined"],
              sum(L["baseline_undefined_by_reason"].values()))
        check(f"{r}: archive = notifications", L["archive"], windows["notifications"])
        for key in HORIZON_KEYS:
            H = L["horizons"][key]
            check(f"{r} {key}: baseline_defined = h_undefined + h_defined", L["baseline_defined"],
                  H["h_undefined"] + H["h_defined"])
            check(f"{r} {key}: h_undefined = sum by reason", H["h_undefined"],
                  sum(H["h_undefined_by_reason"].values()))
            check(f"{r} {key}: own = h_defined", H["own"], H["h_defined"])
    open_ = [c for c in checks if not c["closed"]]
    if open_:
        raise RuntimeError("population ledger identities do not close: " + "; ".join(
            f"{c['identity']} ({c['lhs']} != {c['rhs']})" for c in open_))
    return {"windows": windows, "rules": per, "identities": checks}


def merge_population_counts(parts):
    """Sum disjoint notification populations, retaining every closing identity.

    A day-specific population may include only that day's notifications of a complete
    window. Window counts then mean windows represented in that population, not
    distinct windows after summing days. Call population_counts once per whole window
    for the run-level window census.
    """
    import copy

    out = population_counts([])

    def add(a, b):
        for k, v in b.items():
            if isinstance(v, dict):
                add(a[k], v)
            elif isinstance(v, int) and not isinstance(v, bool):
                a[k] += v
            else:
                raise TypeError(f"non-count population value: {k}")

    for p in parts:
        add(out["windows"], p["windows"])
        add(out["rules"], p["rules"])
        if len(out["identities"]) != len(p["identities"]):
            raise ValueError("population identity vocabularies differ")
        for a, b in zip(out["identities"], p["identities"]):
            if a["identity"] != b["identity"] or not b["closed"]:
                raise ValueError("open or incompatible population identity")
            a["lhs"] += b["lhs"]
            a["rhs"] += b["rhs"]
            a["closed"] = a["lhs"] == a["rhs"]
    return copy.deepcopy(out)


__all__ = [
    "CONTRACT", "RULES", "LEGS", "SIDES", "UNDEFINED", "HORIZONS", "HORIZON_KEYS", "PRICE_BAND_LABELS",
    "TTE_BAND_LABELS", "ERA_LABELS", "REAP_COUNTER_KEYS", "EXCLUSION_FLAGS", "WINDOW_FLAGS", "PRECEDENCE",
    "IncompleteInput", "is_number", "is_finite_number", "is_strict_int", "is_uint256_decimal",
    "tokens_pair_valid", "keepalive_class", "is_genuine", "is_keepalive", "book_eligible", "mid_of",
    "spread_of", "clock_scale", "stamp", "OrderedBooks", "ordered_books", "Endpoint", "SessionBoundary",
    "boundary_in_path", "path_gap", "select_baseline", "select_clock_horizon", "select_event_horizon",
    "inversion_present", "era_of", "price_band", "tte_band", "silence_stats", "reap_counter_problems",
    "reap_emission_allowance", "WindowIdentity", "validate_window_identity", "InputFile",
    "recorder_file_key", "contract_file_order", "require_contract_order", "SessionLedger", "row_cid",
    "line_cid", "RowIndex", "index_last_rows", "CompleteWindow", "iter_complete_windows", "evaluate_window",
    "population_counts", "merge_population_counts",
]
