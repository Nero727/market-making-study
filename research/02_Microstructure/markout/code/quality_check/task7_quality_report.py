#!/usr/bin/env python3
"""Task 7 -- daily data-quality report for the frozen m15 capture archive.

Implements the "daily quality report" of the task-7 report
``TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md``, section 3.7 (the six check
groups, in priority order) and the input-manifest / code-layout requirements
of section 7.  It is a READ-ONLY inspection of a frozen archive.

PURPOSE
    Describe, per UTC day of the schema-3 ("v3") recorder capture, what the
    archive contains and how far it can be trusted: integrity and coverage,
    identity and accounting, timing and book eligibility, cross-source
    reconciliation against the Data-API sidecar, bounded research
    availability counts, composition, and contract eligibility diagnostics
    (section 7 of each day report).  Every percentage is emitted with its
    numerator, denominator and exclusions.  Nothing here computes the E1
    measurement of section 4 (no quote revision, no midpoint change); that is
    a separate measurement module. This script imports only task7_eligibility
    for the shared CONTRACT and revision-free eligibility path.

INPUTS (read only, never written)
    --archive <dir>             the frozen archive directory (section 3.6a).
                                Data inputs come only from this directory; the shared module is hashed too.
    --expected-sha256sums <hex> sha256 of the archive's SHA256SUMS file with
                                CRLF normalised to LF; the run refuses to start
                                unless it matches, then refuses on any entry
                                whose file bytes do not match or is missing,
                                and on any name listed twice.
    --out-dir <dir>             REQUIRED; a directory that must not exist yet
                                (see ARCHIVE WRITE PROTECTION).  The repo's
                                outputs/ folder is populated by the operator
                                moving a reviewed run into place.
    Recorder files  recorder_<session>_<YYYYMMDD>.jsonl.gz  (one JSON object
                    per line; streams PM_BOOK, PM_TRADE, PM_TRADE_REJECT, BIN,
                    CB and lifecycle events carrying "ev").
    Sidecar files   venue_trades_<YYYYMMDD>.jsonl.gz       (Data-API trades
                    with "event":"trade" plus procedure markers).

ARCHIVE WRITE PROTECTION
    The archive and the output root are both resolved (symlinks / reparse
    points followed, drive-qualified names normalised) before anything is
    written.  The run is refused when the output root is the archive, lies
    inside it, or is a parent of it, and when any planned output file path
    resolves into the archive (e.g. through a junction).  Containment is
    checked on RESOLVED paths, never lexically.
    Resolved-path containment cannot see a HARD LINK alias (a pre-created
    out/input_manifest.json sharing its inode with an archived file), so the
    output root must not exist: it is created exclusively (mkdir, exist_ok
    False) only after every gate has passed, and every output file is opened
    with O_CREAT|O_EXCL -- a pre-existing path of any kind is refused and no
    pre-existing inode is ever truncated.  The same rule prevents stale daily
    outputs of an earlier, wider run surviving a narrower rerun.

OUTPUTS (under --out-dir; deterministic -- two runs on the same archive are
         byte-identical except run_log.json)
    <out-dir>/qa/qa_<YYYYMMDD>.json     one report per selected UTC date: items
                                        1-6, section 7_contract_eligibility_
                                        diagnostics, the `evaluated` list (the
                                        four former omissions and the section
                                        carrying each) and the explicit
                                        `not_evaluated` list
    <out-dir>/qa/qa_summary.csv         one row per day plus an ALL row
                                        (section-7 columns prefixed c7_; their
                                        quantiles pooled, never summed)
    <out-dir>/qa/silence_windows.csv    per (window, leg) book-silence table
    <out-dir>/qa/session_ledger.csv     one row per v3 session seen in the run
    <out-dir>/input_manifest.json       archive pin, every file's identity and
                                        class, sessions, the v3 population
                                        statement ("N v3 files spanning M UTC
                                        dates"), observation identity, the
                                        selector module's canonical-LF sha256
                                        (selector_module), evaluated /
                                        not_evaluated, and the
                                        section-3.8 source-admission block
                                        -- always status "not_granted" here
                                        (no code path in this script can
                                        grant it)
    <out-dir>/run_log.json              wall time, python version, elapsed --
                                        NOT part of the byte-identity gate

CONTRACT ELIGIBILITY DIAGNOSTICS (section 7 of each day report)
    Shared task7_eligibility indexes each window's last input row, reads the
    complete selected window, validates identity and lifecycle, and evaluates
    endpoints on each rule's clock. No measurement module is imported.
    Section 7 reports before/after window exclusions, overlapping flags and
    their union, endpoint primary reasons, own/rule_common/horizon_common
    populations, contract inversions, late books/trades, reference ages,
    retrospective references, intervening notifications, hash-status
    composition and sidecar recording lags. No revision is computed.
    Daily notifications belong to their source-file date. Window counts can
    overlap across days; run_population_counts counts each window once.
    The population identities are enforced by hand-calculated synthetic parity
    tests against the E1 consumer, not by treating either consumer as an oracle.
    These diagnostics cannot grant source admission (section 3.8).

EXPECTED WINDOWS (item 1 coverage slots)
    A day's expected m15 slots are the 96 window_ts of the UTC calendar day
    that lie inside the archive's capture interval -- never the span of the
    rows that happen to survive.  A slot is covered by a session when
    [session_start t, session end) overlaps [window_ts, end_ts); the session
    end is its session_stop, or "beyond this day" when the archive holds a
    later dated file of the session (the recorder writes a dated file only
    while alive), else the last stamped row of its processed files.  The
    header time comes from the archive-wide classification pass, so unselected
    files need no tail read (a gzip member cannot be tail-read without full
    decompression; the coverage rule does not need it).  Each expected slot
    that was not observed (no feed_start and no PM row in any processed file)
    carries one reason:
      missing_coverage          a session covered the slot and its file for
                                the date was processed (or no file for the
                                date exists at all: see missing_day_files)
      unselected_context        the covering session's file for the date
                                exists in the archive but was not selected
      session_rotation_partial  the slot lies between one session's end and
                                the next session's start
    Slots before the first v3 session_start or after the last session's end
    are legitimate snapshot partials (snapshot_partial_window_ts) and are not
    expected.  A requested day without any recorder file that lies inside a
    v3 session's archive date range is REPORTED (expected 96, observed 0),
    not refused.

CLOCK-ORDER BINDING
    Clock-based ordering and silence calculations use the relevant timestamp
    (receipt t), then the declared source sequence for ties (file order,
    stable sort).  The file-order timestamp backsteps remain a separate
    diagnostic (t_backsteps per file, file_order_backsteps per window-leg);
    they never manufacture elapsed-time gaps.

REAP LIFECYCLE (item 2)
    A window_reap is compared only when its (session, cid) identity is
    established by a feed_start of that session or by PM rows of that
    session, and when every counter is a non-negative int (bool rejected);
    otherwise it is unknown_identity / invalid_counter, never a match.
    The recorder emits window_reap from its discovery tick
    (recorder_v3_proposed.py RollingManager.tick step 4, lines 738-741:
    ``if now > end_ts + linger_s``), and ticks run only when
    ``now >= next_discovery`` with ``next_discovery = now + discovery_poll_s``
    (Recorder.run lines 870-874) inside a 0.25 s wait loop (line 901), so the
    emission deadline is end_ts + linger_s + discovery_poll_s + 0.25 s with
    linger_s and discovery_poll_s read from the session header.  The tick's
    own run time (discovery HTTP calls) is not bounded by the recorder code
    and is not added, so a reap after that instant is reported "overdue" as a
    diagnostic, not as a defect; a missing reap is judged against the same
    deadline.

CROSS-SOURCE CONTEXT AND CLOSURE FLAGS (item 4)
    The item-4 population is window-attributed: every window first seen in a
    selected recorder file is reconciled over its whole sidecar context, so
    ws_rows of a day may exceed that day's file-day PM_TRADE count.  Sidecar
    files of ALL dates in SHA256SUMS are read for those markets, with unselected
    files labelled context_only. Two flags stay separate:
      unscanned_archive_context        named unread recorder context (and any
                                       unread pinned sidecar context)
      possible_records_beyond_snapshot one frozen snapshot has no maturation
                                       comparison; later API records remain possible
    may_have_later_records is the OR of the two.  'within coverage' sidecar-
    only rows are qualified by genuine-book silences (keepalives excluded) as
    a coverage statement, not a disconnection diagnosis.  selection_truncation
    lists potential preceding/following context for every window when any recorder
    file is unread; it is conservative uncertainty, not proof of missing rows.

SCHEMA-BASED FILE CLASSIFICATION
    Every file listed in SHA256SUMS is hash-verified.  Recorder files are then
    classified by the schema_version of their session's header (v3_recorder
    vs excluded_pre_cutover); sidecar files by name.  A verified file that is
    not scanned (excluded, or outside --days) is marked
    hash_verified_not_scanned with its reason.

NOTIFICATION IDENTITY AND HASH GROUPING
    Observation identity is (file sha256, 1-based line number).  Notification
    totals are NEVER deduplicated by transaction hash: every PM_TRADE row is
    counted.  For the cross-source comparison (item 4) BOTH sources are
    grouped by hash (WS rows by `tx`, sidecar rows by `id`); a hash group with
    multiplicity > 1 on either side is reported as an ambiguous hash group and
    excluded from field comparison; fields are compared only for 1:1 groups.
    No row is ever selected as "the" execution match for a hash.

SIDECAR FILE PLACEMENT (why records of one window sit in two daily files)
    The sidecar's live per-market writer keeps the dated output file chosen
    when that market's recorder was created (v10/recorder_v2/trades_sidecar.py,
    _Slot.__init__: _out_path(out_dir, time.time()) at creation), whereas
    marker and backfill writes choose their file from the row's ts_recorded
    (_append -> _out_path(out_dir, row["ts_recorded"])).  A window straddling
    midnight therefore has its live trades in the creation day's file and its
    window_complete / backfill rows in the next day's file.  Reconciliation is
    finalised only after ALL selected sidecar files have been processed; no
    fixed settle delay is used, and the run records may_have_later_records
    when its last sidecar file is the archive's newest.

RESEARCH AVAILABILITY COUNTS (item 5)
    "next eligible book within h (diagnostic availability count)" counts
    trades inside their nominal window interval that have a GENUINE eligible
    PM_BOOK of the same (cid, leg) stamped strictly after the notification on
    the receipt clock and before the nominal window end, within h seconds.
    It is a diagnostic availability count only; it is NOT contract
    eligibility at an as-of horizon (that is section 7, 2_horizon_eligibility).

Standard library only (plus the sibling module task7_eligibility.py, itself
standard library only).  Files are streamed line by line; no day is ever
loaded into memory (the per-window hash groups of item 4 are held until the
selected sidecar population has been processed, then released; the section-7
window buffers are released as each window is finalised).
"""
from __future__ import annotations

import argparse
import bisect
import csv
import gzip
import hashlib
import json
import math
import os
import re
import sys
import time
from array import array
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

# the authoritative section-4 selectors (CONTRACT ELIGIBILITY DIAGNOSTICS); only its pure
# functions and its CONTRACT block are used here -- never its engine, never a revision
# Folder layout (operator request 2026-10-06): the shared section-4 module lives in code/shared/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
import task7_eligibility as el  # noqa: E402

# --------------------------------------------------------------------------
# CONFIG -- every declared constant lives here and nowhere else.  Values that
# the command line may override (silence threshold) are copied into this dict
# before any check runs, so the dict always states the effective constants and
# is echoed verbatim into input_manifest.json.
# --------------------------------------------------------------------------
CONFIG = {
    # section 3.7 item 1 / section 4.3 "general gap rule": a (window, leg)
    # whose genuine-book silence exceeds this many seconds is flagged.  The
    # same threshold defines a WS observation outage inside a window for the
    # item-4 coverage categories.
    "silence_threshold_s": 60.0,
    # section 4.1 freshness cap, used here only to COUNT trades whose
    # receipt-preceding eligible book is at most this old (item 5).
    "reference_freshness_cap_s": 2.0,
    # section 4.2 clock horizons, used here only to COUNT trades that have a
    # next genuine eligible book within h seconds after receipt (item 5).
    "next_book_horizons_s": [1.0, 10.0, 60.0, 300.0],
    # item 6 price bands on the trade price px; every band is [lo, hi) except
    # the last, which is closed on the right so that px == 1.0 is counted.
    "price_bands": [
        [0.00, 0.05], [0.05, 0.20], [0.20, 0.40], [0.40, 0.60],
        [0.60, 0.80], [0.80, 0.95], [0.95, 1.00],
    ],
    # nominal m15 window length in seconds; window_ts are multiples of it.
    "window_span_s": 900,
    "window_span_min": 15,
    "slug_prefix": "btc-updown-15m-",
    # distribution summary points (linear-interpolation quantiles).
    "quantile_points": [0.0, 0.10, 0.50, 0.90, 0.99, 1.0],
    "size_quartile_points": [0.0, 0.25, 0.50, 0.75, 1.0],
    # item 4 field-agreement tolerances for shared transaction hashes.
    "sidecar_price_tol": 0.001,
    "sidecar_size_tol": 1e-6,
    # recorder defaults used when a session header does not carry the value:
    # the recorder subscribes to a window prefetch_lead_s before window_ts and
    # reaps it linger_s after end_ts (recorder args prefetch_lead_s, linger_s).
    "default_prefetch_lead_s": 120.0,
    "default_linger_s": 10.0,
    # the recorder's discovery/roll tick cadence (recorder arg discovery_poll_s)
    # and its main-loop wait (Recorder.run: self._stop.wait(0.25)): window_reap
    # is logged by the first tick after end_ts + linger_s, so the nominal
    # emission deadline is end_ts + linger_s + discovery_poll_s + this wait.
    "default_discovery_poll_s": 8.0,
    "recorder_main_loop_wait_s": 0.25,
    # only sessions whose session_start declares this schema are v3 inputs;
    # a consistent v3 header also carries these args.
    "v3_schema_version": 3,
    "expected_args": {"span_min": 15, "also_m5": False},
    "recorder_name_re": r"^recorder_(\d+)_(\d{8})\.jsonl\.gz$",
    "sidecar_name_re": r"^venue_trades_(\d{8})\.jsonl\.gz$",
    "tx_hash_re": r"^0x[0-9a-f]{64}$",
    # significant digits for every derived decimal written to the outputs.
    "sig_digits": 6,
    # how many line numbers of malformed JSON lines are listed per file
    # (the COUNT is always complete; only the listing is capped).
    "malformed_examples_cap": 20,
    # how many breaching / mismatching items are listed inline per day
    # (counts are always complete; only inline listings are capped).
    "listing_cap": 200,
    # section 7 (omission 3): buckets for the number of OTHER notifications of the same
    # (cid, leg) whose origin lies in (origin, endpoint_stamp]: [label, lo, hi] with hi
    # inclusive and None for an open upper end.
    "intervening_notification_buckets": [["0", 0, 0], ["1", 1, 1], ["2-5", 2, 5], [">5", 6, None]],
}

RECORDER_RE = re.compile(CONFIG["recorder_name_re"])
SIDECAR_RE = re.compile(CONFIG["sidecar_name_re"])
TX_RE = re.compile(CONFIG["tx_hash_re"])
SHA256SUMS_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$")

# the recorder's secondary-field order in `inv` (recorder_v3 _on_trade):
# fee_bps is tested first, exch second.
INV_ORDER = ("fee_bps", "exch")

# the four omissions disclosed at QMS #83 are FINISHED in section 7 (QMS #84 phase 2)
EVALUATED = [
    {"topic": "V-clock reference-age and retrospective-reference diagnostics", "status": "evaluated",
     "section": "7_contract_eligibility_diagnostics.1_reference_ages",
     "note": "contract baselines under both rules (el.select_baseline): ts_missing, defined, undefined by reason, "
             "ages over defined baselines, retrospective and pre_window_reference counts; the item-3 file-order "
             "reference is compared with the clock-ordered contract R baseline"},
    {"topic": "actual contract eligibility by clock/event horizon", "status": "evaluated",
     "section": "7_contract_eligibility_diagnostics.2_horizon_eligibility",
     "note": "per rule and horizon (clock 1/10/60/300 s, event 1/5/20) the defined count and the rejection "
             "counts by reason over notifications with a defined baseline inside the nominal interval"},
    {"topic": "common comparison populations and intervening notifications", "status": "evaluated",
     "section": "7_contract_eligibility_diagnostics.3_common_populations",
     "note": "R-only / V-only / both per horizon, horizon-common per rule, and the number of other notifications "
             "of the same (cid, leg) between origin and each defined endpoint (bucketed)"},
    {"topic": "matched/unmatched composition and source recording-lag diagnostics", "status": "evaluated",
     "section": "7_contract_eligibility_diagnostics.4_matched_unmatched_composition",
     "note": "item-6 composition split by item-4 hash status (shared_1to1 / ws_only / ambiguous / null_tx) and "
             "the sidecar recording lag ts_recorded - trade_ts"},
]

# what genuinely remains unevaluated in this report (always an explicit list)
NOT_EVALUATED = [{"topic": "E1 revision statistic and tables", "status": "not_evaluated",
    "note": "section 3.8: QA is revision-free and writes no admission record; the source directive is recorded; independent full-QA certification and the separate population binding remain required."}]
EVALUATED += [{"topic": "window exclusions, contract inversions and final common populations",
    "status": "evaluated", "section": "7_contract_eligibility_diagnostics.population_counts"}]

SIDECAR_PLACEMENT_NOTE = (
    "the sidecar's live per-market writer keeps the dated output file chosen when that market's recorder was "
    "created (trades_sidecar.py _Slot: _out_path(out_dir, time.time())), while marker/backfill writes choose their "
    "file from the row's ts_recorded (_append); a window's records can therefore sit in two consecutive daily "
    "files, so reconciliation runs over the complete selected sidecar population and is finalised only after all "
    "selected sidecar files are processed"
)

AGGREGATION_BASIS = (
    "window-attributed population over the selected files: every window first seen in a selected recorder file is "
    "reconciled over its whole sidecar context (all pinned sidecar files are read for its market), so "
    "ws_rows may exceed the file-day PM_TRADE count of the day the window is attributed to"
)

COVERAGE_BASIS = (
    "calendar slots of the UTC day (86400 / window_span_s) inside the archive's capture interval, judged by session "
    "coverage: a slot is covered by a session when [session_start t, session end) overlaps [window_ts, end_ts), the "
    "session end being its session_stop, 'beyond this day' when the archive holds a later dated file of the session, "
    "else the last stamped row of its processed files; expected = covered or observed slots, never derived from the "
    "day's surviving rows"
)

# the five window_reap counters (recorder_v3 MarketBookFeed.trade_stats); each must be a non-negative int
REAP_COUNTER_KEYS = ("logged", "rej_token", "rej_field", "no_txhash", "inv_field")

REAP_DEADLINE_RULE = (
    "emission_deadline_t = end_ts + linger_s + discovery_poll_s + recorder_main_loop_wait_s: recorder_v3_proposed.py "
    "RollingManager.tick step 4 (lines 738-741) logs window_reap when now > end_ts + linger_s; ticks run only when "
    "now >= next_discovery = previous tick + discovery_poll_s (Recorder.run lines 870-874) inside a 0.25 s wait loop "
    "(line 901); linger_s and discovery_poll_s are read from the session_start header args; the tick's own run time "
    "(discovery HTTP calls) is unbounded in the recorder code and not added, so 'overdue' is a diagnostic, not a defect"
)

# section 3.8 bounded source admission: the only block this script can ever write is the not-granted one
ADMISSION_NOT_GRANTED = {  # section 3.8
    "status": "not_granted", "qms": None, "operator_directive_date": None, "data_map_sha256": None, "report_sha256": None,
    "note": "Bounded source admission (report section 3.8) has not been granted; no code path in this script can set "
            "status to granted \u2014 the source directive is already recorded in DATA_MAP; the separate binding record awaits independent full-QA certification.",
}

# section 7: the E1 horizons, read from the selector module's CONTRACT (never redeclared here)
CONTRACT_RULES = ("R", "V")
CONTRACT_HORIZONS = tuple([("clock", h) for h in el.CONTRACT["clock_horizons_s"]]
                          + [("event", k) for k in el.CONTRACT["event_horizons_k"]])
HORIZON_KEYS = tuple(f"{htype}_{h}" for htype, h in CONTRACT_HORIZONS)
BASELINE_REJECTIONS = el.PRECEDENCE["baseline"]
HORIZON_REJECTIONS = tuple(dict.fromkeys(el.PRECEDENCE["clock"] + el.PRECEDENCE["event"]))
HASH_STATUSES = ("shared_1to1", "ws_only", "ambiguous", "null_tx")
SELECTOR_FILE = "task7_eligibility.py"
SELECTORS_USED = ("index_last_rows", "iter_complete_windows", "evaluate_window", "population_counts",
                  "merge_population_counts", "SessionLedger", "is_genuine", "is_keepalive", "stamp", "CONTRACT")

CONTRACT_SCOPE_NOTE = (
    "these are eligibility diagnostics computed with the shared section-4 path in task7_eligibility.py; no "
    "revision, quote change or midpoint change is computed, and the counts are not source admission (section 3.8)"
)
SESSION_BOUNDARY_RULE = "Shared SessionLedger: lifecycle-evidenced transitions and session membership; no last-venue-stamp or selected-EOF boundary."
FINALISATION_RULE = "Index every cid's last input row first; process the complete window at its last indexed row, without an arrival-delay cutoff."

def selector_module_binding():
    """The selector module's identity: its file name and the sha256 of its bytes
    with CRLF normalised to LF, computed at run time from the imported file, so
    every output names the section-4 implementation that produced section 7."""
    data = Path(el.__file__).read_bytes()
    return {"file": SELECTOR_FILE, "canonical_lf_sha256": sha256_canonical_lf(data),
            "functions_used": list(SELECTORS_USED),
            "note": "revision-free shared module; no measurement engine or revision function is imported"}


class ArchiveRefused(Exception):
    """Raised when the archive fails a gate (self-pin, hash, missing file,
    duplicate entry, unsafe output location, empty requested run)."""


# --------------------------------------------------------------------------
# small helpers: hashing, quantiles, formatting, time
# --------------------------------------------------------------------------
def sha256_bytes_of_file(path: Path) -> str:
    """Raw sha256 of a file's bytes, streamed."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_canonical_lf(data: bytes) -> str:
    """sha256 of text bytes with CRLF normalised to LF (the manifest self-pin)."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def fmt_point(q: float) -> str:
    """0.1 -> '10', 0.99 -> '99', 1.0 -> '100', 0.25 -> '25'."""
    v = q * 100.0
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else repr(v)


def quantiles(values, points):
    """Linear-interpolation quantiles (NumPy default); values need not be sorted.

    Returns {"n": count, "p0": ..., "p10": ...}; entries are None when there
    are no values.  Keys are built from the points so the output carries its
    own definition.
    """
    xs = sorted(values)
    n = len(xs)
    out = {"n": n}
    for q in points:
        key = "p" + fmt_point(q)
        if n == 0:
            out[key] = None
            continue
        pos = q * (n - 1)
        lo = math.floor(pos)
        hi = math.ceil(pos)
        if lo == hi:
            out[key] = sig(xs[lo])
        else:
            out[key] = sig(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo))
    return out


def sig(x):
    """Round a derived float to CONFIG['sig_digits'] significant digits.

    Raw timestamps are never passed through here; only derived statistics.
    """
    if x is None or isinstance(x, (bool, int)):
        return x
    if x == 0 or not math.isfinite(x):
        return x
    return float(f"{x:.{CONFIG['sig_digits']}g}")


def fmt_cell(v) -> str:
    """CSV cell: ints verbatim, floats with sig digits, None empty, else str."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            return ""
        return f"{v:.{CONFIG['sig_digits']}g}"
    return str(v)


def utc(t):
    """Unix seconds -> ISO-8601 UTC string with microseconds, or None."""
    if not is_finite_num(t):
        return None
    try:
        return datetime.fromtimestamp(float(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    except (ValueError, OverflowError, OSError):
        return None


def diagnostic_stamp(value, key, counts, scale=1):
    """Ancillary calendar QA uses representable finite stamps, with explicit counts.

    The shared §4 selectors still apply their own finite-clock contract. A finite
    stamp outside the UTC calendar range is diagnosed separately from unorderable
    NaN/inf/missing values; it cannot enter this module's UTC conversions or lags.
    """
    if not is_finite_num(value):
        counts[key + "_unorderable"] += 1
        return None
    if utc(value / scale) is None:
        counts[key + "_utc_unrepresentable"] += 1
        return None
    return value


def utc_day(t) -> str:
    """Unix seconds -> 'YYYYMMDD' (UTC), or None for an unusable calendar stamp."""
    text = utc(t)
    return text[:10].replace("-", "") if text is not None else None


def day_shift(day: str, n: int) -> str:
    """'20260917' + n days -> 'YYYYMMDD'."""
    return (datetime.strptime(day, "%Y%m%d") + timedelta(days=n)).strftime("%Y%m%d")


def day_range(first: str, last: str):
    """Contiguous calendar days from first to last inclusive."""
    out = []
    d = first
    while d <= last:
        out.append(d)
        d = day_shift(d, 1)
    return out


def share(num, den):
    """Ratio with explicit numerator/denominator; share is None when den == 0."""
    return {"num": num, "den": den, "share": (sig(num / den) if den else None)}


def window_of(t: float) -> int:
    """Nominal window_ts (multiple of the span) containing receipt time t."""
    span = CONFIG["window_span_s"]
    return int(math.floor(t / span)) * span


def is_num(x):
    """A real number (int or float) that is not a bool."""
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_finite_num(x):
    return is_num(x) and math.isfinite(x)


def is_price(x):
    """A finite real number in [0, 1] (bool, nan, +-inf, negative, > 1 rejected)."""
    return is_finite_num(x) and 0.0 <= x <= 1.0


def book_state(bid, ask) -> str:
    """Section 4.1 eligibility classification of a (bid, ask) pair.

    'missing_side'   one side is None / absent
    'invalid_value'  a side is non-numeric, bool, nan, +-inf, negative or > 1
    'locked_crossed' both valid prices but bid >= ask
    'eligible'       both valid prices and strictly uncrossed (bid < ask)
    """
    if bid is None or ask is None:
        return "missing_side"
    if not (is_price(bid) and is_price(ask)):
        return "invalid_value"
    if bid >= ask:
        return "locked_crossed"
    return "eligible"


def is_eligible_book(bid, ask) -> bool:
    """Section 4.1 eligibility: both sides finite prices in [0, 1], strictly uncrossed."""
    return book_state(bid, ask) == "eligible"


def price_band_label(lo, hi, last) -> str:
    return f"[{lo:g},{hi:g}" + ("]" if last else ")")


def price_band_of(px):
    """Item 6 band label for a trade price, or 'outside' / 'missing'."""
    if px is None:
        return "missing"
    bands = CONFIG["price_bands"]
    for i, (lo, hi) in enumerate(bands):
        last = i == len(bands) - 1
        # every band is half-open [lo, hi); the last band also includes px == hi
        if lo <= px < hi or (last and px == hi):
            return price_band_label(lo, hi, last)
    return "outside"


def dist(values_ms, points=None):
    """Distribution summary of a sample (already in the unit the key names)."""
    return quantiles(values_ms, points or CONFIG["quantile_points"])


def is_uint256_decimal(s):
    """Canonical uint256 decimal string: str(int(s)) == s and 0 <= int(s) < 2**256."""
    if not isinstance(s, str) or not s.isdigit() or not s.isascii():
        return False
    v = int(s)
    return str(v) == s and 0 <= v < (1 << 256)


def tokens_pair_valid(toks) -> bool:
    """tokens_up_dn must be a LIST of exactly two distinct canonical uint256
    decimals (cardinality is checked on the list, never on a set)."""
    return (isinstance(toks, list) and len(toks) == 2 and toks[0] != toks[1]
            and all(is_uint256_decimal(x) for x in toks))


def hash_key(s):
    """Compact dict key for a transaction hash: 32 bytes when it is a canonical
    0x + 64 hex string, else the value itself (so odd ids are still grouped)."""
    if isinstance(s, str) and TX_RE.match(s):
        return bytes.fromhex(s[2:])
    return s


# --------------------------------------------------------------------------
# archive gates: self-pin, per-file hashes, duplicate names  (section 7 /
# section 3.6a: inputs come only from the frozen archive via its SHA256SUMS)
# --------------------------------------------------------------------------
def read_sha256sums(archive: Path):
    """Parse SHA256SUMS -> (ordered list of (name, sha256), raw bytes).

    Refuses entries that would escape the archive directory and names listed
    more than once.
    """
    path = archive / "SHA256SUMS"
    if not path.is_file():
        raise ArchiveRefused(f"SHA256SUMS not found in {archive}")
    raw = path.read_bytes()
    entries = []
    seen = {}
    for lineno, line in enumerate(raw.replace(b"\r\n", b"\n").decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        m = SHA256SUMS_LINE_RE.match(line)
        if not m:
            raise ArchiveRefused(f"SHA256SUMS line {lineno} is not '<sha256> *<name>': {line!r}")
        digest, name = m.group(1).lower(), m.group(2)
        if "/" in name or "\\" in name or name in ("", ".", ".."):
            raise ArchiveRefused(f"SHA256SUMS entry escapes the archive directory: {name!r}")
        if name in seen:
            raise ArchiveRefused(f"SHA256SUMS lists {name!r} twice (lines {seen[name]} and {lineno}): duplicate entry refused")
        seen[name] = lineno
        entries.append((name, digest))
    return entries, raw


def gate_self_pin(raw_sha256sums: bytes, expected_hex: str) -> str:
    """Gate 1: refuse unless the canonical (CRLF->LF) sha256 of SHA256SUMS matches."""
    actual = sha256_canonical_lf(raw_sha256sums)
    if actual != expected_hex.strip().lower():
        raise ArchiveRefused(
            "SHA256SUMS self-pin mismatch: expected "
            f"{expected_hex.strip().lower()} but the archive's SHA256SUMS hashes to {actual}"
        )
    return actual


def gate_file_hashes(archive: Path, entries):
    """Gate 2: every SHA256SUMS entry must exist and hash to its recorded value.

    Returns {name: {"sha256": hex, "bytes": int}}.  Refuses on the first
    missing file or mismatch, naming it.
    """
    verified = {}
    for name, digest in entries:
        path = archive / name
        if not path.is_file():
            raise ArchiveRefused(f"file listed in SHA256SUMS is missing: {name}")
        actual = sha256_bytes_of_file(path)
        if actual != digest:
            raise ArchiveRefused(f"hash mismatch for {name}: SHA256SUMS says {digest}, file bytes hash to {actual}")
        verified[name] = {"sha256": digest, "bytes": path.stat().st_size}
    return verified


# --------------------------------------------------------------------------
# archive write protection: resolved-path containment, never lexical
# --------------------------------------------------------------------------
def resolve_through_existing(p: Path) -> Path:
    """Resolve p via its deepest EXISTING ancestor (symlinks / reparse points
    followed, strict), then re-append the not-yet-existing tail.  A planned
    output path is thereby compared by where it would really be created."""
    p = Path(os.path.abspath(str(p)))
    tail = []
    q = p
    while not q.exists():
        if q.parent == q:
            break
        tail.append(q.name)
        q = q.parent
    base = q.resolve(strict=True) if q.exists() else q
    return base.joinpath(*reversed(tail)) if tail else base


def norm_path(p: Path) -> str:
    return os.path.normcase(str(p))


def path_within(child: Path, parent: Path) -> bool:
    """child == parent or child below parent, compared on normalised strings."""
    c, par = norm_path(child), norm_path(parent)
    if c == par:
        return True
    return c.startswith(par.rstrip("\\/") + os.sep)


def guard_output_location(archive_resolved: Path, out_root: Path, planned_paths):
    """Refuse an output location that is the archive, inside it, a parent of
    it, or whose planned output files would resolve into the archive."""
    out_res = resolve_through_existing(out_root)
    if path_within(out_res, archive_resolved):
        raise ArchiveRefused(f"--out-dir {out_root} resolves to {out_res}, which is the archive or inside it; "
                             "the archive is read-only")
    if path_within(archive_resolved, out_res):
        raise ArchiveRefused(f"--out-dir {out_root} resolves to {out_res}, a parent of the archive {archive_resolved}; "
                             "outputs may not be written above the archive")
    for p in planned_paths:
        r = resolve_through_existing(p)
        if path_within(r, archive_resolved):
            raise ArchiveRefused(f"planned output {p} resolves to {r}, inside the archive {archive_resolved}")
    return out_res


def refuse_existing_output_root(out_root: Path):
    """The output root must not exist yet (ARCHIVE WRITE PROTECTION): a hard
    link pre-created inside it would alias an archived inode that resolved-
    path containment cannot see, and stale outputs of a wider run must not
    survive a narrower rerun."""
    if out_root.exists() or out_root.is_symlink():
        raise ArchiveRefused(f"--out-dir {out_root} already exists; a fresh, non-existing output directory is required "
                             "so that no pre-existing path (hard link, junction, stale output) can be written through")


def create_fresh_output_root(out_root: Path, qa_dir: Path):
    """Create the output root EXCLUSIVELY (mkdir, exist_ok False).  Called only
    after every archive gate has passed, so a refused run leaves nothing
    behind; a root that appeared meanwhile is refused."""
    try:
        out_root.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        refuse_existing_output_root(out_root)
        raise
    qa_dir.mkdir(exist_ok=False)


def open_new_output(path: Path, newline: str):
    """Open an output file that did not exist before (O_CREAT|O_EXCL).

    A pre-existing path of any kind -- regular file, hard-link alias of an
    archived input, symlink, directory -- is refused, so no pre-existing
    inode is ever truncated; the file just created must carry a single link.
    """
    if path.exists() or path.is_symlink():
        raise ArchiveRefused(f"planned output already exists: {path}; outputs are written only into a fresh --out-dir")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(str(path), flags, 0o644)
    except FileExistsError:
        raise ArchiveRefused(f"planned output already exists: {path}; outputs are written only into a fresh --out-dir") from None
    st = os.fstat(fd)
    if getattr(st, "st_nlink", 1) > 1:
        os.close(fd)
        raise ArchiveRefused(f"output {path} carries {st.st_nlink} links right after exclusive creation; refusing to write")
    return os.fdopen(fd, "w", encoding="utf-8", newline=newline)


# --------------------------------------------------------------------------
# schema-based file classification
# --------------------------------------------------------------------------
def read_first_json_line(path: Path):
    """First line of a .jsonl.gz as a dict, or None if absent/malformed."""
    with gzip.open(path, "rb") as fh:
        first = fh.readline()
    if not first.strip():
        return None
    try:
        obj = json.loads(first)
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def classify_files(archive: Path, verified):
    """Classify every verified file (section 3.6a / task brief).

    v3_recorder          recorder_<session>_<date>.jsonl.gz whose first line is
                         a session_start with schema_version == CONFIG v3, OR
                         whose session id belongs to a session that started
                         with that schema in another file of the archive (a
                         session's later daily files do not repeat the header).
    sidecar              venue_trades_<date>.jsonl.gz
    excluded_pre_cutover anything else: schema-2 sessions, sessions whose
                         session_start is not in the archive, other files.
    Returns (files: {name: info}, sessions: {session_id: info}).  Every
    session carries its archive date set and the calendar days missing from
    the contiguous range of its first..last observed file dates.
    """
    files = {}
    sessions = {}
    # pass 1: session headers from every recorder file's first line
    for name in sorted(verified):
        info = {"name": name, "sha256": verified[name]["sha256"], "bytes": verified[name]["bytes"],
                "class": None, "session_id": None, "date": None, "header": None,
                "exclusion_reason": None, "first_row_t": None}
        m = RECORDER_RE.match(name)
        if m:
            info["kind"] = "recorder"
            info["session_id"], info["date"] = m.group(1), m.group(2)
            first = read_first_json_line(archive / name)
            # the first stamped row of EVERY recorder file is recorded (cheap: one line);
            # last rows of unscanned files are not read -- a gzip member cannot be
            # tail-read without full decompression and the coverage rule does not need it
            if first is not None and is_finite_num(first.get("t")):
                info["first_row_t"] = first["t"]
            if first is not None and first.get("ev") == "session_start":
                info["header"] = first
                sid = str(first.get("session_id", info["session_id"]))
                sessions.setdefault(sid, {"session_id": sid, "schema_version": first.get("schema_version"),
                                          "args": first.get("args"), "header_file": name,
                                          "header_t": first.get("t"), "files": []})
        elif SIDECAR_RE.match(name):
            info["kind"] = "sidecar"
            info["date"] = SIDECAR_RE.match(name).group(1)
        else:
            info["kind"] = "other"
        files[name] = info
    # pass 2: classify using the session -> schema map
    for name, info in files.items():
        if info["kind"] == "sidecar":
            info["class"] = "sidecar"
        elif info["kind"] == "recorder":
            sess = sessions.get(info["session_id"])
            if sess is None:
                info["class"] = "excluded_pre_cutover"
                info["exclusion_reason"] = "no session_start header for this session anywhere in the archive"
            elif sess["schema_version"] == CONFIG["v3_schema_version"]:
                info["class"] = "v3_recorder"
                sess["files"].append(name)
            else:
                info["class"] = "excluded_pre_cutover"
                info["exclusion_reason"] = f"session schema_version {sess['schema_version']!r} != {CONFIG['v3_schema_version']}"
                sess["files"].append(name)
        else:
            info["class"] = "excluded_pre_cutover"
            info["exclusion_reason"] = "not a recorder or sidecar file"
    for sess in sessions.values():
        sess["files"].sort()
        sess["class"] = ("v3_recorder" if sess["schema_version"] == CONFIG["v3_schema_version"]
                         else "excluded_pre_cutover")
        dates = sorted({files[n]["date"] for n in sess["files"]})
        sess["dates_in_archive"] = dates
        sess["missing_day_files"] = ([d for d in day_range(dates[0], dates[-1]) if d not in set(dates)]
                                     if dates else [])
        args = sess.get("args") if isinstance(sess.get("args"), dict) else {}
        sess["prefetch_lead_s"] = (float(args["prefetch_lead_s"]) if is_finite_num(args.get("prefetch_lead_s"))
                                   else CONFIG["default_prefetch_lead_s"])
        sess["linger_s"] = float(args["linger_s"]) if is_finite_num(args.get("linger_s")) else CONFIG["default_linger_s"]
        sess["discovery_poll_s"] = (float(args["discovery_poll_s"]) if is_finite_num(args.get("discovery_poll_s"))
                                    else CONFIG["default_discovery_poll_s"])
        exp = CONFIG["expected_args"]
        sess["header_consistency"] = {
            "session_id": sess["session_id"], "schema_version": sess["schema_version"],
            "schema_version_ok": sess["schema_version"] == CONFIG["v3_schema_version"],
            "span_min": args.get("span_min"), "span_min_ok": args.get("span_min") == exp["span_min"],
            "also_m5": args.get("also_m5"), "also_m5_ok": args.get("also_m5") is exp["also_m5"],
        }
        sess["header_consistency"]["consistent"] = all(
            sess["header_consistency"][k] for k in ("schema_version_ok", "span_min_ok", "also_m5_ok"))
    return files, sessions


def v3_population(files):
    """The v3 population statement: how many v3 files and how many distinct
    UTC DATES they span (a date count, never a day count -- the boundary
    dates are partial)."""
    v3 = [f for f in files.values() if f["class"] == "v3_recorder"]
    dates = sorted({f["date"] for f in v3})
    n, m = len(v3), len(dates)
    statement = f"{n} v3 file{'s' if n != 1 else ''} spanning {m} UTC date{'s' if m != 1 else ''}"
    if dates:
        statement += f" ({dates[0]} to {dates[-1]}), with boundary partials"
    return {"v3_files": n, "utc_dates": m, "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None, "dates": dates, "statement": statement,
            "note": "distinct UTC file dates, not complete days: the first and last dates are partial"}


def reap_emission_deadline(sess, end_ts):
    """Nominal reap allowance, not a guaranteed deadline (tick HTTP is unbounded)."""
    if not is_finite_num(end_ts):
        return None
    return (end_ts + sess.get("linger_s", CONFIG["default_linger_s"])
            + sess.get("discovery_poll_s", CONFIG["default_discovery_poll_s"]) + CONFIG["recorder_main_loop_wait_s"])


def context_margins(sessions):
    """Nominal scheduling margins only; they never bound late row arrival."""
    v3 = [s for s in sessions.values() if s["class"] == "v3_recorder"]
    lead = max([s["prefetch_lead_s"] for s in v3] or [CONFIG["default_prefetch_lead_s"]])
    tail = max([reap_emission_deadline(s, 0.0) for s in v3] or [reap_emission_deadline({}, 0.0)])
    return lead, tail


def iter_json_lines(path: Path):
    """Yield (lineno 1-based, raw_line_bytes, parsed_or_None) streaming the gz.

    A line that is not a JSON object yields parsed=None; the caller COUNTS
    it (never skips silently).  Blank trailing lines are yielded too.
    """
    with gzip.open(path, "rb") as fh:
        for lineno, raw in enumerate(fh, 1):
            try:
                obj = json.loads(raw)
            except ValueError:
                obj = None
            if not isinstance(obj, dict):
                obj = None
            yield lineno, raw, obj


def select_run_files(files, sessions, days, max_files):
    """Pick the v3 recorder files (and sidecar files) this run processes.

    Recorder files are ordered chronologically: by date, then by session id
    (session ids are unix start times, so an older session's file sorts
    first on a day with a session transition).  --days restricts by the
    file's date suffix; --max-files truncates after ordering.  A requested
    day without a v3 recorder file is refused unless it lies inside a v3
    session's archive date range (a missing day file, EXPECTED WINDOWS in
    the module docstring): such a day is REPORTED as a coverage hole.  An
    empty selection is refused.
    """
    rec = [f for f in files.values() if f["class"] == "v3_recorder"]
    rec.sort(key=lambda f: (f["date"], int(f["session_id"])))
    available = sorted({f["date"] for f in rec})
    v3_sessions = [s for s in sessions.values() if s["class"] == "v3_recorder" and s["dates_in_archive"]]

    def inside_session_range(d):
        return any(s["dates_in_archive"][0] <= d <= s["dates_in_archive"][-1] for s in v3_sessions)

    if days:
        absent = sorted(d for d in days if d not in set(available))
        unreachable = [d for d in absent if not inside_session_range(d)]
        if unreachable:
            raise ArchiveRefused(f"--days {' '.join(unreachable)}: no v3 recorder file in the archive for "
                                 f"{'this date' if len(unreachable) == 1 else 'these dates'} "
                                 f"(v3 dates available: {', '.join(available) or 'none'})")
        hole_days = absent                     # inside a session's date range: reported, not refused
        rec = [f for f in rec if f["date"] in days]
    else:
        hole_days = sorted({d for s in v3_sessions for d in s["missing_day_files"]})
    if max_files is not None:
        rec = rec[:max_files]
    if not rec:
        raise ArchiveRefused("no v3 recorder file selected: the requested run is empty "
                             f"(v3 dates available: {', '.join(available) or 'none'}; --max-files {max_files})")
    file_days = sorted({f["date"] for f in rec})
    if not days:
        hole_days = [d for d in hole_days if file_days[0] <= d <= file_days[-1]]
    run_days = sorted(set(file_days) | set(hole_days))
    side_all = sorted((f for f in files.values() if f["class"] == "sidecar"), key=lambda f: f["date"])
    side = [f for f in side_all if f["date"] in set(run_days)]
    for f in files.values():
        if f["class"] == "v3_recorder" and f not in rec:
            f["not_scanned_reason"] = "v3 recorder file outside the requested --days / --max-files selection"
        elif f["class"] == "sidecar" and f not in side:
            f["not_scanned_reason"] = "sidecar file whose date is outside the requested --days selection"
        elif f["class"] == "excluded_pre_cutover":
            f["not_scanned_reason"] = f"excluded by schema-based file classification: {f['exclusion_reason']}"
    return rec, side, side_all, run_days


# --------------------------------------------------------------------------
# accumulators
# --------------------------------------------------------------------------
LEGS = ("UP", "DN")


class DayStats:
    """Per-UTC-day accumulators (grouped by the recorder file's date suffix)."""

    def __init__(self, day):
        self.day = day
        self.files = []                       # per-file dicts (item 1)
        self.sidecar_files = []               # per-sidecar-file dicts (item 4)
        self.first_t = None                   # file-order endpoints (first row of first file ..)
        self.last_t = None                    # .. last row of last file
        self.min_t = None                     # valid-timestamp extrema (the tape has backsteps)
        self.max_t = None
        self.rows = Counter()                 # per-stream row counts
        self.events = Counter()               # lifecycle events by "ev"
        self.ws_reconnect_by_feed = Counter()
        self.force_reconnect_by_reason = Counter()
        self.observed_wts = set()
        self.wts_cids = defaultdict(set)      # window_ts -> {cid}
        self.sessions = set()
        # item 2 identity & accounting
        self.reject_by_why = Counter()
        self.trade_norm_fail = Counter()      # field -> rows failing re-derivation
        self.trade_norm_fail_rows = 0
        self.trade_raw_missing = 0
        self.leg_unverifiable = 0             # no valid feed_start token pair in the run
        self.discovery_unverifiable = 0       # no feed_start for the cid in the run (trade rows)
        self.book_disc_fail = Counter()       # PM_BOOK rows whose (slug, wts, span) differ from discovery
        self.book_disc_fail_rows = 0
        self.book_disc_unverifiable = 0
        self.null_tx = 0
        self.inv_present = 0
        self.tx_seen = Counter()              # tx -> notifications (day scope)
        self.dup_tx = None                    # filled at day close
        # item 3 timing & eligibility
        self.recv_minus_venue_ms = array("d")
        self.timestamp_diagnostics = Counter()
        self.trade_exch_missing = 0
        self.trade_t_missing = 0
        self.book_age_ms = array("d")
        self.ref = Counter()
        self.fresh_eligible_ref = 0
        # item 5 diagnostic availability counts
        self.next_within = Counter()          # horizon -> trades with next eligible book within it
        self.next_none_in_run = 0             # trades never resolved by an in-window book
        self.next_none_window_ended = 0       # .. of which the window's end lay inside the run
        self.trades_in_nominal = 0
        self.trades_outside_nominal = 0
        # item 6 composition
        self.side_leg = Counter()
        self.band = Counter()
        self.sizes = array("d")
        # section 7 contract eligibility diagnostics (filled when each window is finalised)
        self.cd = new_contract_day()
        # filled at close / finalize
        self.distributions = {}


def new_contract_day():
    """Section-7 accumulators of one day: notifications are attributed to the
    day of the recorder file that holds them (as items 2, 3, 5 and 6)."""
    return {
        "not_measured": Counter(),            # reason -> PM_TRADE rows without a cid; late rows are retained
        "measured": 0,
        "population_counts": el.population_counts([]), "windows": [],
        "base": {r: {"ts_missing": 0, "defined": 0, "undefined": Counter(), "pre_window": 0,
                     "retro": Counter(), "age_ms": array("d"), "invalid_identity": 0, "tie_notifications": 0, "tie_rows": 0} for r in CONTRACT_RULES},
        "legacy": Counter(),                  # item-3 file-order reference vs contract R baseline
        "elig": {r: {"ts_missing": 0, "baseline_undefined": 0, "outside_nominal": 0, "population": 0,
                     "window_excluded": 0, "defined": Counter(), "undefined": {k: Counter() for k in HORIZON_KEYS}}
                 for r in CONTRACT_RULES},
        "rule_common": {k: Counter() for k in HORIZON_KEYS},
        "horizon_common": Counter(),
        "intervening": {r: {k: Counter() for k in HORIZON_KEYS} for r in CONTRACT_RULES},
        "sidecar_lag_s": array("d"),
        "sidecar_lag_rows": 0,
        "sidecar_lag_missing": 0,
    }


def new_recon(cid, wts, day):
    """Cross-source record for one window (item 4), kept until every selected
    sidecar file has been processed.  Both sources are grouped by hash: each
    value is a LIST of rows (never a first-row dict)."""
    return {"cid": cid, "wts": wts, "day_first_seen": day, "days": set(),
            "first_ws_t": None, "last_ws_t": None, "ws_rows": 0,
            "ws": {}, "ws_null_tx": 0,
            "sc": {}, "sc_rows": 0, "sc_markers": Counter(), "sc_files": set(),
            "sc_gap_reasons": Counter(), "sc_sides": Counter(),
            "sc_first_ts": None, "sc_last_ts": None}


class RunState:
    """Accumulators that must outlive a single file: windows and sessions
    span daily files, and reap counters are session-scoped."""

    def __init__(self):
        self.days = {}                        # day -> DayStats
        self.session_ledger = {}              # sid -> ledger dict
        self.session_chain = {}               # sid -> {"cover_start", "from_header", "break_reason", "prev_date"}
        self.session_prefetch_lead = {}       # sid -> prefetch_lead_s (header arg or default)
        self.session_last_processed = {}      # sid -> file name
        self.reap_rows = Counter()            # (sid, cid) -> PM_TRADE rows (session-scoped)
        self.reap_rej = Counter()             # (sid, cid, why) -> PM_TRADE_REJECT rows
        self.reap_null_tx = Counter()         # (sid, cid) -> PM_TRADE rows with tx None
        self.reap_inv = Counter()             # (sid, cid) -> PM_TRADE rows carrying "inv"
        self.reaped = Counter()               # (sid, cid) -> window_reap events seen
        self.rows_after_reap = Counter()      # (sid, cid) -> trade rows after its reap
        self.reap_records = []                # one dict per window_reap event
        self.discovered = {}                  # (sid, cid) -> first feed_start facts of that session
        self.cid_first = {}                   # (sid, cid) -> first PM row info (book or trade)
        self.cid_last = {}                    # (sid, cid) -> last PM row info
        self.window_meta = {}                 # cid -> feed_start / pm_subscribe facts
        self.window_rows = defaultdict(Counter)   # cid -> row counts by stream/leg
        self.window_days = defaultdict(set)   # cid -> {day}
        self.window_wts = {}                  # cid -> window_ts (from rows)
        self.window_day_first = {}            # cid -> day first seen
        self.last_book = {}                   # (cid, leg) -> (t, exch, bid, ask)
        self.silence = {}                     # (wts, cid, leg) -> state (genuine-book receipt stamps)
        self.recon = {}                       # cid -> recon record (open until all sidecar files are processed)
        self.recon_done = defaultdict(list)   # day -> finalized recon dicts
        self.pooled_recv_venue_ms = array("d")
        self.pooled_book_age_ms = array("d")
        self.pooled_sizes = array("d")
        self.partial_windows = []             # dicts (sid, wts, reason, t, day)
        self.processed_files = []             # recorder file infos in run order
        self.processed_sidecar = []           # sidecar file infos in run order (selected files)
        self.context_sidecar = []             # sidecar file infos read for the selected windows' context only
        self.sessions = {}                    # the classification's session map (header args per session)
        self.run_min_t = None                 # WS coverage of the run (valid-timestamp extrema)
        self.run_max_t = None
        # ---- section 7 (contract eligibility diagnostics): E1-style window buffer
        self.cw_seq = 0                       # source sequence of src rows (file-then-line order)
        self.last_book_seq = {}               # (cid, leg) -> sequence of the item-3 file-order reference
        self.comp_split = {}                  # (day, hash status) -> composition accumulators
        self.pooled_age_ms = {r: array("d") for r in CONTRACT_RULES}
        self.pooled_sidecar_lag = array("d")

    def day(self, day):
        if day not in self.days:
            self.days[day] = DayStats(day)
        return self.days[day]


def meta_for(run, cid):
    if cid not in run.window_meta:
        run.window_meta[cid] = {"cid": cid, "feed_starts": [], "subscribes": [], "tokens": None, "discovery": None}
    return run.window_meta[cid]


def note_window_row(run, day, cid, wts, key, t, coverage=True):
    """Shared bookkeeping for a PM row (book or trade) of window cid.

    Also opens / updates the window's cross-source record.  Only GENUINE
    incoming rows (books that are not keepalives, and trades) extend the WS
    coverage span [first_ws_t, last_ws_t]: a local keepalive re-emission
    establishes no incoming WS coverage (coverage=False).  The genuine-book
    silences that qualify sidecar-only rows are derived at finalisation from
    the clock-ordered genuine book stamps (see genuine_book_silences), not
    here in file order.
    """
    run.window_rows[cid][key] += 1
    run.window_days[cid].add(day.day)
    if cid not in run.window_wts and isinstance(wts, int):
        run.window_wts[cid] = wts
        run.window_day_first[cid] = day.day
    if isinstance(wts, int):
        day.observed_wts.add(wts)
        day.wts_cids[wts].add(cid)
    rec = run.recon.get(cid)
    if rec is None:
        rec = run.recon[cid] = new_recon(cid, wts, day.day)
    rec["days"].add(day.day)
    if t is not None and coverage:
        if rec["first_ws_t"] is None or t < rec["first_ws_t"]:
            rec["first_ws_t"] = t
        if rec["last_ws_t"] is None or t > rec["last_ws_t"]:
            rec["last_ws_t"] = t
    return rec


def new_silence_state(day, wts, cid, leg):
    """Per (window, leg) genuine-book receipt stamps (array of doubles; a
    window-leg holds at most ~10^4 rows).  Gaps are derived from the
    CLOCK-ORDERED stamps at finalisation; file-order backsteps among the
    stamps are counted separately and never create an elapsed-time gap."""
    return {"day": day, "wts": wts, "cid": cid, "leg": leg, "stamps": array("d"), "n_out": 0,
            "file_order_backsteps": 0}


def row_discovery_fails(run, o, cid):
    """(slug, wts, span) of a PM row against its cid's discovery (the first
    feed_start of the cid in the run).  Returns None when unverifiable (no
    feed_start seen), else the list of disagreeing fields."""
    disc = run.window_meta.get(cid, {}).get("discovery")
    if disc is None:
        return None
    fails = []
    if o.get("wts") != disc["window_ts"]:
        fails.append("wts")
    if o.get("slug") != disc["slug"]:
        fails.append("slug")
    if o.get("span") != disc["span"]:
        fails.append("span")
    return fails


# --------------------------------------------------------------------------
# recorder rows
# --------------------------------------------------------------------------
def handle_book(run, day, fstat, o, t, lineno, sid):
    """Item 1 (per-stream counts, silence) and items 3/5 (reference state).

    A keepalive row ("k": 1) is counted but is NOT a genuine observation: it
    never refreshes the reference book, never closes a silence gap and does
    not extend the window's WS coverage span.  A row without a valid `t` is
    counted (and checked against discovery) but takes no part in any
    receipt-clock computation.
    """
    cid, leg, wts = o.get("cid"), o.get("leg"), o.get("wts")
    key = (sid, cid)
    if key not in run.cid_first:
        run.cid_first[key] = {"file": fstat["name"], "t": t, "day": day.day, "wts": wts}
    run.cid_last[key] = {"file": fstat["name"], "t": t, "day": day.day, "wts": wts}
    if not el.is_genuine(o):
        # Strict keepalive and anomalous k values are separate, disjoint counts.
        kind = "PM_BOOK_keepalive" if el.is_keepalive(o) else "PM_BOOK_keepalive_anomaly"
        day.rows[kind] += 1
        fstat['rows'][kind] += 1
        note_window_row(run, day, cid, wts, kind, t, coverage=False)
        return
    day.rows["PM_BOOK_genuine"] += 1
    fstat["rows"]["PM_BOOK_genuine"] += 1
    note_window_row(run, day, cid, wts, f"PM_BOOK_genuine_{leg}", t)
    dfails = row_discovery_fails(run, o, cid)
    if dfails is None:
        day.book_disc_unverifiable += 1
    elif dfails:
        day.book_disc_fail_rows += 1
        for f in dfails:
            day.book_disc_fail[f] += 1
    exch = diagnostic_stamp(o.get("exch"), "exch", day.timestamp_diagnostics, 1000)
    bid, ask = o.get("bid"), o.get("ask")
    if is_finite_num(exch):
        if fstat["first_exch_ms"] is None:
            fstat["first_exch_ms"] = exch
        fstat["last_exch_ms"] = exch
    if t is None:
        return
    run.last_book[(cid, leg)] = (t, exch, bid, ask)
    run.last_book_seq[(cid, leg)] = run.cw_seq        # identity of the item-3 reference (section 7 comparison)
    # ---- silence per (window, leg): collect the genuine receipt stamps; the gaps are
    #      computed on the CLOCK-ORDERED stamps at finalisation (CLOCK-ORDER BINDING), so a
    #      file-order backstep is only counted here, never turned into an elapsed-time gap
    if isinstance(wts, int):
        skey = (wts, cid, leg)
        st = run.silence.get(skey)
        if st is None:
            st = run.silence[skey] = new_silence_state(day.day, wts, cid, leg)
        stamps = st["stamps"]
        if len(stamps) and t < stamps[-1]:
            st["file_order_backsteps"] += 1
        stamps.append(t)
        if not (wts <= t < wts + CONFIG["window_span_s"]):   # outside the nominal interval (prefetch / linger rows)
            st["n_out"] += 1


def expected_secondary(raw):
    """The recorder's normalisation of the secondary fields of a raw trade
    (recorder_v3 MarketBookFeed._on_trade): returns (fee_bps, exch, tx, inv)."""
    inv = []
    try:
        fee = float(raw.get("fee_rate_bps"))
    except (TypeError, ValueError):
        fee = None
    if fee is None or not math.isfinite(fee) or fee < 0.0:
        fee = None
        inv.append("fee_bps")
    try:
        exch = float(raw.get("timestamp"))
    except (TypeError, ValueError):
        exch = None
    if exch is None or not math.isfinite(exch) or exch <= 0.0:
        exch = None
        inv.append("exch")
    txh = str(raw.get("transaction_hash") or "").lower()
    tx = txh if TX_RE.match(txh) else None
    return fee, exch, tx, inv


def normalised_number_matches(value, expected, lower, strict):
    """Strict acceptance of a normalised numeric secondary field: an expected
    None (correctly nulled, justified by inv) is matched only by None;
    otherwise the value must be a finite non-bool number (False == 0.0 and
    True == 1.0 are rejected) inside its domain -- >= lower, or > lower when
    strict -- and equal to the re-derived value."""
    if expected is None:
        return value is None
    if not is_finite_num(value):
        return False
    in_domain = value > lower if strict else value >= lower
    return in_domain and value == expected


def check_trade_normalisation(run, day, o, raw, cid):
    """Item 2: re-derive every normalised PM_TRADE field from the raw payload
    with the recorder's ACTUAL rules (recorder_v3 MarketBookFeed._on_trade),
    validating domains and identity, not mere equality to raw:

      px   = float(raw.price)  finite and 0 < px < 1      } otherwise the row
      sz   = float(raw.size)   finite and > 0             } should have been a
      side = raw.side.upper()  in {BUY, SELL}             } PM_TRADE_REJECT why=field
      tok  == raw.asset_id, in the cid's tokens_up_dn pair; leg UP for index 0, DN for index 1
      market: raw.market == cid
      wts / slug / span == the cid's discovery (feed_start) metadata
      fee_bps = float(raw.fee_rate_bps) if finite and >= 0 else None with "fee_bps" in inv
      exch    = float(raw.timestamp)    if finite and > 0  else None with "exch" in inv
      tx      = raw.transaction_hash.lower() iff ^0x[0-9a-f]{64}$ else None (counted no_txhash)
      inv     exactly the list of invalid secondary fields in recorder order
              (fee_bps first, then exch) and absent when none is invalid.
    Every normalised numeric field is accepted only as a finite non-bool
    number in its domain (normalised_number_matches): Python's False == 0.0
    is not a correct fee_bps of 0.
    """
    fails = []
    px, sz, side, tok, leg = o.get("px"), o.get("sz"), o.get("side"), o.get("tok"), o.get("leg")
    # ---- primary fields: value identity AND domain
    try:
        rpx = float(raw.get("price"))
    except (TypeError, ValueError):
        rpx = None
    if rpx is None or not is_finite_num(px) or px != rpx or not (0.0 < px < 1.0):
        fails.append("px")
    try:
        rsz = float(raw.get("size"))
    except (TypeError, ValueError):
        rsz = None
    if rsz is None or not is_finite_num(sz) or sz != rsz or not (sz > 0.0):
        fails.append("sz")
    rside = str(raw.get("side") or "").upper()
    if rside not in ("BUY", "SELL") or side != rside:
        fails.append("side")
    # ---- token identity and leg assignment against the cid's discovered pair
    rtok = str(raw.get("asset_id") or raw.get("assetId") or "")
    tokens = run.window_meta.get(cid, {}).get("tokens")
    if tok != rtok or (tokens is not None and tok not in tokens):
        fails.append("tok")
    if tokens is not None:
        expected_leg = "UP" if tok == tokens[0] else ("DN" if tok == tokens[1] else None)
        if leg != expected_leg:
            fails.append("leg")
    else:
        day.leg_unverifiable += 1             # no valid feed_start token pair for this cid in the run
    if raw.get("market") != cid:
        fails.append("market")
    # ---- window metadata against discovery
    dfails = row_discovery_fails(run, o, cid)
    if dfails is None:
        day.discovery_unverifiable += 1
    else:
        fails.extend(dfails)
    # ---- secondary fields and inv
    efee, eexch, etx, einv = expected_secondary(raw)
    if not normalised_number_matches(o.get("fee_bps"), efee, 0.0, strict=False):
        fails.append("fee_bps")
    if not normalised_number_matches(o.get("exch"), eexch, 0.0, strict=True):
        fails.append("exch")
    if o.get("tx") != etx:
        fails.append("tx")
    if einv:
        if o.get("inv") != einv:
            fails.append("inv")
    elif "inv" in o:
        fails.append("inv")
    if fails:
        day.trade_norm_fail_rows += 1
        for f in fails:
            day.trade_norm_fail[f] += 1


def handle_trade(run, day, fstat, o, t, lineno, sid):
    """Items 2, 3, 5, 6 for one PM_TRADE notification (never deduplicated).

    The row is counted (PM_TRADE total, normalisation population, composition,
    cross-source hash group) even when its `t` is missing or not finite; only
    the receipt-clock computations are skipped for such a row.
    """
    cid, leg, wts = o.get("cid"), o.get("leg"), o.get("wts")
    tok, side = o.get("tok"), o.get("side")
    exch = diagnostic_stamp(o.get("exch"), "exch", day.timestamp_diagnostics, 1000)
    px, sz, tx, raw = o.get("px"), o.get("sz"), o.get("tx"), o.get("raw")
    day.rows["PM_TRADE"] += 1
    fstat["rows"]["PM_TRADE"] += 1
    note_window_row(run, day, cid, wts, "PM_TRADE", t)
    if is_finite_num(exch):
        if fstat["first_exch_ms"] is None:
            fstat["first_exch_ms"] = exch
        fstat["last_exch_ms"] = exch
    # ---- session-scoped accounting (item 2): counters keyed by (session, cid)
    key = (sid, cid)
    if run.reaped[key]:
        run.rows_after_reap[key] += 1
    run.reap_rows[key] += 1
    if key not in run.cid_first:
        run.cid_first[key] = {"file": fstat["name"], "t": t, "day": day.day, "wts": wts}
    run.cid_last[key] = {"file": fstat["name"], "t": t, "day": day.day, "wts": wts}
    if tx is None:
        day.null_tx += 1
        run.reap_null_tx[key] += 1
    else:
        day.tx_seen[tx] += 1
    if "inv" in o:
        day.inv_present += 1
        run.reap_inv[key] += 1
    if isinstance(raw, dict):
        check_trade_normalisation(run, day, o, raw, cid)
    else:
        day.trade_raw_missing += 1
        day.trade_norm_fail_rows += 1
        day.trade_norm_fail["raw_missing"] += 1
    # ---- item 6: composition
    day.side_leg[(str(side), str(leg))] += 1
    run.window_rows[cid][f"PM_TRADE_{side}_{leg}"] += 1
    day.band[price_band_of(px if is_finite_num(px) else None)] += 1
    if is_finite_num(sz):
        day.sizes.append(sz)
        run.pooled_sizes.append(sz)
    # ---- item 4: WS side of the per-window reconciliation (grouped by hash, every row kept);
    #      leg and file day ride along for the section-7 composition split by hash status
    rec = run.recon[cid]                      # opened by note_window_row above
    rec["ws_rows"] += 1
    if tx is None:
        rec["ws_null_tx"] += 1
        note_composition(run, day.day, "null_tx", side, leg, px, sz)
    else:
        rec["ws"].setdefault(hash_key(tx), []).append(
            (sys.intern(tok) if isinstance(tok, str) else tok, sys.intern(side) if isinstance(side, str) else side,
             sz, px, exch, sys.intern(leg) if isinstance(leg, str) else leg, day.day))
    if t is None:
        day.trade_t_missing += 1
        return
    # ---- item 3: receipt minus venue stamp
    if is_finite_num(exch):
        d_ms = (t - exch / 1000.0) * 1000.0
        day.recv_minus_venue_ms.append(d_ms)
        run.pooled_recv_venue_ms.append(d_ms)
    else:
        day.trade_exch_missing += 1
    # ---- item 3: latest tape-preceding GENUINE book of the same (cid, leg)
    ref = run.last_book.get((cid, leg))
    if ref is None:
        day.ref["no_reference"] += 1
    else:
        bt, bexch, bbid, bask = ref
        age = t - bt
        day.book_age_ms.append(age * 1000.0)
        run.pooled_book_age_ms.append(age * 1000.0)
        if age < 0:
            day.ref["negative_age"] += 1      # tape-preceding but receipt-stamped after the trade
        if not is_finite_num(bexch) or not is_finite_num(exch):
            day.ref["venue_stamp_missing"] += 1
        elif bexch > exch:
            day.ref["venue_later_inversion"] += 1
        elif bexch == exch:
            day.ref["venue_equal"] += 1
        else:
            day.ref["venue_earlier"] += 1
        state = book_state(bbid, bask)
        if state == "missing_side":
            day.ref["ref_missing_side"] += 1  # one-sided book: ineligible
        elif state == "invalid_value":
            day.ref["ref_invalid_value"] += 1  # non-numeric / nan / inf / out of [0, 1]: ineligible
        elif state == "locked_crossed":
            day.ref["ref_locked_crossed"] += 1  # locked or crossed: ineligible
        else:
            day.ref["ref_eligible"] += 1
            # item 5: eligible AND within the freshness cap (receipt clock)
            if 0.0 <= age <= CONFIG["reference_freshness_cap_s"]:
                day.fresh_eligible_ref += 1
    # ---- item 5: wait for the next genuine eligible book of this (cid, leg), inside the nominal interval
    if el.is_strict_int(wts) and wts <= t < wts + CONFIG["window_span_s"]:
        day.trades_in_nominal += 1
        # Complete receipt-ordered books are evaluated in process_contract_population.
    else:
        day.trades_outside_nominal += 1


def handle_event(run, day, fstat, o, t, lineno, sid):
    """Item 1/2 lifecycle events: sessions, feeds, subscriptions, reaps, reconnects."""
    ev = o.get("ev")
    day.events[ev] += 1
    fstat["events"][ev] += 1
    if ev == "session_start":
        fstat["session_start"] = {"schema_version": o.get("schema_version"), "session_id": o.get("session_id"),
                                  "args": o.get("args"), "ntp": o.get("ntp"), "t": t, "line": lineno}
        led = run.session_ledger.setdefault(sid, {"session_id": sid, "schema_version": None, "args": None,
                                                  "first_t": None, "last_t": None, "stop_present": False,
                                                  "stop_t": None, "files": []})
        led["schema_version"] = o.get("schema_version")
        led["args"] = o.get("args")
        if is_finite_num(t):
            run.partial_windows.append({"session_id": sid, "wts": window_of(t), "reason": "session_first",
                                        "t": t, "day": day.day})
    elif ev == "session_stop":
        fstat["session_stop_present"] = True
        led = run.session_ledger.get(sid)
        if led is not None:
            led["stop_present"] = True
            led["stop_t"] = t
        if is_finite_num(t):
            run.partial_windows.append({"session_id": sid, "wts": window_of(t), "reason": "session_last",
                                        "t": t, "day": day.day})
    elif ev == "feed_start":
        cid = o.get("cid")
        meta = meta_for(run, cid)
        toks = o.get("tokens_up_dn")
        fs = {"slug": o.get("slug"), "window_ts": o.get("window_ts"), "end_ts": o.get("end_ts"),
              "span": o.get("span"), "tokens_up_dn": toks, "day": day.day, "line": lineno,
              "file": fstat["name"], "t": t, "session_id": sid}
        meta["feed_starts"].append(fs)
        if meta["discovery"] is None:
            meta["discovery"] = {"slug": fs["slug"], "window_ts": fs["window_ts"], "span": fs["span"],
                                 "end_ts": fs["end_ts"]}
        if meta["tokens"] is None and tokens_pair_valid(toks):
            meta["tokens"] = tuple(toks)
        key = (sid, cid)
        if key not in run.discovered:
            end_ts = fs["end_ts"] if is_finite_num(fs["end_ts"]) else (
                fs["window_ts"] + CONFIG["window_span_s"] if isinstance(fs["window_ts"], int) else None)
            run.discovered[key] = {"wts": fs["window_ts"], "end_ts": end_ts, "day": day.day, "t": t,
                                   "file": fstat["name"]}
        if isinstance(o.get("window_ts"), int):
            day.observed_wts.add(o["window_ts"])
            day.wts_cids[o["window_ts"]].add(cid)
            run.window_wts.setdefault(cid, o["window_ts"])
            run.window_day_first.setdefault(cid, day.day)
            run.window_days[cid].add(day.day)
    elif ev == "pm_subscribe":
        cid = o.get("cid")
        meta_for(run, cid)["subscribes"].append(o.get("tokens"))
    elif ev == "window_reap":
        record_reap(run, day, fstat, o, t, lineno, sid)
    elif ev == "ws_reconnect":
        day.ws_reconnect_by_feed[str(o.get("feed"))] += 1
    elif ev == "force_reconnect":
        day.force_reconnect_by_reason[str(o.get("reason"))] += 1


def note_composition(run, day_key, status, side, leg, px, sz):
    """Section 7 omission 4: one PM_TRADE notification into the item-6
    composition of its file day, split by its item-4 hash status (the same
    side x leg, price-band and size definitions as item 6, so the split sums
    to item 6)."""
    comp = run.comp_split.get((day_key, status))
    if comp is None:
        comp = run.comp_split[(day_key, status)] = {"n": 0, "side_leg": Counter(), "band": Counter(),
                                                    "sizes": array("d")}
    comp["n"] += 1
    comp["side_leg"][(str(side), str(leg))] += 1
    comp["band"][price_band_of(px if is_finite_num(px) else None)] += 1
    if is_finite_num(sz):
        comp["sizes"].append(sz)


def split_composition(run, rec):
    """Section 7 omission 4: the item-4 hash status of every WS row of one
    window (shared_1to1: one WS row and one sidecar row share the hash;
    ambiguous: shared with multiplicity > 1 on either side; ws_only: no
    sidecar row has the hash).  Rows with tx None were noted as null_tx when
    read.  Runs after every selected and context sidecar file is processed."""
    ws, sc = rec["ws"], rec["sc"]
    for k, rows in ws.items():
        if k in sc:
            status = "shared_1to1" if len(rows) == 1 and len(sc[k]) == 1 else "ambiguous"
        else:
            status = "ws_only"
        for tok, side, sz, px, exch, leg, day_key in rows:
            note_composition(run, day_key, status, side, leg, px, sz)


def feed_wts(feed):
    """'PM:btc-updown-15m-1789603200' -> 1789603200, else None."""
    if isinstance(feed, str):
        tail = feed.rsplit("-", 1)[-1]
        if tail.isdigit():
            return int(tail)
    return None


def reap_counter_problems(counters):
    """Use the shared strict lifecycle counter validator."""
    return el.reap_counter_problems(counters)


def record_reap(run, day, fstat, o, t, lineno, sid):
    """Item 2: compare a window_reap's counters with the rows of the SAME session.

    A reap counter covers only rows written by the session that emitted it,
    so the comparison uses the (session, cid) row counters.  Status, in
    precedence order:
      unknown_identity    no feed_start of this session and no PM row of this
                          session for the cid in the processed files although
                          the processed chain covers the window -- an
                          undiscovered cid can never match and adds no
                          expected window
      not_comparable_*    the window's rows (or its discovery) may lie in a
                          file of the session this run did not process; the
                          reason says whether that file is absent from the
                          archive (missing day) or outside the --days selection
      duplicate_reap      a second reap for the same (session, cid), never a
                          second match
      invalid_counter     a counter is not a non-negative int (bool rejected)
      mismatch / match    counters against rows
    Every record carries the recorder's emission deadline (REAP_DEADLINE_RULE,
    linger_s and discovery_poll_s from the session header) and whether the
    reap arrived after it (overdue).
    """
    cid = o.get("cid")
    key = (sid, cid)
    run.reaped[key] += 1
    counters = o.get("trades") if isinstance(o.get("trades"), dict) else {}
    invalid = reap_counter_problems(counters)
    rows = {"logged": run.reap_rows[key],
            "rej_token": run.reap_rej[(sid, cid, "token")],
            "rej_field": run.reap_rej[(sid, cid, "field")],
            "no_txhash": run.reap_null_tx[key],
            "inv_field": run.reap_inv[key]}
    disc = run.discovered.get(key)
    wts = disc["wts"] if disc and isinstance(disc["wts"], int) else run.window_wts.get(cid, feed_wts(o.get("feed")))
    if disc and is_finite_num(disc["end_ts"]):
        end_ts = disc["end_ts"]
    else:
        end_ts = wts + CONFIG["window_span_s"] if isinstance(wts, int) else None
    sess = run.sessions.get(sid, {})
    due = end_ts + sess.get("linger_s", CONFIG["default_linger_s"]) if is_finite_num(end_ts) else None
    deadline = reap_emission_deadline(sess, end_ts)
    chain = run.session_chain.get(sid, {})
    lead = run.session_prefetch_lead.get(sid, CONFIG["default_prefetch_lead_s"])
    if chain.get("from_header", False):
        comparable, reason = True, None
    else:
        start = chain.get("cover_start")
        # rows of this window can begin prefetch_lead_s before window_ts; if that
        # instant lies before the processed chain of this session began, rows may
        # be in an unprocessed file and the counter is not comparable here
        comparable = wts is not None and start is not None and (wts - lead) >= start
        reason = chain.get("break_reason")
    identity_known = key in run.discovered or key in run.cid_first
    not_comparable = ("not_comparable_missing_file" if reason == "file_absent_from_archive"
                      else "not_comparable_prior_file_unprocessed")
    diffs = {k: (counters.get(k), rows[k]) for k in rows if counters.get(k) != rows[k]}
    if not identity_known:
        status = "unknown_identity" if comparable else not_comparable
    elif not comparable:
        status = not_comparable
    elif run.reaped[key] > 1:
        status = "duplicate_reap"
    elif invalid:
        status = "invalid_counter"
    elif diffs:
        status = "mismatch"
    else:
        status = "match"
    overdue = is_finite_num(t) and deadline is not None and t > deadline
    run.reap_records.append({"day": day.day, "file": fstat["name"], "line": lineno, "session_id": sid,
                             "cid": cid, "wts": wts, "end_ts": end_ts, "t": t, "counters": counters, "rows": rows,
                             "status": status, "identity_established": identity_known, "invalid_fields": invalid,
                             "reap_due_t": due, "emission_deadline_t": deadline, "overdue": overdue,
                             "reap_index_in_session": run.reaped[key],
                             "diffs": {k: {"counter": a, "rows": b} for k, (a, b) in diffs.items()}})


def handle_reject(run, day, fstat, o, sid):
    """Item 2: PM_TRADE_REJECT rows by reason, session-scoped for the reap check."""
    why = str(o.get("why"))
    day.rows["PM_TRADE_REJECT"] += 1
    fstat["rows"]["PM_TRADE_REJECT"] += 1
    day.reject_by_why[why] += 1
    cid = o.get("cid")
    if cid is None and isinstance(o.get("raw"), dict):
        cid = o["raw"].get("market")
    run.reap_rej[(sid, cid, why)] += 1
    if cid is not None:
        run.window_rows[cid]["PM_TRADE_REJECT"] += 1


# --------------------------------------------------------------------------
# Section 7 uses the shared complete-window eligibility path, never the E1 engine.
# Endpoint rejection reasons are a primary-reason census, not overlapping flags.
# --------------------------------------------------------------------------
def intervening_bucket(n):
    for label, lo, hi in CONFIG["intervening_notification_buckets"]:
        if lo <= n and (hi is None or n <= hi):
            return label
    raise ValueError("negative intervening count")


def process_contract_population(run, rec_files, archive, sessions):
    """Shared, complete-window §4 evaluation. No measurement engine is imported or called.

    Daily notifications are attributed to their source-file date. A window represented
    on two dates appears in both daily window counts; run_population_counts deduplicates
    windows naturally by evaluating each complete window exactly once.
    """
    inputs = el.contract_file_order(
        [el.InputFile(archive / f["name"], f["name"], f["session_id"], f["sha256"]) for f in rec_files]
    )
    dates = {i: recorder_date(f.name) for i, f in enumerate(inputs)}
    session_files = {sid: v["files"] for sid, v in sessions.items()}
    idx = el.index_last_rows(inputs, session_files)
    run.contract_ledger = idx.ledger.summary()
    run.contract_boundaries = [b._asdict() for b in idx.ledger.boundaries()]
    run.contract_population = el.population_counts([])
    run.contract_stream_counts = Counter()
    for w in el.iter_complete_windows(inputs, idx, run.contract_stream_counts):
        # Item 5 is the NEXT eligible observation, not the as-of contract endpoint.
        # Complete-input receipt ordering prevents a later-file earlier stamp being lost.
        eligible_times = {
            leg: sorted(b["t"] for b in books if el.is_genuine(b) and el.book_eligible(b)
                        and is_finite_num(b.get("t")) and utc(b["t"]) is not None)
            for leg, books in w.books.items()
        }
        for tr in w.trades:
            t, wts = tr["t"], tr["wts"]
            if not (is_finite_num(t) and utc(t) is not None and el.is_strict_int(wts)
                    and wts <= t < wts + CONFIG["window_span_s"]):
                continue
            dst = run.days[dates[tr["id"][0]]]
            end = wts + CONFIG["window_span_s"]
            stamps = eligible_times.get(tr["leg"], [])
            j = bisect.bisect_right(stamps, t)
            if j < len(stamps) and stamps[j] < end:
                delta = stamps[j] - t
                for h in CONFIG["next_book_horizons_s"]:
                    dst.next_within[h] += int(delta <= h)
            else:
                dst.next_none_in_run += 1
                if run.run_max_t is not None and end <= run.run_max_t:
                    dst.next_none_window_ended += 1
        ev = el.evaluate_window(
            w,
            idx.ledger,
            {
                sid: {"linger_s": v["linger_s"], "discovery_poll_s": v["discovery_poll_s"]}
                for sid, v in sessions.items()
            },
        )
        run.contract_population = el.merge_population_counts(
            [run.contract_population, el.population_counts([ev])]
        )
        byday = defaultdict(list)
        for nt in ev["notifications"]:
            byday[dates[nt["id"][0]]].append(nt)
        if not byday:
            byday[dates[w.first_row[0]]] = []
        for d, nts in byday.items():
            cd = run.day(d).cd
            cut = dict(ev, notifications=nts)
            cd["population_counts"] = el.merge_population_counts(
                [cd["population_counts"], el.population_counts([cut])]
            )
            cd["windows"].append(
                {
                    "cid": w.cid,
                    "window_ts": ev["identity"].window_ts,
                    "identity_reasons": list(ev["identity"].reasons),
                    "flags": ev["flags"],
                    "excluded": ev["excluded"],
                    "session_boundary_reasons": ev["session_boundary_reasons"],
                    "session_boundary_detail": ev["session_boundary_detail"],
                    "reaps": ev["reaps"],
                    "silence": ev["silence"],
                    "late": ev["late"],
                    "book_counts": ev["book_counts"],
                }
            )
        # A hand-independent file-order reference diagnostic alongside the contract clock ordering.
        legacy = {}
        refs = {}
        for row in sorted(
            [b for rows in w.books.values() for b in rows] + w.trades, key=lambda x: x["seq"]
        ):
            if "bid" in row:
                if el.is_genuine(row) and el.stamp(row, "R") is not None:
                    refs[row["leg"]] = row["seq"]
            else:
                legacy[row["id"]] = refs.get(row["leg"])
        origins = defaultdict(list)
        for tr in w.trades:
            for r in CONTRACT_RULES:
                t = el.stamp(tr, r)
                if t is not None:
                    origins[(tr["leg"], r)].append(t)
        for x in origins.values():
            x.sort()
        for nt in ev["notifications"]:
            cd = run.day(dates[nt["id"][0]]).cd
            cd["measured"] += 1
            defined = {r: [False] * len(CONTRACT_HORIZONS) for r in CONTRACT_RULES}
            for r in CONTRACT_RULES:
                x = nt["rules"][r]
                base = x["baseline"]
                bc = cd["base"][r]
                ec = cd["elig"][r]
                if x["ts_missing"]:
                    bc["ts_missing"] += 1
                    ec["ts_missing"] += 1
                    if r == "R":
                        cd["legacy"]["receipt_origin_unorderable"] += 1
                    continue
                if base is None:
                    bc["invalid_identity"] += 1
                    ec["window_excluded"] += 1
                    continue
                bc["tie_notifications"] += int(bool(base.flags["ts_tie"]))
                bc["tie_rows"] += base.flags["ts_tie"]
                if base.defined:
                    bc["defined"] += 1
                    age = (x["origin"] - base.stamp) * (1000 if r == "R" else 1)
                    bc["age_ms"].append(age)
                    run.pooled_age_ms[r].append(age)
                    bc["pre_window"] += int(bool(x["pre_window_reference"]))
                    if r == "V":
                        bc["retro"][
                            (
                                "undetermined"
                                if x["retrospective"] is None
                                else ("true" if x["retrospective"] else "false")
                            )
                        ] += 1
                else:
                    bc["undefined"][base.reason] += 1
                if r == "R":
                    old = legacy.get(nt["id"])
                    tag = (
                        (
                            "contract_baseline_defined_no_legacy_reference"
                            if old is None
                            else (
                                "same_row"
                                if base.defined and base.row["seq"] == old
                                else "different_row"
                            )
                        )
                        if base.defined
                        else (
                            "neither" if old is None else "legacy_reference_contract_baseline_undefined"
                        )
                    )
                    cd["legacy"][tag] += 1
                # Actual post-window-exclusion population, shared with E1, not merely a baseline count.
                if ev["excluded"]:
                    ec["window_excluded"] += 1
                    continue
                if x["outside_nominal"]:
                    ec["outside_nominal"] += 1
                    continue
                if not base.defined:
                    ec["baseline_undefined"] += 1
                    continue
                ec["population"] += 1
                for hi, key in enumerate(HORIZON_KEYS):
                    ep = x["horizons"][key]
                    if not ep.defined:
                        ec["undefined"][key][ep.reason] += 1
                        continue
                    ec["defined"][key] += 1
                    defined[r][hi] = True
                    ts = origins[(nt["leg"], r)]
                    n = bisect.bisect_right(ts, ep.stamp) - bisect.bisect_right(ts, x["origin"])
                    cd["intervening"][r][key][intervening_bucket(n)] += 1
            for hi, key in enumerate(HORIZON_KEYS):
                rr, vv = defined["R"][hi], defined["V"][hi]
                if rr or vv:
                    cd["rule_common"][key]["both" if rr and vv else ("R_only" if rr else "V_only")] += 1
            for r in CONTRACT_RULES:
                if all(defined[r]):
                    cd["horizon_common"][r] += 1
    for day in run.days.values():
        day.cd["not_measured"]["no_cid"] = day.rows["PM_TRADE"] - day.cd["measured"]
        if day.cd["not_measured"]["no_cid"] < 0:
            raise RuntimeError("shared notification census exceeds parsed rows")


def recorder_date(name):
    return name.split("_")[2].split(".")[0]


def new_file_stat(finfo):
    return {"name": finfo["name"], "sha256": finfo["sha256"], "bytes": finfo["bytes"], "class": finfo["class"],
            "session_id": finfo.get("session_id"), "date": finfo.get("date"),
            "lines": 0, "malformed_lines": 0, "malformed_examples": [],
            "first_t": None, "last_t": None, "min_t": None, "max_t": None,
            "first_exch_ms": None, "last_exch_ms": None,
            "session_start": None, "session_stop_present": False,
            "rows": Counter(), "events": Counter(),
            "wall_minus_mono": {"n": 0, "min": None, "max": None, "max_abs_step": 0.0},
            "t_backsteps": {"count": 0, "max_s": 0.0}}


def update_session_chain(run, sid, sess, finfo, first_t):
    """Coverage chain of this session's processed files (used by the reap
    comparability rule).  The chain is contiguous from the header file when
    the header file was processed and every following calendar day of the
    session has been processed in order; a skipped day breaks it and the
    chain restarts at this file's first row.  The break reason distinguishes
    a day ABSENT from the archive (missing day file) from a day present but
    outside the --days selection."""
    chain = run.session_chain.get(sid)
    is_header_file = sess.get("header_file") == finfo["name"]
    prev_date = chain.get("prev_date") if chain else None
    this_date = finfo["date"]
    if is_header_file:
        run.session_chain[sid] = {"cover_start": first_t, "from_header": True, "break_reason": None,
                                  "prev_date": this_date}
        return
    contiguous = chain is not None and prev_date is not None and day_shift(prev_date, 1) == this_date
    if contiguous:
        chain["prev_date"] = this_date
        return
    prev_day = day_shift(this_date, -1)
    dates = set(sess.get("dates_in_archive", []))
    if prev_day in dates:
        reason = "file_not_selected"           # the previous day's file exists in the archive but was not processed
    elif dates and prev_day >= min(dates):
        reason = "file_absent_from_archive"    # the previous day lies inside the session's date range but has no file
    else:
        reason = "file_not_selected"           # before the session's first archive file: the header file was skipped
    run.session_chain[sid] = {"cover_start": first_t, "from_header": False, "break_reason": reason,
                              "prev_date": this_date}


def process_recorder_file(run, finfo, path, sessions):
    """Item 1 integrity pass over one v3 recorder file; dispatches rows.

    Streams the gz line by line.  Malformed JSON lines are COUNTED (with the
    first line numbers listed) and never skipped silently.  Rows whose `t`
    is missing or not finite are counted under rows_without_t AND dispatched
    to their stream handler (so PM_TRADE totals include them).
    """
    sid = finfo["session_id"]
    day = run.day(finfo["date"])
    timestamp_counts_before = day.timestamp_diagnostics.copy()
    day.sessions.add(sid)
    fstat = new_file_stat(finfo)
    sess = sessions.get(sid, {})
    run.session_prefetch_lead[sid] = sess.get("prefetch_lead_s", CONFIG["default_prefetch_lead_s"])
    led = run.session_ledger.setdefault(sid, {"session_id": sid, "schema_version": sess.get("schema_version"),
                                              "args": sess.get("args"), "first_t": None, "last_t": None,
                                              "stop_present": False, "stop_t": None, "files": []})
    led["files"].append(finfo["name"])
    wm = fstat["wall_minus_mono"]
    prev_t = None
    prev_wm = None
    chain_done = False
    for lineno, raw, o in iter_json_lines(path):
        fstat["lines"] += 1
        if o is None:
            fstat["malformed_lines"] += 1          # counted, never skipped silently
            if len(fstat["malformed_examples"]) < CONFIG["malformed_examples_cap"]:
                fstat["malformed_examples"].append(lineno)
            continue
        t = diagnostic_stamp(o.get("t"), "t", day.timestamp_diagnostics)
        if t is None:
            day.rows["rows_without_t"] += 1       # sub-count: the row is still dispatched below
            fstat["rows"]["rows_without_t"] += 1
            t = None
        else:
            if fstat["first_t"] is None:
                fstat["first_t"] = t
            fstat["last_t"] = t
            if fstat["min_t"] is None or t < fstat["min_t"]:
                fstat["min_t"] = t
            if fstat["max_t"] is None or t > fstat["max_t"]:
                fstat["max_t"] = t
            if not chain_done:
                update_session_chain(run, sid, sess, finfo, t)
                chain_done = True
            if prev_t is not None and t < prev_t:
                fstat["t_backsteps"]["count"] += 1
                if prev_t - t > fstat["t_backsteps"]["max_s"]:
                    fstat["t_backsteps"]["max_s"] = prev_t - t
            prev_t = t
            m = o.get("m")
            if is_finite_num(m):
                d = t - m / 1e9
                wm["n"] += 1
                if wm["min"] is None or d < wm["min"]:
                    wm["min"] = d
                if wm["max"] is None or d > wm["max"]:
                    wm["max"] = d
                if prev_wm is not None and abs(d - prev_wm) > wm["max_abs_step"]:
                    wm["max_abs_step"] = abs(d - prev_wm)
                prev_wm = d
        src = o.get("src")
        if src is not None:
            run.cw_seq += 1                       # source sequence (file-then-line) of every src row, as in E1
            if src == "PM_BOOK":
                handle_book(run, day, fstat, o, t, lineno, sid)
            elif src == "PM_TRADE":
                handle_trade(run, day, fstat, o, t, lineno, sid)
            elif src == "PM_TRADE_REJECT":
                handle_reject(run, day, fstat, o, sid)
            elif src in ("BIN", "CB"):
                day.rows[src] += 1
                fstat["rows"][src] += 1
            else:
                day.rows[f"other_src:{src}"] += 1
                fstat["rows"][f"other_src:{src}"] += 1
        elif o.get("ev") is not None:
            handle_event(run, day, fstat, o, t, lineno, sid)
        else:
            day.rows["unclassified"] += 1
            fstat["rows"]["unclassified"] += 1
    # ---- close the file
    fstat["timestamp_diagnostics"] = dict(day.timestamp_diagnostics - timestamp_counts_before)
    if wm["min"] is not None:
        wm["range"] = wm["max"] - wm["min"]
    else:
        wm["range"] = None
    if fstat["first_t"] is not None:
        if day.first_t is None:
            day.first_t = fstat["first_t"]        # file-order endpoint: first row of the day's first file
        day.last_t = fstat["last_t"]              # file-order endpoint: last row of the day's last file
        if day.min_t is None or fstat["min_t"] < day.min_t:
            day.min_t = fstat["min_t"]
        if day.max_t is None or fstat["max_t"] > day.max_t:
            day.max_t = fstat["max_t"]
        if run.run_min_t is None or fstat["min_t"] < run.run_min_t:
            run.run_min_t = fstat["min_t"]
        if run.run_max_t is None or fstat["max_t"] > run.run_max_t:
            run.run_max_t = fstat["max_t"]
        if led["first_t"] is None or fstat["min_t"] < led["first_t"]:
            led["first_t"] = fstat["min_t"]
        if led["last_t"] is None or fstat["max_t"] > led["last_t"]:
            led["last_t"] = fstat["max_t"]
    if fstat["session_stop_present"]:
        led["stop_present"] = True
    run.session_last_processed[sid] = finfo["name"]
    finfo["scan"] = fstat
    day.files.append(fstat)
    run.processed_files.append(finfo)
    return fstat


def coverage_category(ts, lo, hi):
    """before / within / after / unknown_timestamp of ts relative to [lo, hi]."""
    if not is_finite_num(ts):
        return "unknown_timestamp"
    if lo is None or hi is None:
        return "unknown_coverage"
    if ts < lo:
        return "before"
    if ts > hi:
        return "after"
    return "within"


def process_sidecar_file(run, finfo, path, context_only=False):
    """Item 4: sidecar (Data API) tape; trades grouped by `id` (tx hash), every
    row kept.  Runs AFTER every selected recorder file, so a window first seen
    on the WS side in any processed day receives its sidecar rows from ANY
    selected sidecar file (see SIDECAR FILE PLACEMENT in the module docstring).

    Rows of markets never seen on the WS side in this run are counted under
    markets_without_ws_rows and categorised against the run's WS coverage
    (valid-timestamp extrema of the processed recorder files).

    context_only: the file is an UNSELECTED pinned archive file outside the
    selection, read for the selected windows' markets only (CROSS-SOURCE
    CONTEXT in the module docstring); rows of other markets are skipped and
    counted, nothing is attributed to a day, and the manifest marks the file
    context_only rather than scanned.
    """
    day = None if context_only else run.day(finfo["date"])
    fstat = {"name": finfo["name"], "sha256": finfo["sha256"], "bytes": finfo["bytes"], "class": finfo["class"],
             "date": finfo["date"], "lines": 0, "malformed_lines": 0, "malformed_examples": [],
             "scan_scope": ("context_only: rows of the selected windows' markets only, other rows skipped and counted"
                            if context_only else "selected: whole file"),
             "rows_outside_population": 0,
             "first_ts_recorded": None, "last_ts_recorded": None, "min_ts_recorded": None, "max_ts_recorded": None,
             "first_trade_ts": None, "last_trade_ts": None, "min_trade_ts": None, "max_trade_ts": None,
             "events": Counter(), "gap_reasons": Counter(), "trade_sides": Counter(), "trades": 0,
             "timestamp_diagnostics": Counter(),
             "markets": set(), "markets_without_ws_rows": Counter(),
             "markets_without_ws_rows_by_run_coverage": Counter(),
             "marker_rows_for_markets_without_ws_rows": 0, "dup_ids_in_file": 0}
    ids_in_file = set()
    for lineno, raw, o in iter_json_lines(path):
        fstat["lines"] += 1
        if o is None:
            fstat["malformed_lines"] += 1          # counted, never skipped silently
            if len(fstat["malformed_examples"]) < CONFIG["malformed_examples_cap"]:
                fstat["malformed_examples"].append(lineno)
            continue
        ev = str(o.get("event"))
        fstat["events"][ev] += 1
        tsr = diagnostic_stamp(o.get("ts_recorded"), "ts_recorded", fstat["timestamp_diagnostics"])
        if is_finite_num(tsr):
            if fstat["first_ts_recorded"] is None:
                fstat["first_ts_recorded"] = tsr
            fstat["last_ts_recorded"] = tsr
            if fstat["min_ts_recorded"] is None or tsr < fstat["min_ts_recorded"]:
                fstat["min_ts_recorded"] = tsr
            if fstat["max_ts_recorded"] is None or tsr > fstat["max_ts_recorded"]:
                fstat["max_ts_recorded"] = tsr
        market = o.get("market")
        if market is not None:
            fstat["markets"].add(market)
        rec = run.recon.get(market) if market is not None else None
        if ev == "trade":
            fstat["trades"] += 1
            fstat["trade_sides"][str(o.get("side"))] += 1
            tid = o.get("id")
            trade_ts = diagnostic_stamp(o.get("trade_ts"), "trade_ts", fstat["timestamp_diagnostics"])
            if not context_only:                  # section 7 omission 4: recording lag over the day's sidecar trade rows
                day.cd["sidecar_lag_rows"] += 1
                if is_finite_num(tsr) and is_finite_num(trade_ts):
                    day.cd["sidecar_lag_s"].append(tsr - trade_ts)
                    run.pooled_sidecar_lag.append(tsr - trade_ts)
                else:
                    day.cd["sidecar_lag_missing"] += 1
            if is_finite_num(trade_ts):
                if fstat["first_trade_ts"] is None:
                    fstat["first_trade_ts"] = trade_ts
                fstat["last_trade_ts"] = trade_ts
                if fstat["min_trade_ts"] is None or trade_ts < fstat["min_trade_ts"]:
                    fstat["min_trade_ts"] = trade_ts
                if fstat["max_trade_ts"] is None or trade_ts > fstat["max_trade_ts"]:
                    fstat["max_trade_ts"] = trade_ts
            if tid in ids_in_file:
                fstat["dup_ids_in_file"] += 1
            else:
                ids_in_file.add(tid)
            if rec is None:
                if context_only:                 # not a selected window's market: skipped, counted
                    fstat["rows_outside_population"] += 1
                    continue
                fstat["markets_without_ws_rows"][str(market)] += 1
                fstat["markets_without_ws_rows_by_run_coverage"][
                    coverage_category(trade_ts, run.run_min_t, run.run_max_t)] += 1
                continue
            rec["sc_rows"] += 1
            rec["sc_files"].add(finfo["name"])
            rec["sc_sides"][str(o.get("side"))] += 1
            if is_finite_num(trade_ts):
                if rec["sc_first_ts"] is None or trade_ts < rec["sc_first_ts"]:
                    rec["sc_first_ts"] = trade_ts
                if rec["sc_last_ts"] is None or trade_ts > rec["sc_last_ts"]:
                    rec["sc_last_ts"] = trade_ts
            aid = o.get("asset_id")
            sd = o.get("side")
            rec["sc"].setdefault(hash_key(tid), []).append(
                (sys.intern(aid) if isinstance(aid, str) else aid, sys.intern(sd) if isinstance(sd, str) else sd,
                 o.get("price"), o.get("size"), trade_ts))
        else:
            if ev == "gap":
                fstat["gap_reasons"][str(o.get("reason"))] += 1
            if rec is not None:
                rec["sc_markers"][ev] += 1
                rec["sc_files"].add(finfo["name"])
                if ev == "gap":
                    rec["sc_gap_reasons"][str(o.get("reason"))] += 1
            elif market is not None:
                if context_only:
                    fstat["rows_outside_population"] += 1
                else:
                    fstat["marker_rows_for_markets_without_ws_rows"] += 1
    fstat["markets"] = len(fstat["markets"])
    if context_only:
        finfo["context_scan"] = fstat
        run.context_sidecar.append(finfo)
        return fstat
    finfo["scan"] = fstat
    day.sidecar_files.append(fstat)
    run.processed_sidecar.append(finfo)
    return fstat


def sidecar_context_files(run, sessions, side_all, side_selected):
    """All pinned unselected sidecar files, filtered to selected markets while scanning.
    No finite delay bound is established for API/backfill recording."""
    selected={f['name'] for f in side_selected}
    return [f for f in side_all if f['name'] not in selected]


# --------------------------------------------------------------------------
# finalisation: per-window results that need the whole run
# --------------------------------------------------------------------------
def genuine_book_silences(run, rec):
    """Receipt-clock gaps > silence threshold between consecutive GENUINE PM_BOOK
    rows of the window (both legs, keepalives excluded) on the CLOCK-ORDERED
    stamps.  A coverage statement about genuine observations only -- never a
    disconnection diagnosis: a keepalive establishes no incoming coverage and
    a gap proves no disconnection."""
    stamps = []
    for leg in LEGS:
        st = run.silence.get((rec["wts"], rec["cid"], leg))
        if st is not None:
            stamps.extend(st["stamps"])
    stamps.sort()
    thr = CONFIG["silence_threshold_s"]
    return [(a, b) for a, b in zip(stamps, stamps[1:]) if b - a > thr]


def window_context(run, files, sessions, side_all, rec, lead, tail):
    """Every unread pinned recorder file is possible context; arrival is unbounded.
    This deliberately conservative flag does not assert those files contain this
    market. All pinned sidecar files are read for selected markets separately.
    """
    cid, wts = rec["cid"], rec["wts"]
    end_ts = wts + CONFIG["window_span_s"] if isinstance(wts, int) else None
    first = rec["day_first_seen"]
    unread = []
    for name in sorted(files):
        f = files[name]
        if f.get("scan") is not None or f.get("context_scan") is not None:
            continue
        if f["class"] in ("v3_recorder", "sidecar"):
            unread.append(name)
    reasons = ["maturation_not_established_single_snapshot"]
    newest = max((f["date"] for f in side_all), default=None)
    if newest is not None and utc_day(wts) is not None and newest <= day_shift(utc_day(wts), 1):
        reasons.append("archive_newest_sidecar_file_within_context_horizon")
    for sid in sorted({k[0] for k in run.cid_first if k[1] == cid} | {k[0] for k in run.discovered if k[1] == cid}):
        led = run.session_ledger.get(sid, {})
        sess_files = sessions.get(sid, {}).get("files", [])
        open_at_snapshot = (not led.get("stop_present") and sess_files and led.get("last_t") is not None
                            and run.session_last_processed.get(sid) == sess_files[-1])
        if open_at_snapshot and end_ts is not None and end_ts + tail > led["last_t"]:
            reasons.append(f"session_{sid}_open_at_snapshot_before_reap_deadline")
    return {"preceding": [n for n in unread if files[n]["date"] < first],
            "following": [n for n in unread if files[n]["date"] >= first],
            "unscanned": unread, "beyond_snapshot": bool(reasons), "beyond_reasons": reasons}


def finalize_recon(rec, silences, ctx):
    """Item 4 for one window: hash groups shared / WS-only / sidecar-only,
    ambiguous groups (multiplicity > 1 on either side), field agreement on the
    1:1 groups only, sidecar-only categorised by WS coverage (before / within
    / after / unknown timestamp, 'within' qualified by genuine-book silences,
    before / after qualified by --days context truncation), and the two
    closure flags (unscanned archive context, possible records beyond the
    snapshot) with may_have_later_records as their OR."""
    ws, sc = rec["ws"], rec["sc"]
    ws_keys = set(ws)
    sc_keys = set(sc)
    shared = ws_keys & sc_keys
    ws_only = ws_keys - sc_keys
    sc_only = sc_keys - ws_keys
    first_ws, last_ws = rec["first_ws_t"], rec["last_ws_t"]
    cat = Counter()
    for k in sc_only:
        for row in sc[k]:                     # every sidecar-only ROW is categorised (groups may hold several)
            ts = row[4]
            c = coverage_category(ts, first_ws, last_ws)
            cat[c] += 1
            if c == "within" and any(a <= ts <= b for a, b in silences):
                cat["within_during_genuine_book_silence"] += 1
    sc_only_rows = sum(len(sc[k]) for k in sc_only)
    all_sc_ts = [row[4] for rows in sc.values() for row in rows if is_finite_num(row[4])]
    startup_partial = bool(all_sc_ts) and first_ws is not None and all(ts < first_ws for ts in all_sc_ts)
    amb_ws = amb_sc = 0
    one_to_one = 0
    tok_agree = side_agree = size_agree = 0
    price_gt_tol = 0
    price_diffs = array("d")
    lags = array("d")
    for k in shared:
        wrows, srows = ws[k], sc[k]
        if len(wrows) > 1 or len(srows) > 1:
            amb_ws += len(wrows) > 1
            amb_sc += len(srows) > 1
            continue                          # ambiguous: never compare fields, never pick a row
        one_to_one += 1
        tok, side, sz, px, exch = wrows[0][:5]         # (leg, file day) ride along for section 7
        s_asset, s_side, s_price, s_size, s_ts = srows[0]
        if tok == s_asset:
            tok_agree += 1
        if isinstance(side, str) and isinstance(s_side, str) and side.upper() == s_side.upper():
            side_agree += 1
        if is_finite_num(sz) and is_finite_num(s_size) and abs(sz - s_size) <= CONFIG["sidecar_size_tol"]:
            size_agree += 1
        if is_finite_num(px) and is_finite_num(s_price):
            d = abs(px - s_price)
            price_diffs.append(d)
            if d > CONFIG["sidecar_price_tol"]:
                price_gt_tol += 1
        if is_num(exch) and is_finite_num(s_ts):
            lags.append(s_ts - exch / 1000.0)
    ambiguous = len(shared) - one_to_one
    wts = rec["wts"]
    return {"cid": rec["cid"], "wts": wts, "wts_utc": utc(wts) if is_num(wts) else None,
            "day_first_seen": rec["day_first_seen"], "days": sorted(rec["days"]),
            "spans_day_boundary": len(rec["days"]) > 1,
            "first_ws_t": first_ws, "last_ws_t": last_ws, "ws_rows": rec["ws_rows"],
            "ws_distinct_tx": len(ws_keys), "ws_dup_rows": rec["ws_rows"] - rec["ws_null_tx"] - len(ws_keys),
            "ws_null_tx": rec["ws_null_tx"],
            "genuine_book_silences_gt_threshold": [[a, b] for a, b in silences],
            "sc_rows": rec["sc_rows"], "sc_distinct_id": len(sc_keys), "sc_dup_rows": rec["sc_rows"] - len(sc_keys),
            "sc_first_trade_ts": rec["sc_first_ts"], "sc_last_trade_ts": rec["sc_last_ts"],
            "sidecar_files_with_rows": sorted(rec["sc_files"]),
            "shared": len(shared), "shared_1to1": one_to_one, "ambiguous_hash_groups": ambiguous,
            "ambiguous_ws_multiplicity_gt1": amb_ws, "ambiguous_sc_multiplicity_gt1": amb_sc,
            "ws_only": len(ws_only), "sc_only": len(sc_only), "sc_only_rows": sc_only_rows,
            "sc_only_before_ws_coverage": cat["before"], "sc_only_within_ws_coverage": cat["within"],
            "sc_only_within_ws_coverage_during_genuine_book_silence": cat["within_during_genuine_book_silence"],
            "sc_only_after_ws_coverage": cat["after"], "sc_only_unknown_timestamp": cat["unknown_timestamp"],
            "sc_only_unknown_ws_coverage": cat["unknown_coverage"],
            # --days truncation qualification: 'before' / 'after' coverage records of a window
            # whose preceding / following context sits in an unselected archive file
            "sc_only_before_ws_coverage_context_truncated": cat["before"] if ctx["preceding"] else 0,
            "sc_only_after_ws_coverage_context_truncated": cat["after"] if ctx["following"] else 0,
            "context_truncated_by_selection": {"preceding": ctx["preceding"], "following": ctx["following"]},
            "unscanned_archive_context": bool(ctx["unscanned"]),
            "unscanned_archive_context_files": ctx["unscanned"],
            "possible_records_beyond_snapshot": ctx["beyond_snapshot"],
            "possible_records_beyond_snapshot_reasons": ctx["beyond_reasons"],
            "may_have_later_records": bool(ctx["unscanned"]) or ctx["beyond_snapshot"],
            "startup_partial_all_sidecar_predate_ws": startup_partial,
            "ws_coverage_begins_after_wts": (first_ws is not None and is_num(wts) and first_ws > wts),
            # the sidecar wrote markers for this market but no trade rows in the selected
            # file(s): its trades sit in a sidecar file outside this run
            "sidecar_markers_without_trade_rows": (rec["sc_rows"] == 0 and sum(rec["sc_markers"].values()) > 0),
            "shared_tok_agree": tok_agree, "shared_side_agree": side_agree, "shared_size_agree": size_agree,
            "shared_price_abs_diff_gt_tol": price_gt_tol, "price_abs_diff_dist": dist(price_diffs),
            "sidecar_minus_ws_venue_s_dist": dist(lags),
            "sc_markers": dict(sorted(rec["sc_markers"].items())),
            "sc_gap_reasons": dict(sorted(rec["sc_gap_reasons"].items())),
            "sc_sides": dict(sorted(rec["sc_sides"].items())),
            "_price_diffs": price_diffs, "_lags": lags}


def close_all_windows(run, files, sessions, side_all):
    """Finalize every window's cross-source record -- only after ALL selected
    recorder files and all pinned sidecar context files have been
    processed (no fixed settle delay)."""
    lead, tail = context_margins(sessions)
    for cid in sorted(run.recon, key=str):
        rec = run.recon[cid]
        split_composition(run, rec)           # section 7 omission 4: composition by hash status
        ctx = window_context(run, files, sessions, side_all, rec, lead, tail)
        run.recon_done[rec["day_first_seen"]].append(finalize_recon(rec, genuine_book_silences(run, rec), ctx))
    run.recon.clear()


def close_day_trade_level(run, day):
    """Compute the day's trade-level distributions and drop the sample arrays."""
    qp = CONFIG["quantile_points"]
    day.distributions = {
        "recv_minus_venue_ms": dist(day.recv_minus_venue_ms, qp),
        "book_age_ms": dist(day.book_age_ms, qp),
        "trade_size": dist(day.sizes, CONFIG["size_quartile_points"]),
    }
    dup_hashes = sum(1 for v in day.tx_seen.values() if v > 1)
    dup_rows = sum(v - 1 for v in day.tx_seen.values() if v > 1)
    day.dup_tx = {"distinct_tx": len(day.tx_seen), "hashes_seen_more_than_once": dup_hashes,
                  "extra_notifications_with_repeated_hash": dup_rows,
                  "note": "notifications are NOT deduplicated; identity is (file sha256, line number)"}
    day.tx_seen = Counter()
    day.recv_minus_venue_ms = array("d")
    day.book_age_ms = array("d")
    day.sizes = array("d")


def finalize_silence(run):
    """Item 1: per (window, leg) silence rows, including legs never observed.

    The first / longest / trailing gaps are computed on the CLOCK-ORDERED
    genuine stamps inside [window_ts, end_ts) (stable sort: ties keep file
    order); file-order backsteps are reported in their own column and never
    manufacture a gap (CLOCK-ORDER BINDING).
    """
    span = CONFIG["window_span_s"]
    thr = CONFIG["silence_threshold_s"]
    for cid, wts in run.window_wts.items():
        for leg in LEGS:
            key = (wts, cid, leg)
            if key not in run.silence:
                run.silence[key] = new_silence_state(run.window_day_first[cid], wts, cid, leg)
    # receipt span actually covered by the processed files (timestamp extrema):
    # a (window, leg) whose nominal interval is not inside it is silent by
    # construction (its rows lie in a file outside this run), so that case is marked
    run_first, run_last = run.run_min_t, run.run_max_t
    rows = []
    for key in sorted(run.silence, key=lambda k: (k[0], str(k[1]), str(k[2]))):
        st = run.silence[key]
        wts = st["wts"]
        end_ts = wts + span
        inside = sorted(t for t in st["stamps"] if wts <= t < end_ts)
        n_in = len(inside)
        if n_in:
            first_gap = inside[0] - wts
            trailing = end_ts - inside[-1]
            longest = max((b - a for a, b in zip(inside, inside[1:])), default=0.0)
        else:                                                                       # no genuine row at all: silent for the whole window
            first_gap = trailing = longest = float(span)
        breach = first_gap > thr or longest > thr or trailing > thr                 # strict: 60.0 s does not breach a 60 s threshold
        in_span = (run_first is not None and run_first <= wts and end_ts <= run_last)
        rows.append({"day": st["day"], "window_ts": wts, "cid": st["cid"], "leg": st["leg"],
                     "genuine_rows_in_window": n_in, "genuine_rows_outside_window": st["n_out"],
                     "first_gap_s": first_gap, "longest_gap_s": longest, "trailing_gap_s": trailing,
                     "breaches_threshold": breach, "interval_in_run_span": in_span,
                     "file_order_backsteps": st["file_order_backsteps"]})
    return rows


def classify_missing_reap(run, sessions, files, sid, due):
    """Reason category for a (session, window) whose reap is absent; `due` is
    the recorder's nominal emission allowance (reap_emission_deadline), not
    end_ts + linger_s alone.

    reap_missing_session_stopped          session_stop observed at or before the deadline
    reap_missing_file_absent_from_archive the deadline's day has no file for the session (missing day)
    reap_missing_file_not_selected        the deadline's day file exists but is outside --days
    reap_missing_session_open_at_snapshot no stop, the session's last archive file was processed
                                          and ends before the deadline
    reap_missing_unexplained              the processed data covers the deadline, no reap seen
    """
    led = run.session_ledger.get(sid, {})
    sess = sessions.get(sid, {})
    dates = sess.get("dates_in_archive", [])
    processed_dates = sorted({files[n]["date"] for n in led.get("files", []) if n in files})
    if due is None:
        return "reap_missing_unexplained"
    if led.get("stop_present") and is_num(led.get("stop_t")) and led["stop_t"] <= due:
        return "reap_missing_session_stopped"
    due_day = utc_day(due)
    if due_day is None:
        return "unorderable_reap_deadline"
    if dates and dates[0] <= due_day <= dates[-1]:
        if due_day not in set(dates):
            return "reap_missing_file_absent_from_archive"
        if due_day not in set(processed_dates):
            return "reap_missing_file_not_selected"
    last_t = led.get("last_t")
    if last_t is not None and last_t < due:
        nxt = day_shift(processed_dates[-1], 1) if processed_dates else None
        if nxt is not None and nxt in set(dates):
            return "reap_missing_file_not_selected"
        if nxt is not None and dates and nxt <= dates[-1]:
            return "reap_missing_file_absent_from_archive"
        return "reap_missing_session_open_at_snapshot"
    return "reap_missing_unexplained"


def finalize_reaps(run, sessions, files):
    """Item 2: lifecycle expectations from DISCOVERED windows.  Every
    (session, cid) seen in a feed_start of that session -- or carrying PM rows
    -- is expected to have exactly one reap once its emission deadline
    (end_ts + linger_s + discovery_poll_s + loop wait) lies inside the
    session's processed span; a window without a reap is listed with its
    reason category.  Independent of whether the window had any trade.  A
    reap for a cid that is neither discovered nor carrying rows adds no
    expectation (it is recorded as unknown_identity)."""
    # record_reap records provenance at encounter time. Counter equality is a
    # complete-input decision: later notifications/rejects still belong to this reap.
    for rec in run.reap_records:
        sid, cid = rec["session_id"], rec["cid"]
        key = (sid, cid)
        final_rows = {"logged": run.reap_rows[key],
                      "rej_token": run.reap_rej[(sid, cid, "token")],
                      "rej_field": run.reap_rej[(sid, cid, "field")],
                      "no_txhash": run.reap_null_tx[key], "inv_field": run.reap_inv[key]}
        rec["rows"] = final_rows
        rec["diffs"] = {k: {"counter": rec["counters"].get(k), "rows": v}
                        for k, v in final_rows.items() if rec["counters"].get(k) != v}
        known = key in run.discovered or key in run.cid_first
        rec["identity_established"] = known
        if not rec["status"].startswith("not_comparable"):
            if not known:
                rec["status"] = "unknown_identity"
            elif run.reaped[key] > 1:
                rec["status"] = "duplicate_reap"
            elif rec["invalid_fields"]:
                rec["status"] = "invalid_counter"
            else:
                rec["status"] = "mismatch" if rec["diffs"] else "match"
    missing = []
    expected = {}
    for key, disc in run.discovered.items():
        expected[key] = {"wts": disc["wts"], "end_ts": disc["end_ts"], "day": disc["day"], "source": "feed_start"}
    for key, first in run.cid_first.items():
        if key not in expected:
            wts = run.window_wts.get(key[1], first.get("wts"))
            end_ts = wts + CONFIG["window_span_s"] if isinstance(wts, int) else None
            expected[key] = {"wts": wts, "end_ts": end_ts, "day": first["day"], "source": "pm_rows_without_feed_start"}
    for key in sorted(expected, key=lambda k: (str(k[0]), str(k[1]))):
        if run.reaped[key]:
            continue
        sid, cid = key
        exp = expected[key]
        sess = sessions.get(sid, {})
        linger = sess.get("linger_s", CONFIG["default_linger_s"])
        due = exp["end_ts"] + linger if is_finite_num(exp["end_ts"]) else None       # earliest possible emission
        deadline = reap_emission_deadline(sess, exp["end_ts"])                        # nominal emission allowance
        reason = classify_missing_reap(run, sessions, files, sid, deadline)
        first, last = run.cid_first.get(key), run.cid_last.get(key)
        day = last["day"] if last else exp["day"]
        missing.append({"session_id": sid, "cid": cid, "wts": exp["wts"], "end_ts": exp["end_ts"],
                        "reap_due_t": due, "reap_due_utc": utc(due),
                        "reap_deadline_t": deadline, "reap_deadline_utc": utc(deadline),
                        "expectation_source": exp["source"],
                        "reason": reason, "day": day,
                        "rows": {"logged": run.reap_rows[key],
                                 "rej_token": run.reap_rej[(sid, cid, "token")],
                                 "rej_field": run.reap_rej[(sid, cid, "field")],
                                 "no_txhash": run.reap_null_tx[key],
                                 "inv_field": run.reap_inv[key]},
                        "first_row_t": first["t"] if first else None, "last_row_t": last["t"] if last else None})
    return missing, expected


def finalize_identity(run):
    """Item 2: discovery / subscription / token-leg agreement per cid."""
    out = {}
    span = CONFIG["window_span_s"]
    prefix = CONFIG["slug_prefix"]
    for cid in sorted(run.window_meta, key=str):
        meta = run.window_meta[cid]
        fs = meta["feed_starts"]
        tuples = {(f["slug"], f["window_ts"], f["end_ts"], f["span"],
                   tuple(f["tokens_up_dn"]) if isinstance(f["tokens_up_dn"], list) else repr(f["tokens_up_dn"]))
                  for f in fs}
        first = fs[0] if fs else None
        toks = first["tokens_up_dn"] if first else None
        tokens_valid = tokens_pair_valid(toks)
        subs = meta["subscribes"]
        subs_ok = (all(isinstance(s, list) and len(s) == 2 and set(s) == set(toks or ()) for s in subs)
                   if subs else None)
        wts = first["window_ts"] if first else None
        slug_ok = (first["slug"] == f"{prefix}{wts}") if first else None
        end_ok = (is_num(first["end_ts"]) and is_num(wts) and first["end_ts"] == wts + span) if first else None
        span_ok = (first["span"] == CONFIG["window_span_min"]) if first else None
        out[cid] = {"cid": cid, "day_first_seen": run.window_day_first.get(cid),
                    "feed_start_count": len(fs), "feed_starts_agree": (len(tuples) <= 1),
                    "feed_start_days": sorted({f["day"] for f in fs}),
                    "feed_start_sessions": sorted({str(f["session_id"]) for f in fs}),
                    "tokens_up_dn_valid_pair": tokens_valid, "pm_subscribe_count": len(subs),
                    "pm_subscribe_tokens_equal_pair": subs_ok, "slug_matches_window_ts": slug_ok,
                    "end_ts_equals_window_ts_plus_span": end_ok, "span_matches_config": span_ok, "window_ts": wts}
    return out


# --------------------------------------------------------------------------
# report assembly
# --------------------------------------------------------------------------
def clean(obj):
    """Make a structure JSON-serialisable and deterministic (sets sorted,
    Counters -> dicts, tuples -> lists, private keys dropped)."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))
                if not str(k).startswith("_")}
    if isinstance(obj, (set, frozenset)):
        return sorted(clean(x) for x in obj)
    if isinstance(obj, (list, tuple, array)):
        return [clean(x) for x in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def file_stat_public(fstat):
    out = dict(fstat)
    for k in ("first_t", "last_t", "min_t", "max_t"):
        if k in fstat:
            out[f"{k}_utc"] = utc(fstat.get(k))
    if "first_exch_ms" in fstat:
        out["first_exch_utc"] = utc(fstat["first_exch_ms"] / 1000.0) if is_num(fstat["first_exch_ms"]) else None
        out["last_exch_utc"] = utc(fstat["last_exch_ms"] / 1000.0) if is_num(fstat["last_exch_ms"]) else None
    wm = fstat.get("wall_minus_mono")
    if wm:
        # min/max are clock offsets of ~1.8e9 s: keep full precision; only the derived range/step are rounded
        out["wall_minus_mono"] = {k: (sig(v) if k in ("range", "max_abs_step") else v) for k, v in wm.items()}
    if fstat.get("session_start"):
        ss = dict(fstat["session_start"])
        ss["t_utc"] = utc(ss.get("t"))
        out["session_start"] = ss
    return out


def session_coverage(run, sessions, files, day_key):
    """Per v3 session, its coverage facts for the slots of one UTC day
    (EXPECTED WINDOWS in the module docstring): start = header time
    (archive-wide classification), end = session_stop when processed,
    +inf when the archive holds a later dated file of the session (the
    recorder writes a dated file only while alive), else the last stamped row
    of its processed files, else None (its file for the day was not
    processed); plus the session's files for the day and which of them were
    processed."""
    out = []
    for sid, s in sorted(sessions.items()):
        if s["class"] != "v3_recorder" or not is_finite_num(s.get("header_t")):
            continue
        led = run.session_ledger.get(sid, {})
        dates = s["dates_in_archive"]
        if led.get("stop_present") and is_finite_num(led.get("stop_t")):
            end = led["stop_t"]
        elif dates and dates[-1] > day_key:
            end = float("inf")
        elif led.get("last_t") is not None:
            end = led["last_t"]
        else:
            end = None
        processed = set(led.get("files", []))
        day_files = [n for n in s["files"] if files[n]["date"] == day_key]
        out.append({"sid": sid, "start": s["header_t"], "end": end, "last_date": dates[-1] if dates else None,
                    "day_files": day_files, "processed": [n for n in day_files if n in processed],
                    "covers_date": bool(dates) and dates[0] <= day_key <= dates[-1]})
    return out


def day_window_slots(run, day, sessions, files):
    """Item 1: the day's m15 slots, which are expected, which were observed,
    and the reason for every expected slot that was not (EXPECTED WINDOWS in
    the module docstring).  Never derived from the day's surviving rows: a
    slot is expected when a session covers it (or when it was observed at
    all), and the reason distinguishes missing coverage, deliberately
    unselected context, session-rotation gaps and legitimate snapshot
    partials."""
    span = CONFIG["window_span_s"]
    day_start = int(datetime.strptime(day.day, "%Y%m%d").replace(tzinfo=timezone.utc).timestamp())
    slots = list(range(day_start, day_start + 86400, span))
    observed_any = set(run.window_wts.values())
    for d in run.days.values():
        observed_any |= d.observed_wts
    cov = session_coverage(run, sessions, files, day.day)
    capture_start = min((c["start"] for c in cov), default=None)
    latest = max(cov, key=lambda c: (c["last_date"] or "", c["start"])) if cov else None
    expected, observed, missing, partial = [], [], [], []
    for w in slots:
        w_end = w + span
        covering = [c for c in cov if c["start"] < w_end and (c["end"] is None or c["end"] >= w)]
        if w in observed_any:
            expected.append(w)
            observed.append(w)
            continue
        if covering:
            sids = [c["sid"] for c in covering]
            if any(c["processed"] for c in covering):
                reason = "missing_coverage"
                detail = f"covered by session(s) {', '.join(sids)} whose file for this date was processed; no feed_start and no PM row"
            elif any(c["day_files"] for c in covering):
                reason = "unselected_context"
                names = sorted(n for c in covering for n in c["day_files"])
                detail = f"covered by session(s) {', '.join(sids)}; the file(s) for this date exist in the archive but were not selected: {', '.join(names)}"
            else:
                reason = "missing_coverage"
                detail = f"covered by session(s) {', '.join(sids)} but the archive holds no file of the session for this date (missing_day_files)"
            expected.append(w)
            missing.append({"window_ts": w, "window_ts_utc": utc(w), "reason": reason, "sessions": sids, "detail": detail})
            continue
        if capture_start is None or w_end <= capture_start:
            partial.append({"window_ts": w, "window_ts_utc": utc(w), "detail": "before the first v3 session_start in the archive"})
        elif latest is not None and latest["end"] is not None and latest["start"] < w_end and latest["end"] < w:
            partial.append({"window_ts": w, "window_ts_utc": utc(w),
                            "detail": f"after the end of the last session {latest['sid']} (session_stop or last stamped row at the snapshot)"})
        else:
            prev_end = max((c["end"] for c in cov if c["end"] is not None and c["end"] < w), default=None)
            next_start = min((c["start"] for c in cov if c["start"] >= w_end), default=None)
            expected.append(w)
            missing.append({"window_ts": w, "window_ts_utc": utc(w), "reason": "session_rotation_partial", "sessions": [],
                            "detail": f"between a session end at {utc(prev_end)} and the next session_start at {utc(next_start)}"})
    return {"slots": slots, "expected": expected, "observed": observed, "missing": missing, "snapshot_partial": partial,
            "sessions_covering_date": [c["sid"] for c in cov if c["covers_date"]]}


def session_chain_public(run, sessions, files, sid):
    """File-chain facts of one session: archive dates, processed dates,
    deliberately unprocessed dates (outside --days) and missing day files."""
    sess = sessions.get(sid, {})
    led = run.session_ledger.get(sid, {})
    dates = sess.get("dates_in_archive", [])
    processed = sorted({files[n]["date"] for n in led.get("files", []) if n in files})
    chain = run.session_chain.get(sid, {})
    return {"session_id": sid, "dates_in_archive": dates, "dates_processed": processed,
            "dates_not_selected": [d for d in dates if d not in set(processed)],
            "missing_day_files": sess.get("missing_day_files", []),
            "header_file": sess.get("header_file"),
            "header_file_processed": sess.get("header_file") in set(led.get("files", [])),
            "chain_contiguous_from_header": bool(chain.get("from_header", False)),
            "chain_break_reason": chain.get("break_reason")}


def composition_block(comp):
    """Item-6 style composition of one hash-status population (counts, bands, size quartiles)."""
    bands = CONFIG["price_bands"]
    labels = [price_band_label(lo, hi, i == len(bands) - 1) for i, (lo, hi) in enumerate(bands)]
    band = comp["band"] if comp else Counter()
    return {"notifications": comp["n"] if comp else 0,
            "side_leg": {f"{s}_{lg}": v for (s, lg), v in sorted((comp["side_leg"] if comp else Counter()).items())},
            "price_bands_on_px": {lab: band.get(lab, 0) for lab in labels},
            "price_outside_or_missing": {"outside": band.get("outside", 0), "missing": band.get("missing", 0)},
            "size_quartiles": dist(comp["sizes"] if comp else [], CONFIG["size_quartile_points"])}


def build_contract_section(run, day, cross, selector):
    """Section 7 of one day: the four omissions of QMS #83, finished with the
    E1 selectors (CONTRACT ELIGIBILITY DIAGNOSTICS in the module docstring).
    Counts and distributions only, each with its population; no revision."""
    cd = day.cd
    trades = day.rows["PM_TRADE"]
    not_measured = {k: cd["not_measured"].get(k, 0) for k in ("no_cid",)}
    population = {"pm_trade_notifications": trades, "measured": cd["measured"], "not_measured": not_measured,
                  "reconciles": cd["measured"] + sum(not_measured.values()) == trades,
                  "note": "every PM_TRADE row of the day's recorder files, identity (file sha256, line), never "
                          "deduplicated; every row with a cid is retained in the shared census, including late "
                          "rows and identity-conflicting windows. Only rows without a cid are unassigned."}
    # ---- omission 1: reference ages under both rules
    ref = {}
    for r in CONTRACT_RULES:
        b = cd["base"][r]
        blk = {"rule": ("R: latest genuine PM_BOOK of the same (cid, leg) by receipt t (ties by source sequence) strictly "
                        "before the notification's t, validated (eligible, origin - stamp <= 2 s, stamp < origin)"
                        if r == "R" else
                        "V: latest genuine PM_BOOK of the same (cid, leg) by venue exch (ties by source sequence) strictly "
                        "before the notification's exch, validated (eligible, origin - stamp <= 2000 ms, stamp < origin)"),
               "selector": "el.select_baseline(books_%s, origin, %r, window_start=%s%s)" % (
                   r, r, "window_ts" if r == "R" else "1000*window_ts", "" if r == "R" else ", receipt_origin=t"),
               "notifications": cd["measured"], "ts_missing": b["ts_missing"],
               "baseline_defined": b["defined"],
               "invalid_identity_not_evaluated": b["invalid_identity"],
               "ts_tie_notifications": b["tie_notifications"], "ts_tie_rows": b["tie_rows"],
               "baseline_undefined_by_reason": {k: b["undefined"].get(k, 0) for k in BASELINE_REJECTIONS},
               "age_ms": dist(b["age_ms"]),
               "age_definition": "origin - reference stamp over DEFINED baselines, milliseconds (R: receipt seconds x 1000)",
               "pre_window_reference": share(b["pre_window"], b["defined"])}
        if r == "V":
            blk["retrospective_true"] = b["retro"].get("true", 0)
            blk["retrospective_false"] = b["retro"].get("false", 0)
            blk["retrospective_undetermined"] = b["retro"].get("undetermined", 0)
            blk["retrospective_definition"] = ("over DEFINED V baselines: the reference row was received (t) after "
                                               "the notification's t; undetermined when either receipt stamp is unorderable")
        ref[r] = blk
    lg = cd["legacy"]
    ref["legacy_receipt_reference_vs_contract_R"] = {
        "definition": "item 3's reference_book is the latest genuine book of the same (cid, leg) PRECEDING the "
                      "notification in FILE order; the contract R baseline is selected in receipt-CLOCK order; "
                      "same_row / different_row compare the two selected rows when the contract baseline is "
                      "defined (the selector returns no row for an undefined baseline)",
        **{k: lg.get(k, 0) for k in ("same_row", "different_row", "legacy_reference_contract_baseline_undefined",
                                      "contract_baseline_defined_no_legacy_reference", "neither",
                                      "receipt_origin_unorderable")},
        "selections_differ": lg.get("different_row", 0) + lg.get("contract_baseline_defined_no_legacy_reference", 0)}
    # ---- omission 2: eligibility and rejection per rule and horizon
    elig_out = {}
    for r in CONTRACT_RULES:
        e = cd["elig"][r]
        elig_out[r] = {
            "population": {"measured": cd["measured"], "excluded_ts_missing": e["ts_missing"],
                           "excluded_baseline_undefined": e["baseline_undefined"],
                           "excluded_window": e["window_excluded"],
                           "excluded_outside_nominal": e["outside_nominal"], "population": e["population"]},
            "horizons": {k: {"defined": e["defined"].get(k, 0),
                             "undefined_by_reason": {x: e["undefined"][k].get(x, 0) for x in HORIZON_REJECTIONS}}
                         for k in HORIZON_KEYS}}
    elig_out["definition"] = ("after ALL shared window exclusions, over notifications with a DEFINED baseline whose origin lies in the "
                              "nominal interval [window_ts, end_ts) on the rule's clock: el.select_clock_horizon / "
                              "el.select_event_horizon with window_end = end_ts (x1000 under V) and the session "
                              "boundaries of SESSION_BOUNDARY_RULE; 'defined' is the selector's endpoint definition "
                              "(no revision is formed, so the side sign plays no part)")
    elig_out["horizons_s_and_k"] = {"clock_s": list(el.CONTRACT["clock_horizons_s"]),
                                    "event_k": list(el.CONTRACT["event_horizons_k"])}
    # ---- omission 3: common populations and intervening notifications
    common = {
        "rule_common": {k: {x: cd["rule_common"][k].get(x, 0) for x in ("both", "R_only", "V_only")} for k in HORIZON_KEYS},
        "rule_common_definition": "per horizon: notifications whose endpoint is defined (in the omission-2 population) "
                                  "under both rules, under R only, under V only",
        "horizon_common": {r: cd["horizon_common"].get(r, 0) for r in CONTRACT_RULES},
        "horizon_common_definition": "per rule: notifications defined at all seven horizons",
        "intervening_notifications": {r: {k: {lab: cd["intervening"][r][k].get(lab, 0)
                                              for lab, _lo, _hi in CONFIG["intervening_notification_buckets"]}
                                          for k in HORIZON_KEYS} for r in CONTRACT_RULES},
        "intervening_definition": "for each DEFINED endpoint: the number of OTHER PM_TRADE notifications of the same "
                                  "(cid, leg) whose origin on the rule's clock lies in (origin, endpoint_stamp], "
                                  "bucketed by CONFIG intervening_notification_buckets",
    }
    # ---- omission 4: matched / unmatched composition and recording lag
    by = {st: composition_block(run.comp_split.get((day.day, st))) for st in HASH_STATUSES}
    summed_sl, summed_band = Counter(), Counter()
    for st in HASH_STATUSES:
        comp = run.comp_split.get((day.day, st))
        if comp:
            summed_sl.update(comp["side_leg"])
            summed_band.update(comp["band"])
    lags = cd["sidecar_lag_s"]
    composition = {
        "hash_status_definition": "item-4 hash grouping of the notification's window (window-attributed, over its "
                                  "whole sidecar context): shared_1to1 = one WS row and one sidecar row share the hash; "
                                  "ambiguous = shared with multiplicity > 1 on either side; ws_only = no sidecar row "
                                  "has the hash; null_tx = the notification carries no transaction hash.  Each "
                                  "notification is counted on its own file day, so the split sums to item 6",
        "by_hash_status": by,
        "reconciles_with_item6": (sum(v["notifications"] for v in by.values()) == trades
                                  and summed_sl == day.side_leg and summed_band == day.band),
        "sidecar_recording_lag_s": {
            "definition": "ts_recorded - trade_ts, seconds, over the trade rows of the day's selected sidecar file",
            "trade_rows": cd["sidecar_lag_rows"], "with_both_stamps": len(lags),
            "missing_or_invalid_stamp": cd["sidecar_lag_missing"], "negative": sum(1 for x in lags if x < 0),
            "dist": dist(lags)},
        "sidecar_minus_ws_venue_s_dist": cross.get("sidecar_minus_ws_venue_s_dist"),
        "sidecar_minus_ws_venue_note": "as in 4_cross_source: sidecar trade_ts - WS exch/1000 over shared 1:1 groups "
                                       "of the windows attributed to this day",
    }
    return {
        "label": "contract eligibility diagnostics (section-4 selectors; counts only, no revision)",
        "selector_module": selector,
        "scope_note": CONTRACT_SCOPE_NOTE,
        "finalisation_rule": FINALISATION_RULE,
        "session_boundaries_rule": SESSION_BOUNDARY_RULE,
        "session_boundaries": run.contract_boundaries,
        "population_counts": cd["population_counts"],
        "window_ledger": cd["windows"],
        "run_population_counts": run.contract_population,
        "window_exclusions_note": "All shared section-4.3 exclusions applied. Daily window counts may overlap across file dates; run_population_counts counts complete windows once.",
        "population": population,
        "contract_inversion_present": {r:cd["population_counts"]["rules"][r]["diagnostics"] for r in CONTRACT_RULES},
        "1_reference_ages": ref,
        "2_horizon_eligibility": elig_out,
        "3_common_populations": common,
        "4_matched_unmatched_composition": composition,
    }


def build_day_report(run, day, silence_rows, reap_missing, identity, recon_by_cid, sessions, files, late_records,
                     selector):
    """Assemble the section-3.7 report for one day (items 1-6 in order)."""
    cap = CONFIG["listing_cap"]
    trades = day.rows["PM_TRADE"]
    genuine = day.rows["PM_BOOK_genuine"]
    keep = day.rows["PM_BOOK_keepalive"]
    # ---- item 1
    slots = day_window_slots(run, day, sessions, files)
    exp = slots["expected"]
    missing_wts = [m["window_ts"] for m in slots["missing"]]
    extra_wts = sorted(day.observed_wts - set(slots["slots"]))
    dup_cid = [{"window_ts": w, "cids": sorted(c)} for w, c in sorted(day.wts_cids.items()) if len(c) > 1]
    day_sil = [r for r in silence_rows if r["day"] == day.day]
    breaching = [r for r in day_sil if r["breaches_threshold"]]
    partial = [dict(p, wts_utc=utc(p["wts"]), cids=sorted(day.wts_cids.get(p["wts"], ())))
               for p in run.partial_windows if p["day"] == day.day]
    covering = slots["sessions_covering_date"]
    chains = [session_chain_public(run, sessions, files, sid) for sid in sorted(set(day.sessions) | set(covering))]
    missing_days = sorted({d for c in chains for d in c["missing_day_files"]})
    integrity = {
        "first_t": day.first_t, "first_t_utc": utc(day.first_t), "last_t": day.last_t, "last_t_utc": utc(day.last_t),
        "min_t": day.min_t, "min_t_utc": utc(day.min_t), "max_t": day.max_t, "max_t_utc": utc(day.max_t),
        "endpoints_note": "first_t/last_t are the first and last recorded rows in file order; min_t/max_t are the "
                          "valid-timestamp extrema (the tape has backsteps)",
        "sessions": sorted(day.sessions), "sessions_covering_day": covering, "files": [f["name"] for f in day.files],
        "session_file_chain": chains, "missing_day_files": missing_days,
        "lines": sum(f["lines"] for f in day.files), "malformed_lines": sum(f["malformed_lines"] for f in day.files),
        "rows_by_stream": dict(day.rows),
        "rows_by_stream_note": "rows_without_t is a SUB-count of rows (also counted in their stream) whose t is "
                               "missing, not finite, or outside the ancillary UTC calendar range; item 3 counts these separately",
        "keepalive_share_of_pm_book": share(keep, keep + genuine + day.rows["PM_BOOK_keepalive_anomaly"]),
        "events": dict(day.events), "ws_reconnect_by_feed": dict(day.ws_reconnect_by_feed),
        "force_reconnect_by_reason": dict(day.force_reconnect_by_reason),
        "windows": {"basis": COVERAGE_BASIS, "slots_in_day": len(slots["slots"]),
                    "expected": len(exp), "observed": len(slots["observed"]), "missing": len(slots["missing"]),
                    "missing_by_reason": dict(Counter(m["reason"] for m in slots["missing"])),
                    "expected_window_ts_range": [exp[0], exp[-1]] if exp else None,
                    "missing_window_ts": missing_wts, "missing_window_ts_utc": [utc(w) for w in missing_wts],
                    "missing_windows": slots["missing"][:cap],
                    "missing_windows_listing_truncated": len(slots["missing"]) > cap,
                    "snapshot_partial_window_ts": [p["window_ts"] for p in slots["snapshot_partial"]],
                    "snapshot_partial_windows": slots["snapshot_partial"][:cap],
                    "observed_in_day_files": len(day.observed_wts),
                    "observed_not_expected": extra_wts,
                    "observed_not_expected_note": "window_ts observed in this day's files that are not calendar slots "
                                                  "of the day (e.g. the next day's 00:00 window prefetched before "
                                                  "midnight); observed slots are always expected",
                    "duplicate_cid_per_window_ts": dup_cid},
        "partial_windows": partial,
        "silence": {"threshold_s": CONFIG["silence_threshold_s"], "window_legs": len(day_sil),
                    "breaching_window_legs": len(breaching),
                    "breaching_window_legs_interval_in_run_span": sum(1 for r in breaching if r["interval_in_run_span"]),
                    "breaching_window_legs_interval_outside_run_span": sum(1 for r in breaching if not r["interval_in_run_span"]),
                    "breaching_windows_distinct": len({(r["window_ts"], r["cid"]) for r in breaching}),
                    "breaching": breaching[:cap], "breaching_listing_truncated": len(breaching) > cap,
                    "first_gap_s_dist": dist([r["first_gap_s"] for r in day_sil]),
                    "longest_gap_s_dist": dist([r["longest_gap_s"] for r in day_sil]),
                    "trailing_gap_s_dist": dist([r["trailing_gap_s"] for r in day_sil])},
    }
    # ---- item 2
    day_ids = [identity[c] for c in identity if identity[c]["day_first_seen"] == day.day]
    cids_with_rows = {c for c in run.window_wts if run.window_day_first.get(c) == day.day}
    no_feed_start = sorted(c for c in cids_with_rows if not run.window_meta.get(c, {}).get("feed_starts"))
    reaps_day = [r for r in run.reap_records if r["day"] == day.day]
    missing_day = [m for m in reap_missing if m["day"] == day.day]
    status_counts = Counter(r["status"] for r in reaps_day)
    nc_counts = Counter(r["status"] for r in reaps_day if r["status"].startswith("not_comparable"))
    expected_day = sum(1 for (sid, cid), e in run.reap_expected.items()
                       if (run.cid_last.get((sid, cid)) or {}).get("day", e["day"]) == day.day)
    identity_out = {
        "windows_checked": len(day_ids),
        "feed_start_disagreements": [i["cid"] for i in day_ids if not i["feed_starts_agree"]],
        "feed_start_repeated": [i["cid"] for i in day_ids if i["feed_start_count"] > 1],
        "token_pair_invalid": [i["cid"] for i in day_ids if not i["tokens_up_dn_valid_pair"]],
        "token_pair_rule": "tokens_up_dn is a LIST of exactly two distinct canonical uint256 decimals "
                           "(str(int(x)) == x, 0 <= int(x) < 2**256); cardinality checked on the list",
        "pm_subscribe_mismatch": [i["cid"] for i in day_ids if i["pm_subscribe_tokens_equal_pair"] is False],
        "pm_subscribe_rule": "a list of length 2 equal as a set to the pair",
        "pm_subscribe_absent": [i["cid"] for i in day_ids if i["pm_subscribe_count"] == 0],
        "slug_mismatch": [i["cid"] for i in day_ids if i["slug_matches_window_ts"] is False],
        "end_ts_mismatch": [i["cid"] for i in day_ids if i["end_ts_equals_window_ts_plus_span"] is False],
        "span_mismatch": [i["cid"] for i in day_ids if i["span_matches_config"] is False],
        "windows_with_rows_but_no_feed_start_in_run": no_feed_start,
        "session_header_consistency": [sessions[sid]["header_consistency"] for sid in sorted(day.sessions)
                                       if sid in sessions],
        "session_header_rule": f"schema_version {CONFIG['v3_schema_version']}; args {CONFIG['expected_args']}",
        "book_discovery_mismatch": {"rows": day.book_disc_fail_rows, "by_field": dict(day.book_disc_fail),
                                    "unverifiable_no_feed_start_in_run": day.book_disc_unverifiable,
                                    "rule": "every PM_BOOK row's (slug, wts, span) must equal its cid's discovery"},
        "trade_normalisation": {"rows_checked": trades, "rows_failing": day.trade_norm_fail_rows,
                                "failures_by_field": dict(day.trade_norm_fail), "raw_missing": day.trade_raw_missing,
                                "leg_unverifiable_no_token_pair_in_run": day.leg_unverifiable,
                                "discovery_unverifiable_no_feed_start_in_run": day.discovery_unverifiable,
                                "rules": "recorder_v3 MarketBookFeed._on_trade: px finite in (0,1); sz finite > 0; "
                                         "side in {BUY,SELL}; tok == raw.asset_id in the cid's pair, leg UP/DN by "
                                         "index 0/1; raw.market == cid; wts/slug/span == discovery; fee_bps = "
                                         "float(raw.fee_rate_bps) if finite and >= 0 else None+inv; exch = "
                                         "float(raw.timestamp) if finite and > 0 else None+inv; tx = lowercase "
                                         "raw.transaction_hash iff ^0x[0-9a-f]{64}$ else None; inv exactly "
                                         "[fee_bps?, exch?] in that order and absent when empty"},
        "rejects_by_why": dict(day.reject_by_why), "null_tx": share(day.null_tx, trades),
        "inv_present": share(day.inv_present, trades), "duplicate_tx": day.dup_tx,
        "reaps": {"records": len(reaps_day), "match": status_counts.get("match", 0),
                  "mismatch": status_counts.get("mismatch", 0),
                  "duplicate": status_counts.get("duplicate_reap", 0),
                  "unknown_identity": status_counts.get("unknown_identity", 0),
                  "invalid_counter": status_counts.get("invalid_counter", 0),
                  "not_comparable": sum(nc_counts.values()), "not_comparable_by_reason": dict(nc_counts),
                  "overdue": sum(1 for r in reaps_day if r["overdue"]),
                  "expected_from_discovery": expected_day,
                  "missing": len(missing_day), "missing_by_reason": dict(Counter(m["reason"] for m in missing_day)),
                  "windows_with_duplicate_reaps": sorted({r["cid"] for r in reaps_day if r["status"] == "duplicate_reap"}),
                  "rows_after_reap": sum(v for (s, c), v in run.rows_after_reap.items()
                                         if run.cid_last.get((s, c), {}).get("day") == day.day),
                  "mismatch_records": [r for r in reaps_day if r["status"] == "mismatch"][:cap],
                  "duplicate_records": [r for r in reaps_day if r["status"] == "duplicate_reap"][:cap],
                  "unknown_identity_records": [r for r in reaps_day if r["status"] == "unknown_identity"][:cap],
                  "invalid_counter_records": [r for r in reaps_day if r["status"] == "invalid_counter"][:cap],
                  "not_comparable_records": [r for r in reaps_day if r["status"].startswith("not_comparable")][:cap],
                  "overdue_records": [r for r in reaps_day if r["overdue"]][:cap],
                  "missing_records": missing_day[:cap],
                  "status_vocabulary": ["match", "mismatch", "duplicate_reap", "unknown_identity", "invalid_counter",
                                        "not_comparable_missing_file", "not_comparable_prior_file_unprocessed"],
                  "emission_deadline_rule": REAP_DEADLINE_RULE,
                  "scope_note": "a reap counter covers only rows of the session that wrote it; rows are counted per "
                                "(session, cid) over ALL processed rows, including rows after the reap; duplicate reaps "
                                 "are never matches. A match requires the "
                                "(session, cid) identity established by a feed_start or PM rows of that session and "
                                "five non-negative int counters (bool rejected); every window discovered by a "
                                "feed_start of the session (or carrying PM rows) is expected to have exactly one reap "
                                "once its emission deadline lies inside the session's processed span"},
    }
    # ---- item 3
    ref = day.ref
    timed_trades = trades - day.trade_t_missing
    with_ref = timed_trades - ref["no_reference"]
    timing = {
        "wall_minus_mono_by_file": [{"file": f["name"], **{k: (sig(v) if k in ("range", "max_abs_step") else v)
                                                           for k, v in f["wall_minus_mono"].items()}}
                                    for f in day.files],
        "t_backsteps_by_file": [{"file": f["name"], "count": f["t_backsteps"]["count"], "max_s": sig(f["t_backsteps"]["max_s"])}
                                for f in day.files],
        "recv_minus_venue_ms": day.distributions.get("recv_minus_venue_ms"),
        "trade_exch_missing": day.trade_exch_missing,
        "trade_t_missing": day.trade_t_missing,
        "reference_book": {"definition": "latest tape-preceding GENUINE PM_BOOK row of the same (cid, leg); age = trade t - book t; "
                                         "eligibility = both sides finite prices in [0, 1] and bid < ask",
                           "trades": trades, "trades_with_t": timed_trades, "with_reference": with_ref,
                           "no_reference": ref["no_reference"],
                           "age_ms": day.distributions.get("book_age_ms"), "negative_age": ref["negative_age"],
                           "venue_later_inversion": share(ref["venue_later_inversion"], with_ref),
                           "venue_equal": ref["venue_equal"], "venue_earlier": ref["venue_earlier"],
                           "venue_stamp_missing": ref["venue_stamp_missing"],
                           "ref_missing_side": ref["ref_missing_side"], "ref_invalid_value": ref["ref_invalid_value"],
                           "ref_locked_crossed": ref["ref_locked_crossed"],
                           "ref_eligible": share(ref["ref_eligible"], with_ref),
                           "contract_R_note": "this file-order-preceding reference is NOT the contract's R baseline "
                                              "(section 4.1/4.2: clock-ordered by receipt t, ties by source sequence, "
                                              "then validated); the contract baselines are in "
                                              "7_contract_eligibility_diagnostics.1_reference_ages",
                           "contract_R_selection_differs": day.cd["legacy"].get("different_row", 0)
                           + day.cd["legacy"].get("contract_baseline_defined_no_legacy_reference", 0)},
        "keepalive_share_of_pm_book": share(keep, keep + genuine + day.rows["PM_BOOK_keepalive_anomaly"]),
    }
    # ---- item 4
    recs = recon_by_cid.get(day.day, [])
    total_keys = ("ws_rows", "ws_distinct_tx", "ws_dup_rows", "ws_null_tx", "sc_rows", "sc_distinct_id",
                  "sc_dup_rows", "shared", "shared_1to1", "ambiguous_hash_groups", "ambiguous_ws_multiplicity_gt1",
                  "ambiguous_sc_multiplicity_gt1", "ws_only", "sc_only", "sc_only_rows",
                  "sc_only_before_ws_coverage", "sc_only_before_ws_coverage_context_truncated",
                  "sc_only_within_ws_coverage", "sc_only_within_ws_coverage_during_genuine_book_silence",
                  "sc_only_after_ws_coverage", "sc_only_after_ws_coverage_context_truncated",
                  "sc_only_unknown_timestamp", "sc_only_unknown_ws_coverage",
                  "shared_tok_agree", "shared_side_agree", "shared_size_agree", "shared_price_abs_diff_gt_tol")
    # --days truncation qualification and the two closure flags, per day (CROSS-SOURCE CONTEXT)
    truncation = {
        "note": "windows attributed to this day whose preceding / following context (prefetch rows, linger rows, "
                "reap, sidecar creation-day or next-day file) lies in an archive file outside the --days selection; "
                "their before/after-coverage sidecar-only counts are qualified by the *_context_truncated sub-counts",
        "windows_missing_preceding_context": [{"cid": r["cid"], "window_ts": r["wts"], "window_ts_utc": r["wts_utc"],
                                               "files": r["context_truncated_by_selection"]["preceding"]}
                                              for r in recs if r["context_truncated_by_selection"]["preceding"]],
        "windows_missing_following_context": [{"cid": r["cid"], "window_ts": r["wts"], "window_ts_utc": r["wts_utc"],
                                               "files": r["context_truncated_by_selection"]["following"]}
                                              for r in recs if r["context_truncated_by_selection"]["following"]],
    }
    day_flags = {
        "unscanned_archive_context": any(r["unscanned_archive_context"] for r in recs),
        "unscanned_archive_context_files": sorted({n for r in recs for n in r["unscanned_archive_context_files"]}),
        "possible_records_beyond_snapshot": any(r["possible_records_beyond_snapshot"] for r in recs),
        "may_have_later_records": any(r["may_have_later_records"] for r in recs),
        "closure_note": "neither flag supports closure: unscanned_archive_context names pinned files that were not "
                        "read for these windows; possible_records_beyond_snapshot says the snapshot may predate "
                        "records of these windows; may_have_later_records is their OR",
    }
    if not day.sidecar_files:
        cross = {"status": "no sidecar file for this day", "aggregation_basis": AGGREGATION_BASIS, "windows": len(recs),
                 "totals": {k: sum(r[k] for r in recs) for k in total_keys},
                 "sidecar_file_placement_note": SIDECAR_PLACEMENT_NOTE, "late_records": late_records,
                 "selection_truncation": truncation, **day_flags, "per_window": recs}
    else:
        pooled_pd = array("d")
        pooled_lag = array("d")
        for r in recs:
            pooled_pd.extend(r["_price_diffs"])
            pooled_lag.extend(r["_lags"])
        cross = {
            "status": "sidecar present",
            "aggregation_basis": AGGREGATION_BASIS,
            "sidecar_files": [file_stat_public(f) for f in day.sidecar_files],
            "sidecar_file_placement_note": SIDECAR_PLACEMENT_NOTE,
            "hash_grouping_note": "both sources grouped by hash; a group with multiplicity > 1 on either side is "
                                  "ambiguous and excluded from field comparison; fields compared for 1:1 groups only; "
                                  "no row is selected as the execution match",
            "coverage_categories_note": "sidecar-only rows are categorised by trade_ts against the window's WS "
                                        "coverage span [first_ws_t, last_ws_t] (receipt clock, genuine books and "
                                        "trades only -- keepalives establish no coverage); 'within' is qualified by "
                                        "'..._during_genuine_book_silence' when a receipt-clock gap > "
                                        "silence_threshold_s between consecutive GENUINE PM_BOOK rows of the window "
                                        "(clock-ordered, keepalives excluded) covers trade_ts -- a coverage statement, "
                                        "not a disconnection diagnosis; 'before' / 'after' are qualified by "
                                        "'..._context_truncated' when the window's preceding / following context lies "
                                        "in a file outside --days",
            "late_records": late_records,
            "selection_truncation": truncation,
            **day_flags,
            "windows": len(recs),
            "windows_with_sidecar_rows": sum(1 for r in recs if r["sc_rows"]),
            "startup_partial_windows": [r["cid"] for r in recs if r["startup_partial_all_sidecar_predate_ws"]],
            "windows_spanning_day_boundary": [r["cid"] for r in recs if r["spans_day_boundary"]],
            "windows_with_sidecar_rows_in_two_files": [r["cid"] for r in recs if len(r["sidecar_files_with_rows"]) > 1],
            "windows_sidecar_markers_without_trade_rows": [r["cid"] for r in recs if r["sidecar_markers_without_trade_rows"]],
            "windows_with_ambiguous_hash_groups": [r["cid"] for r in recs if r["ambiguous_hash_groups"]],
            "totals": {k: sum(r[k] for r in recs) for k in total_keys},
            "shared_price_abs_diff_dist": dist(pooled_pd),
            "sidecar_minus_ws_venue_s_dist": dist(pooled_lag),
            "sidecar_markers_total": dict(sum((Counter(r["sc_markers"]) for r in recs), Counter())),
            "sidecar_gap_reasons_total": dict(sum((Counter(r["sc_gap_reasons"]) for r in recs), Counter())),
            "per_window": recs,
            "tolerances": {"price": CONFIG["sidecar_price_tol"], "size": CONFIG["sidecar_size_tol"]},
        }
    # ---- item 5
    avail = {
        "label": "next eligible book within h (diagnostic availability count)",
        "definition": "trades inside their nominal window interval [wts, end_ts) that have a GENUINE eligible "
                      "PM_BOOK of the same (cid, leg) stamped strictly after the notification on the receipt clock "
                      "and before end_ts, within h seconds; a diagnostic availability count only -- it is NOT "
                      "contract eligibility at an as-of horizon (see 7_contract_eligibility_diagnostics)",
        "note": "counts only; next-book counts use complete receipt-ordered input and notification source-file day. "
                "No next book in the supplied input does not establish absence in unread context; "
                "no quote revision or midpoint change is computed here",
        "trades": trades,
        "trades_in_nominal_interval": day.trades_in_nominal,
        "trades_outside_nominal_interval": day.trades_outside_nominal,
        "trades_without_t": day.trade_t_missing,
        "fresh_eligible_reference_within_cap_s": CONFIG["reference_freshness_cap_s"],
        "fresh_eligible_reference": share(day.fresh_eligible_ref, timed_trades),
        "next_eligible_book_within_s": {fmt_cell(h): share(day.next_within[h], day.trades_in_nominal)
                                        for h in CONFIG["next_book_horizons_s"]},
        "no_next_eligible_book_in_run": day.next_none_in_run,
        "no_next_eligible_book_in_run_window_ended_in_run": day.next_none_window_ended,
    }
    # ---- item 6
    sl = day.side_leg
    buy = sum(v for (s, l), v in sl.items() if s == "BUY")
    up = sum(v for (s, l), v in sl.items() if l == "UP")
    per_window = []
    for cid in sorted(cids_with_rows, key=lambda c: (run.window_wts[c], str(c))):
        wr = run.window_rows[cid]
        per_window.append({"cid": cid, "window_ts": run.window_wts[cid],
                           **{f"{s}_{l}": wr.get(f"PM_TRADE_{s}_{l}", 0) for s in ("BUY", "SELL") for l in LEGS}})
    sc_sides = sum((Counter(f["trade_sides"]) for f in day.sidecar_files), Counter())
    comp = {
        "side_leg": {f"{s}_{l}": v for (s, l), v in sorted(sl.items())},
        "buy_share": share(buy, trades), "up_share": share(up, trades),
        "price_bands_on_px": {price_band_label(lo, hi, i == len(CONFIG["price_bands"]) - 1): day.band.get(
            price_band_label(lo, hi, i == len(CONFIG["price_bands"]) - 1), 0)
            for i, (lo, hi) in enumerate(CONFIG["price_bands"])},
        "price_outside_or_missing": {"outside": day.band.get("outside", 0), "missing": day.band.get("missing", 0)},
        "size_quartiles": day.distributions.get("trade_size"),
        "per_window_side_leg": per_window,
        "sidecar_sides_whole_file": dict(sc_sides),
        "sidecar_buy_share_whole_file": share(sc_sides.get("BUY", 0), sum(sc_sides.values())),
    }
    # ---- consolidated window table (windows attributed to the day first seen)
    recon_lookup = {r["cid"]: r for r in recs}
    windows = []
    for cid in sorted(cids_with_rows, key=lambda c: (run.window_wts[c], str(c))):
        ident = identity.get(cid, {})
        rr = recon_lookup.get(cid)
        windows.append({
            "cid": cid, "window_ts": run.window_wts[cid], "window_ts_utc": utc(run.window_wts[cid]),
            "days": sorted(run.window_days[cid]), "rows": dict(run.window_rows[cid]),
            "feed_start_count": ident.get("feed_start_count"), "feed_starts_agree": ident.get("feed_starts_agree"),
            "silence_breach_legs": [r["leg"] for r in day_sil if r["cid"] == cid and r["breaches_threshold"]],
            "reaps": [{"session_id": r["session_id"], "status": r["status"]} for r in run.reap_records if r["cid"] == cid],
            "reaps_missing": [{"session_id": m["session_id"], "reason": m["reason"]} for m in reap_missing if m["cid"] == cid],
            "recon": ({k: rr[k] for k in ("shared", "shared_1to1", "ambiguous_hash_groups", "ws_only", "sc_only",
                                            "sc_only_before_ws_coverage", "sc_only_before_ws_coverage_context_truncated",
                                            "sc_only_within_ws_coverage",
                                            "sc_only_within_ws_coverage_during_genuine_book_silence",
                                            "sc_only_after_ws_coverage", "sc_only_after_ws_coverage_context_truncated",
                                            "startup_partial_all_sidecar_predate_ws", "context_truncated_by_selection",
                                            "unscanned_archive_context", "possible_records_beyond_snapshot",
                                            "may_have_later_records")}
                      if rr else None),
        })
    return clean({
        "day": day.day, "generated_by": "task7_quality_report.py", "report_section": "3.7",
        "config": CONFIG,
        "observation_identity": "(file sha256, 1-based line number); notification totals are never deduplicated by "
                                "hash; the cross-source comparison groups both sources by hash (item 4)",
        "file_classification": "schema-based file classification",
        "files": [file_stat_public(f) for f in day.files],
        "1_integrity_coverage": integrity,
        "2_identity_accounting": identity_out,
        "3_timing_eligibility": dict(timing, timestamp_diagnostics=dict(day.timestamp_diagnostics)),
        "4_cross_source": cross,
        "5_research_availability": avail,
        "6_composition": comp,
        "7_contract_eligibility_diagnostics": build_contract_section(run, day, cross, selector),
        "windows": windows,
        "evaluated": EVALUATED,
        "not_evaluated": NOT_EVALUATED,
    })


SUMMARY_COLUMNS = [
    "day", "files", "bytes", "lines", "malformed_lines", "first_t_utc", "last_t_utc", "min_t_utc", "max_t_utc",
    "sessions", "missing_day_files", "session_header_inconsistent",
    "expected_windows", "observed_windows", "missing_windows", "missing_windows_coverage",
    "missing_windows_unselected", "missing_windows_rotation", "snapshot_partial_windows", "partial_windows",
    "ws_reconnects", "force_reconnects",
    "pm_book_genuine", "pm_book_keepalive", "pm_book_keepalive_anomaly", "keepalive_share", "pm_trade", "pm_trade_reject", "bin_rows", "cb_rows",
    "rows_without_t", "pm_trade_without_t",
    "silence_window_legs", "silence_breach_window_legs",
    "feed_start_disagreements", "token_pair_invalid", "subscribe_mismatch", "slug_or_end_ts_mismatch",
    "book_discovery_mismatch_rows",
    "trade_norm_fail_rows", "null_tx", "inv_present", "dup_tx_hashes",
    "reap_match", "reap_mismatch", "reap_duplicate", "reap_unknown_identity", "reap_invalid_counter",
    "reap_not_comparable", "reap_overdue", "reap_missing",
    "wall_mono_max_abs_step_s", "recv_minus_venue_p50_ms", "recv_minus_venue_p99_ms",
    "book_age_p50_ms", "book_age_p99_ms", "book_no_reference", "book_inversions", "book_inversion_share",
    "book_venue_equal", "book_venue_stamp_missing", "ref_missing_side", "ref_invalid_value", "ref_locked_crossed",
    "recon_windows", "recon_shared", "recon_shared_1to1", "recon_ambiguous_hash_groups", "recon_ws_only",
    "recon_sidecar_only", "recon_sidecar_only_before_coverage", "recon_sidecar_only_within_coverage",
    "recon_sidecar_only_after_coverage", "recon_price_diff_gt_tol",
    "avail_trades_in_nominal", "avail_fresh_ref", "avail_next_1s", "avail_next_10s", "avail_next_60s",
    "avail_next_300s", "avail_no_next_in_run",
    "buy_share", "up_share", "size_p50",
    # section 7 (contract eligibility diagnostics, E1 selectors; counts only)
    "c7_measured", "c7_not_measured",
    *[f"c7_{r}_{k}" for r in CONTRACT_RULES
      for k in ("ts_missing", "base_defined", "base_no_row", "base_ineligible_book", "base_freshness", "baseline_tie_notifications",
                "age_p50_ms", "age_p99_ms", "pre_window")],
    "c7_V_retrospective", "c7_R_legacy_selection_differs",
    *[f"c7_{r}_population" for r in CONTRACT_RULES],
    *[f"c7_{r}_def_{k}" for r in CONTRACT_RULES for k in HORIZON_KEYS],
    *[f"c7_rule_common_{k}" for k in HORIZON_KEYS],
    *[f"c7_{r}_horizon_common" for r in CONTRACT_RULES],
    *[f"c7_n_{st}" for st in HASH_STATUSES],
    "c7_sidecar_lag_n", "c7_sidecar_lag_missing", "c7_sidecar_lag_p50_s", "c7_sidecar_lag_p99_s",
]


def contract_summary_cells(c7):
    """Flatten section 7 of one day into its summary columns."""
    out = {"c7_measured": c7["population"]["measured"],
           "c7_not_measured": sum(c7["population"]["not_measured"].values())}
    for r in CONTRACT_RULES:
        b = c7["1_reference_ages"][r]
        out[f"c7_{r}_ts_missing"] = b["ts_missing"]
        out[f"c7_{r}_baseline_tie_notifications"] = b["ts_tie_notifications"]
        out[f"c7_{r}_base_defined"] = b["baseline_defined"]
        for k in BASELINE_REJECTIONS:
            out[f"c7_{r}_base_{k}"] = b["baseline_undefined_by_reason"][k]
        out[f"c7_{r}_age_p50_ms"], out[f"c7_{r}_age_p99_ms"] = b["age_ms"]["p50"], b["age_ms"]["p99"]
        out[f"c7_{r}_pre_window"] = b["pre_window_reference"]["num"]
        e = c7["2_horizon_eligibility"][r]
        out[f"c7_{r}_population"] = e["population"]["population"]
        for k in HORIZON_KEYS:
            out[f"c7_{r}_def_{k}"] = e["horizons"][k]["defined"]
        out[f"c7_{r}_horizon_common"] = c7["3_common_populations"]["horizon_common"][r]
    out["c7_V_retrospective"] = c7["1_reference_ages"]["V"]["retrospective_true"]
    out["c7_R_legacy_selection_differs"] = c7["1_reference_ages"]["legacy_receipt_reference_vs_contract_R"]["selections_differ"]
    for k in HORIZON_KEYS:
        out[f"c7_rule_common_{k}"] = c7["3_common_populations"]["rule_common"][k]["both"]
    comp = c7["4_matched_unmatched_composition"]
    for st in HASH_STATUSES:
        out[f"c7_n_{st}"] = comp["by_hash_status"][st]["notifications"]
    lag = comp["sidecar_recording_lag_s"]
    out["c7_sidecar_lag_n"], out["c7_sidecar_lag_missing"] = lag["with_both_stamps"], lag["missing_or_invalid_stamp"]
    out["c7_sidecar_lag_p50_s"], out["c7_sidecar_lag_p99_s"] = lag["dist"]["p50"], lag["dist"]["p99"]
    return out


def summary_row(rep):
    """Flatten one day report into the fixed summary columns."""
    i1, i2, i3, i4, i5, i6 = (rep["1_integrity_coverage"], rep["2_identity_accounting"], rep["3_timing_eligibility"],
                              rep["4_cross_source"], rep["5_research_availability"], rep["6_composition"])
    rows = i1["rows_by_stream"]
    rb = i3["reference_book"]
    tot = i4.get("totals", {})
    nxt = i5["next_eligible_book_within_s"]
    h = [fmt_cell(x) for x in CONFIG["next_book_horizons_s"]]
    return {
        "day": rep["day"], "files": len(rep["files"]), "bytes": sum(f["bytes"] for f in rep["files"]),
        "lines": i1["lines"], "malformed_lines": i1["malformed_lines"],
        "first_t_utc": i1["first_t_utc"], "last_t_utc": i1["last_t_utc"],
        "min_t_utc": i1["min_t_utc"], "max_t_utc": i1["max_t_utc"],
        "sessions": "|".join(i1["sessions"]), "missing_day_files": "|".join(i1["missing_day_files"]),
        "session_header_inconsistent": sum(1 for s in i2["session_header_consistency"] if not s["consistent"]),
        "expected_windows": i1["windows"]["expected"], "observed_windows": i1["windows"]["observed"],
        "missing_windows": i1["windows"]["missing"],
        "missing_windows_coverage": i1["windows"]["missing_by_reason"].get("missing_coverage", 0),
        "missing_windows_unselected": i1["windows"]["missing_by_reason"].get("unselected_context", 0),
        "missing_windows_rotation": i1["windows"]["missing_by_reason"].get("session_rotation_partial", 0),
        "snapshot_partial_windows": len(i1["windows"]["snapshot_partial_window_ts"]),
        "partial_windows": len(i1["partial_windows"]),
        "ws_reconnects": sum(i1["ws_reconnect_by_feed"].values()),
        "force_reconnects": sum(i1["force_reconnect_by_reason"].values()),
        "pm_book_keepalive_anomaly": rows.get("PM_BOOK_keepalive_anomaly", 0),
        "pm_book_genuine": rows.get("PM_BOOK_genuine", 0), "pm_book_keepalive": rows.get("PM_BOOK_keepalive", 0),
        "keepalive_share": i1["keepalive_share_of_pm_book"]["share"],
        "pm_trade": rows.get("PM_TRADE", 0), "pm_trade_reject": rows.get("PM_TRADE_REJECT", 0),
        "bin_rows": rows.get("BIN", 0), "cb_rows": rows.get("CB", 0), "rows_without_t": rows.get("rows_without_t", 0),
        "pm_trade_without_t": i3["trade_t_missing"],
        "silence_window_legs": i1["silence"]["window_legs"], "silence_breach_window_legs": i1["silence"]["breaching_window_legs"],
        "feed_start_disagreements": len(i2["feed_start_disagreements"]), "token_pair_invalid": len(i2["token_pair_invalid"]),
        "subscribe_mismatch": len(i2["pm_subscribe_mismatch"]),
        "slug_or_end_ts_mismatch": len(set(i2["slug_mismatch"]) | set(i2["end_ts_mismatch"])),
        "book_discovery_mismatch_rows": i2["book_discovery_mismatch"]["rows"],
        "trade_norm_fail_rows": i2["trade_normalisation"]["rows_failing"], "null_tx": i2["null_tx"]["num"],
        "inv_present": i2["inv_present"]["num"], "dup_tx_hashes": i2["duplicate_tx"]["hashes_seen_more_than_once"],
        "reap_match": i2["reaps"]["match"], "reap_mismatch": i2["reaps"]["mismatch"],
        "reap_duplicate": i2["reaps"]["duplicate"], "reap_unknown_identity": i2["reaps"]["unknown_identity"],
        "reap_invalid_counter": i2["reaps"]["invalid_counter"],
        "reap_not_comparable": i2["reaps"]["not_comparable"], "reap_overdue": i2["reaps"]["overdue"],
        "reap_missing": i2["reaps"]["missing"],
        "wall_mono_max_abs_step_s": max([f["max_abs_step"] for f in i3["wall_minus_mono_by_file"]] or [None]),
        "recv_minus_venue_p50_ms": i3["recv_minus_venue_ms"]["p50"], "recv_minus_venue_p99_ms": i3["recv_minus_venue_ms"]["p99"],
        "book_age_p50_ms": rb["age_ms"]["p50"], "book_age_p99_ms": rb["age_ms"]["p99"],
        "book_no_reference": rb["no_reference"], "book_inversions": rb["venue_later_inversion"]["num"],
        "book_inversion_share": rb["venue_later_inversion"]["share"], "book_venue_equal": rb["venue_equal"],
        "book_venue_stamp_missing": rb["venue_stamp_missing"], "ref_missing_side": rb["ref_missing_side"],
        "ref_invalid_value": rb["ref_invalid_value"], "ref_locked_crossed": rb["ref_locked_crossed"],
        "recon_windows": i4.get("windows"), "recon_shared": tot.get("shared"), "recon_shared_1to1": tot.get("shared_1to1"),
        "recon_ambiguous_hash_groups": tot.get("ambiguous_hash_groups"), "recon_ws_only": tot.get("ws_only"),
        "recon_sidecar_only": tot.get("sc_only"), "recon_sidecar_only_before_coverage": tot.get("sc_only_before_ws_coverage"),
        "recon_sidecar_only_within_coverage": tot.get("sc_only_within_ws_coverage"),
        "recon_sidecar_only_after_coverage": tot.get("sc_only_after_ws_coverage"),
        "recon_price_diff_gt_tol": tot.get("shared_price_abs_diff_gt_tol"),
        "avail_trades_in_nominal": i5["trades_in_nominal_interval"],
        "avail_fresh_ref": i5["fresh_eligible_reference"]["num"],
        "avail_next_1s": nxt[h[0]]["num"], "avail_next_10s": nxt[h[1]]["num"], "avail_next_60s": nxt[h[2]]["num"],
        "avail_next_300s": nxt[h[3]]["num"], "avail_no_next_in_run": i5["no_next_eligible_book_in_run"],
        "buy_share": i6["buy_share"]["share"], "up_share": i6["up_share"]["share"],
        "size_p50": (i6["size_quartiles"] or {}).get("p50"),
        **contract_summary_cells(rep["7_contract_eligibility_diagnostics"]),
    }


def summary_all_row(day_rows, run):
    """ALL row: counts summed over days, shares recomputed, pooled quantiles."""
    def s(col):
        vals = [r[col] for r in day_rows if is_num(r[col])]   # string columns are set below
        return sum(vals) if vals else None
    out = {c: s(c) for c in SUMMARY_COLUMNS}
    out["day"] = "ALL"
    out["first_t_utc"] = min((r["first_t_utc"] for r in day_rows if r["first_t_utc"]), default=None)
    out["last_t_utc"] = max((r["last_t_utc"] for r in day_rows if r["last_t_utc"]), default=None)
    out["min_t_utc"] = min((r["min_t_utc"] for r in day_rows if r["min_t_utc"]), default=None)
    out["max_t_utc"] = max((r["max_t_utc"] for r in day_rows if r["max_t_utc"]), default=None)
    out["sessions"] = "|".join(sorted({sid for r in day_rows for sid in r["sessions"].split("|") if sid}))
    out["missing_day_files"] = "|".join(sorted({d for r in day_rows for d in r["missing_day_files"].split("|") if d}))
    pb = (out["pm_book_genuine"] or 0) + (out["pm_book_keepalive"] or 0) + (out["pm_book_keepalive_anomaly"] or 0)
    out["keepalive_share"] = share(out["pm_book_keepalive"] or 0, pb)["share"]
    with_ref = (out["pm_trade"] or 0) - (out["pm_trade_without_t"] or 0) - (out["book_no_reference"] or 0)
    out["book_inversion_share"] = share(out["book_inversions"] or 0, with_ref)["share"]
    buys = sum(round((r["buy_share"] or 0) * r["pm_trade"]) for r in day_rows)
    ups = sum(round((r["up_share"] or 0) * r["pm_trade"]) for r in day_rows)
    out["buy_share"] = share(buys, out["pm_trade"] or 0)["share"]
    out["up_share"] = share(ups, out["pm_trade"] or 0)["share"]
    rv = dist(run.pooled_recv_venue_ms)
    ba = dist(run.pooled_book_age_ms)
    out["recv_minus_venue_p50_ms"], out["recv_minus_venue_p99_ms"] = rv["p50"], rv["p99"]
    out["book_age_p50_ms"], out["book_age_p99_ms"] = ba["p50"], ba["p99"]
    out["wall_mono_max_abs_step_s"] = max([r["wall_mono_max_abs_step_s"] for r in day_rows
                                           if r["wall_mono_max_abs_step_s"] is not None] or [None])
    out["size_p50"] = dist(run.pooled_sizes, CONFIG["size_quartile_points"])["p50"]
    for r in CONTRACT_RULES:                  # section 7 quantiles from pooled samples, never summed
        pa = dist(run.pooled_age_ms[r])
        out[f"c7_{r}_age_p50_ms"], out[f"c7_{r}_age_p99_ms"] = pa["p50"], pa["p99"]
    pl = dist(run.pooled_sidecar_lag)
    out["c7_sidecar_lag_p50_s"], out["c7_sidecar_lag_p99_s"] = pl["p50"], pl["p99"]
    return out


# --------------------------------------------------------------------------
# writers (deterministic: sorted keys, indent 1, LF, fixed column order; every
# file created exclusively -- see open_new_output)
# --------------------------------------------------------------------------
def write_json(path: Path, obj):
    text = json.dumps(clean(obj), sort_keys=True, indent=1, ensure_ascii=True, allow_nan=False)
    with open_new_output(path, "\n") as fh:
        fh.write(text + "\n")


def write_csv(path: Path, columns, rows):
    with open_new_output(path, "") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow([fmt_cell(r.get(c)) for c in columns])


def build_input_manifest(archive_arg, archive_resolved, pin, entries, files, sessions, unlisted, run_days, args,
                         late_records, run, selector):
    """Section 7 input manifest: archive pin, every file's identity and class,
    sessions with schema, args and file chain, observation identity."""
    out_files = []
    for name in sorted(files):
        f = files[name]
        scan = f.get("scan") or f.get("context_scan")
        status = "scanned" if f.get("scan") else ("context_only" if f.get("context_scan") else "hash_verified_not_scanned")
        rec = {"name": name, "sha256": f["sha256"], "bytes": f["bytes"], "class": f["class"],
               "session_id": f.get("session_id"), "date": f.get("date"), "exclusion_reason": f.get("exclusion_reason"),
               "scanned_in_this_run": scan is not None,
               "scan_status": status,
               "scan_scope": scan.get("scan_scope", "selected: whole file") if scan else None,
               "rows_outside_population": scan.get("rows_outside_population") if scan else None,
               "not_scanned_reason": None if scan else f.get("not_scanned_reason"),
               "lines": scan["lines"] if scan else None, "malformed_lines": scan["malformed_lines"] if scan else None,
               "first_t": None, "last_t": None, "first_t_utc": None, "last_t_utc": None,
               "min_t": None, "max_t": None, "min_t_utc": None, "max_t_utc": None,
               "first_exch_ms": None, "last_exch_ms": None,
               "first_row_t": f.get("first_row_t"), "first_row_t_utc": utc(f.get("first_row_t"))}
        if scan:
            rec["timestamp_diagnostics"] = dict(scan.get("timestamp_diagnostics", {}))
            rec["malformed_examples"] = scan.get("malformed_examples", [])
            if f["class"] == "sidecar":
                rec["first_t"], rec["last_t"] = scan["first_ts_recorded"], scan["last_ts_recorded"]
                rec["min_t"], rec["max_t"] = scan["min_ts_recorded"], scan["max_ts_recorded"]
                rec["first_exch_ms"] = scan["first_trade_ts"] * 1000.0 if is_num(scan["first_trade_ts"]) else None
                rec["last_exch_ms"] = scan["last_trade_ts"] * 1000.0 if is_num(scan["last_trade_ts"]) else None
                rec["t_field"] = "ts_recorded"
                rec["exch_field"] = "trade_ts (seconds, converted to ms)"
            else:
                rec["first_t"], rec["last_t"] = scan["first_t"], scan["last_t"]
                rec["min_t"], rec["max_t"] = scan["min_t"], scan["max_t"]
                rec["first_exch_ms"], rec["last_exch_ms"] = scan["first_exch_ms"], scan["last_exch_ms"]
                rec["t_field"] = "t"
                rec["exch_field"] = "exch (ms) of PM_BOOK genuine rows and PM_TRADE rows"
            for k in ("first_t", "last_t", "min_t", "max_t"):
                rec[f"{k}_utc"] = utc(rec[k])
        elif f.get("header") is not None:
            rec["first_t"] = f["header"].get("t")
            rec["first_t_utc"] = utc(rec["first_t"])
        out_files.append(rec)
    return {
        "generator": "task7_quality_report.py", "report_sections": ["3.7", "7"],
        "archive_path_as_given": str(archive_arg), "archive_path_resolved": str(archive_resolved),
        "sha256sums": {"entries": len(entries), "canonical_lf_sha256": pin, "expected_pin_supplied": args.expected_sha256sums.strip().lower(),
                       "all_entries_verified_against_bytes": True, "duplicate_entries": 0},
        "files_not_in_sha256sums": unlisted,
        "file_classification": "schema-based file classification",
        "file_classification_note": "every listed file is hash-verified; recorder files are classified by their "
                                    "session header's schema_version, sidecar files by name; a verified file that is "
                                    "not scanned is marked hash_verified_not_scanned with its reason; an unselected "
                                    "sidecar file read for the selected windows' markets only is marked context_only",
        "v3_population": v3_population(files),
        "files": out_files,
        "sessions": {sid: {"session_id": sid, "schema_version": s["schema_version"], "class": s["class"],
                           "args": s["args"], "header_file": s["header_file"], "header_t": s["header_t"],
                           "header_t_utc": utc(s["header_t"]), "files": s["files"],
                           "dates_in_archive": s["dates_in_archive"], "missing_day_files": s["missing_day_files"],
                           "dates_processed": sorted({files[n]["date"] for n in run.session_ledger.get(sid, {}).get("files", [])}),
                           "prefetch_lead_s": s["prefetch_lead_s"], "linger_s": s["linger_s"],
                           "discovery_poll_s": s["discovery_poll_s"],
                           "header_consistency": s["header_consistency"]}
                     for sid, s in sorted(sessions.items())},
        "run_restriction": {"days": sorted(args.days) if args.days else None, "max_files": args.max_files,
                            "days_processed": run_days,
                            "days_without_recorder_file": [d for d in run_days if not run.days[d].files]},
        "sidecar_file_placement_note": SIDECAR_PLACEMENT_NOTE,
        "aggregation_basis": AGGREGATION_BASIS,
        "late_records": late_records,
        "admission": ADMISSION_NOT_GRANTED,   # section 3.8 block: always not_granted from this script
        "reap_emission_deadline_rule": REAP_DEADLINE_RULE,
        "observation_identity": "an observation is identified by (file sha256, 1-based line number); notification "
                                "totals are never deduplicated by hash; the cross-source comparison groups both "
                                "sources by hash and compares fields only for 1:1 groups",
        "selector_module": selector,          # section 7: the section-4 implementation that produced it
        "evaluated": EVALUATED,
        "not_evaluated": NOT_EVALUATED,
        "config": CONFIG,
    }


def print_human_summary(day_reports, all_row, elapsed, population, selector):
    """One-screen summary for the operator."""
    print("=" * 78)
    print("task7_quality_report -- section 3.7 daily quality report")
    print(f"v3 population: {population['statement']}")
    print(f"cross-source aggregation basis: {AGGREGATION_BASIS}")
    print(f"section 7 selectors: {selector['file']} canonical-LF sha256 {selector['canonical_lf_sha256']} "
          "(counts only; no revision computed; not source admission, section 3.8)")
    for rep in day_reports:
        r = summary_row(rep)
        i1, i2, i3, i4, i5 = (rep["1_integrity_coverage"], rep["2_identity_accounting"], rep["3_timing_eligibility"],
                              rep["4_cross_source"], rep["5_research_availability"])
        print(f"--- day {r['day']}  files={r['files']}  lines={r['lines']}  malformed={r['malformed_lines']}  "
              f"sessions={r['sessions']}  missing_day_files={r['missing_day_files'] or '-'}  "
              f"header_inconsistent={r['session_header_inconsistent']}")
        print(f"    rows  first {r['first_t_utc']} .. last {r['last_t_utc']}   extrema min {r['min_t_utc']} .. max {r['max_t_utc']}")
        print(f"    windows (calendar slots in coverage) expected={r['expected_windows']} observed={r['observed_windows']} "
              f"missing={r['missing_windows']} {i1['windows']['missing_by_reason']} "
              f"snapshot_partial={r['snapshot_partial_windows']} partial_windows={r['partial_windows']}  "
              f"ws_reconnects={r['ws_reconnects']} force_reconnects={r['force_reconnects']}")
        print(f"    rows PM_BOOK genuine={r['pm_book_genuine']} keepalive={r['pm_book_keepalive']} "
              f"(share {fmt_cell(r['keepalive_share'])})  PM_TRADE={r['pm_trade']} REJECT={r['pm_trade_reject']} "
              f"BIN={r['bin_rows']} CB={r['cb_rows']}  rows_without_t={r['rows_without_t']}")
        print(f"    silence (window,leg) pairs={r['silence_window_legs']} breaching>{CONFIG['silence_threshold_s']:g}s="
              f"{r['silence_breach_window_legs']} (interval inside run span: "
              f"{i1['silence']['breaching_window_legs_interval_in_run_span']}, outside: "
              f"{i1['silence']['breaching_window_legs_interval_outside_run_span']})")
        print(f"    identity: feed_start disagreements={r['feed_start_disagreements']} token_pair_invalid="
              f"{r['token_pair_invalid']} subscribe_mismatch={r['subscribe_mismatch']} slug/end_ts mismatch="
              f"{r['slug_or_end_ts_mismatch']} book_discovery_mismatch_rows={r['book_discovery_mismatch_rows']} "
              f"norm_fail_rows={r['trade_norm_fail_rows']} {i2['trade_normalisation']['failures_by_field']} "
              f"null_tx={r['null_tx']} inv={r['inv_present']} dup_tx_hashes={r['dup_tx_hashes']} rejects={dict(i2['rejects_by_why'])}")
        print(f"    reaps: expected={i2['reaps']['expected_from_discovery']} match={r['reap_match']} mismatch={r['reap_mismatch']} "
              f"duplicate={r['reap_duplicate']} unknown_identity={r['reap_unknown_identity']} "
              f"invalid_counter={r['reap_invalid_counter']} not_comparable={r['reap_not_comparable']} "
              f"{i2['reaps']['not_comparable_by_reason']} overdue={r['reap_overdue']} "
              f"missing={r['reap_missing']} {i2['reaps']['missing_by_reason']}")
        print(f"    timing: recv-venue p50={fmt_cell(r['recv_minus_venue_p50_ms'])}ms p99="
              f"{fmt_cell(r['recv_minus_venue_p99_ms'])}ms  book age p50={fmt_cell(r['book_age_p50_ms'])}ms "
              f"p99={fmt_cell(r['book_age_p99_ms'])}ms  wall-mono max step={fmt_cell(r['wall_mono_max_abs_step_s'])}s  "
              f"t backsteps={sum(f['count'] for f in i3['t_backsteps_by_file'])} "
              f"(max {fmt_cell(max([f['max_s'] for f in i3['t_backsteps_by_file']] or [0]))}s)")
        print(f"    reference: no_ref={r['book_no_reference']} inversions={r['book_inversions']} "
              f"(share {fmt_cell(r['book_inversion_share'])}) equal={r['book_venue_equal']} "
              f"stamp_missing={r['book_venue_stamp_missing']} missing_side={r['ref_missing_side']} "
              f"invalid_value={r['ref_invalid_value']} locked/crossed={r['ref_locked_crossed']}")
        trunc = i4["selection_truncation"]
        if i4.get("status") == "sidecar present":
            tot = i4["totals"]
            print(f"    cross-source (window-attributed population; ws_rows={tot['ws_rows']} vs file-day PM_TRADE={r['pm_trade']}): "
                  f"windows={r['recon_windows']} shared={r['recon_shared']} (1:1 {r['recon_shared_1to1']}, "
                  f"ambiguous {r['recon_ambiguous_hash_groups']}) ws_only={r['recon_ws_only']} "
                  f"sidecar_only={r['recon_sidecar_only']} (before/within/after/unknown "
                  f"{tot['sc_only_before_ws_coverage']}[context truncated {tot['sc_only_before_ws_coverage_context_truncated']}]/"
                  f"{tot['sc_only_within_ws_coverage']}"
                  f"[during genuine-book silence {tot['sc_only_within_ws_coverage_during_genuine_book_silence']}]/"
                  f"{tot['sc_only_after_ws_coverage']}[context truncated {tot['sc_only_after_ws_coverage_context_truncated']}]/"
                  f"{tot['sc_only_unknown_timestamp']}) |dprice|>tol={r['recon_price_diff_gt_tol']} "
                  f"startup_partial={len(i4['startup_partial_windows'])} two_files={len(i4['windows_with_sidecar_rows_in_two_files'])}")
        else:
            print(f"    cross-source: {i4.get('status')} (window-attributed population; ws_rows={i4['totals']['ws_rows']})")
        print(f"    --days truncation: windows missing preceding context={len(trunc['windows_missing_preceding_context'])} "
              f"following context={len(trunc['windows_missing_following_context'])}")
        lr = i4["late_records"]
        print(f"    closure flags (day): unscanned_archive_context={i4['unscanned_archive_context']} "
              f"{i4['unscanned_archive_context_files']} possible_records_beyond_snapshot={i4['possible_records_beyond_snapshot']} "
              f"may_have_later_records={i4['may_have_later_records']}  (run: unscanned={lr['unscanned_archive_context']} "
              f"beyond_snapshot={lr['possible_records_beyond_snapshot']} may_have_later={lr['may_have_later_records']} "
              f"context_sidecar_files_read={lr['context_sidecar_files_read']} "
              f"later_sidecar_files_not_selected={lr['later_sidecar_files_not_selected']})")
        print(f"    availability (diagnostic count): in_nominal={r['avail_trades_in_nominal']}/{r['pm_trade']} fresh eligible ref="
              f"{r['avail_fresh_ref']}  next eligible book within 1s={r['avail_next_1s']} 10s={r['avail_next_10s']} "
              f"60s={r['avail_next_60s']} 300s={r['avail_next_300s']} none_in_run={r['avail_no_next_in_run']} "
              f"(window ended in run {i5['no_next_eligible_book_in_run_window_ended_in_run']})")
        print(f"    composition: buy_share={fmt_cell(r['buy_share'])} up_share={fmt_cell(r['up_share'])} "
              f"size p50={fmt_cell(r['size_p50'])}  bands={rep['6_composition']['price_bands_on_px']}")
        c7 = rep["7_contract_eligibility_diagnostics"]
        print(f"    contract diagnostics: measured={r['c7_measured']}/{r['pm_trade']} "
              f"not_measured={c7['population']['not_measured']}")
        for rule in CONTRACT_RULES:
            b = c7["1_reference_ages"][rule]
            retro = (f" retrospective={b['retrospective_true']}/{b['retrospective_false']}/"
                     f"{b['retrospective_undetermined']} (T/F/undetermined)") if rule == "V" else ""
            print(f"      {rule} baseline: ts_missing={b['ts_missing']} defined={b['baseline_defined']} "
                  f"undefined={b['baseline_undefined_by_reason']} age p50={fmt_cell(b['age_ms']['p50'])}ms "
                  f"p99={fmt_cell(b['age_ms']['p99'])}ms pre_window={b['pre_window_reference']['num']}{retro}")
            e = c7["2_horizon_eligibility"][rule]
            print(f"      {rule} horizons defined (population {e['population']['population']}): "
                  + " ".join(f"{k}={e['horizons'][k]['defined']}" for k in HORIZON_KEYS)
                  + f"  horizon_common={c7['3_common_populations']['horizon_common'][rule]}")
        print(f"      item-3 file-order reference vs contract R baseline: selections_differ="
              f"{r['c7_R_legacy_selection_differs']}  rule_common both: "
              + " ".join(f"{k}={r['c7_rule_common_' + k]}" for k in HORIZON_KEYS))
        comp7 = c7["4_matched_unmatched_composition"]
        print("      composition by hash status: "
              + " ".join(f"{st}={r['c7_n_' + st]}" for st in HASH_STATUSES)
              + f" (reconciles with item 6: {comp7['reconciles_with_item6']})  sidecar recording lag "
              f"n={r['c7_sidecar_lag_n']} p50={fmt_cell(r['c7_sidecar_lag_p50_s'])}s "
              f"p99={fmt_cell(r['c7_sidecar_lag_p99_s'])}s missing={r['c7_sidecar_lag_missing']}")
    if all_row is not None and len(day_reports) > 1:
        print(f"--- ALL  days={len(day_reports)} lines={all_row['lines']} PM_TRADE={all_row['pm_trade']} "
              f"reaps match/mismatch/duplicate/missing={all_row['reap_match']}/{all_row['reap_mismatch']}/"
              f"{all_row['reap_duplicate']}/{all_row['reap_missing']} inversion share={fmt_cell(all_row['book_inversion_share'])}")
    print(f"    evaluated: {len(EVALUATED)} former omissions now in section 7; not_evaluated: {len(NOT_EVALUATED)} "
          "explicit entries (see qa_<day>.json / input_manifest.json)")
    print(f"elapsed {elapsed:.1f} s")
    print("=" * 78)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def positive_finite_float(text):
    try:
        v = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}")
    if not math.isfinite(v) or v <= 0.0:
        raise argparse.ArgumentTypeError(f"must be a finite positive number of seconds, got {text!r}")
    return v


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--archive", required=True, help="frozen archive directory (section 3.6a)")
    p.add_argument("--expected-sha256sums", required=True, help="sha256 of SHA256SUMS (CRLF->LF canonical)")
    p.add_argument("--days", nargs="*", default=None, help="restrict to these YYYYMMDD file dates")
    p.add_argument("--max-files", type=int, default=None, help="process at most N v3 recorder files (quick runs)")
    p.add_argument("--silence-threshold-s", type=positive_finite_float, default=CONFIG["silence_threshold_s"],
                   help="genuine-book silence threshold in seconds (finite, > 0)")
    p.add_argument("--out-dir", required=True,
                   help="output root; must NOT exist yet (created exclusively after the archive gates pass)")
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args(argv)
    if a.days is not None:
        for d in a.days:
            if not re.fullmatch(r"\d{8}", d):
                p.error(f"--days expects YYYYMMDD values, got {d!r}")
    return a


def run_report(argv):
    args = parse_args(argv)
    CONFIG["silence_threshold_s"] = float(args.silence_threshold_s)   # effective constant, echoed in outputs
    started = time.time()
    started_utc = utc(started)
    archive = Path(args.archive)
    if not archive.is_dir():
        raise ArchiveRefused(f"archive directory not found: {archive}")
    archive_resolved = archive.resolve(strict=True)
    out_root = Path(args.out_dir)
    qa_dir = out_root / "qa"
    fixed_outputs = [out_root, qa_dir, qa_dir / "qa_summary.csv", qa_dir / "silence_windows.csv",
                     qa_dir / "session_ledger.csv", out_root / "input_manifest.json", out_root / "run_log.json"]
    # ---- archive write protection (resolved paths), before anything else is opened;
    #      the output root must not exist (hard-link aliases, stale outputs)
    guard_output_location(archive_resolved, out_root, fixed_outputs)
    refuse_existing_output_root(out_root)
    # ---- gates (section 7): self-pin, then every listed file's bytes
    entries, raw_sums = read_sha256sums(archive_resolved)
    pin = gate_self_pin(raw_sums, args.expected_sha256sums)
    verified = gate_file_hashes(archive_resolved, entries)
    files, sessions = classify_files(archive_resolved, verified)
    unlisted = [{"name": p.name, "sha256": sha256_bytes_of_file(p), "bytes": p.stat().st_size}
                for p in sorted(archive_resolved.iterdir()) if p.is_file() and p.name not in verified and p.name != "SHA256SUMS"]
    rec_files, side_files, side_all, run_days = select_run_files(files, sessions, set(args.days) if args.days else None,
                                                                 args.max_files)
    # the per-day output paths are known now: check them too, still before any write
    guard_output_location(archive_resolved, out_root, [qa_dir / f"qa_{d}.json" for d in run_days])
    # ---- every gate has passed: create the output root exclusively (nothing was written so far)
    create_fresh_output_root(out_root, qa_dir)
    run = RunState()
    run.sessions = sessions
    selector = selector_module_binding()    # section 7 binds the section-4 implementation it used
    # ---- contract order: session id then filename date, never hash order
    rec_files.sort(key=lambda f:(int(f['session_id']),f['date']))
    for finfo in rec_files:
        if not args.quiet: print(f"[scan] {finfo['name']}",file=sys.stderr,flush=True)
        process_recorder_file(run,finfo,archive_resolved/finfo['name'],sessions)
    for day_key in run_days: close_day_trade_level(run,run.day(day_key))
    process_contract_population(run,rec_files,archive_resolved,sessions)
    # ---- then the COMPLETE selected sidecar population (all selected files, in date order)
    for finfo in side_files:
        if not args.quiet:
            print(f"[scan] {finfo['name']}", file=sys.stderr, flush=True)
        process_sidecar_file(run, finfo, archive_resolved / finfo["name"])
    # ---- then ALL unselected pinned sidecar files, for the selected windows' markets only
    #      (the archive is pinned; a hash-verified file read for context is recorded as context_only)
    context_files = sidecar_context_files(run, sessions, side_all, side_files)
    for finfo in context_files:
        if not args.quiet:
            print(f"[context] {finfo['name']}", file=sys.stderr, flush=True)
        process_sidecar_file(run, finfo, archive_resolved / finfo["name"], context_only=True)
        finfo["not_scanned_reason"] = None
    close_all_windows(run, files, sessions, side_all)
    newest_sidecar = side_all[-1]["name"] if side_all else None
    last_selected = side_files[-1]["name"] if side_files else None
    closed = [r for recs in run.recon_done.values() for r in recs]
    unscanned_files = sorted({n for r in closed for n in r["unscanned_archive_context_files"]})
    beyond = (bool(side_files) and last_selected == newest_sidecar) or any(r["possible_records_beyond_snapshot"] for r in closed)
    late_records = {
        "last_selected_sidecar_file": last_selected,
        "archive_newest_sidecar_file": newest_sidecar,
        "later_sidecar_files_not_selected": [f["name"] for f in side_all
                                             if side_files and f["date"] > side_files[-1]["date"]],
        "context_sidecar_files_read": [f["name"] for f in context_files],
        "unscanned_archive_context": bool(unscanned_files),
        "unscanned_archive_context_files": unscanned_files,
        "possible_records_beyond_snapshot": beyond,
        "may_have_later_records": bool(unscanned_files) or beyond,
        "note": "All pinned sidecar files are scanned for selected markets; context files may be any date. "
                "Unscanned recorder context is listed separately. A single snapshot cannot establish API "
                "maturation or finality: possible_records_beyond_snapshot stays true for window comparisons. "
                "may_have_later_records is the OR of unread-context uncertainty and this snapshot limitation.",
    }
    for sid, led in run.session_ledger.items():
        sess_files = sessions.get(sid, {}).get("files", [])
        if not led["stop_present"] and sess_files and run.session_last_processed.get(sid) == sess_files[-1] and led["last_t"] is not None:
            run.partial_windows.append({"session_id": sid, "wts": window_of(led["last_t"]), "reason": "open_at_snapshot",
                                        "t": led["last_t"], "day": files[sess_files[-1]]["date"]})
    silence_rows = finalize_silence(run)
    reap_missing, run.reap_expected = finalize_reaps(run, sessions, files)
    identity = finalize_identity(run)
    # ---- outputs
    day_reports = []
    for day_key in run_days:
        rep = build_day_report(run, run.days[day_key], silence_rows, reap_missing, identity, run.recon_done,
                               sessions, files, late_records, selector)
        write_json(qa_dir / f"qa_{day_key}.json", rep)
        day_reports.append(rep)
    day_rows = [summary_row(rep) for rep in day_reports]
    all_row = summary_all_row(day_rows, run) if day_rows else None
    write_csv(qa_dir / "qa_summary.csv", SUMMARY_COLUMNS, day_rows + ([all_row] if all_row else []))
    write_csv(qa_dir / "silence_windows.csv",
              ["day", "window_ts", "cid", "leg", "first_gap_s", "longest_gap_s", "trailing_gap_s", "breaches_threshold",
               "interval_in_run_span", "genuine_rows_in_window", "genuine_rows_outside_window", "file_order_backsteps"],
              silence_rows)
    ledger_rows = []
    for sid in sorted(run.session_ledger, key=lambda s: int(s) if s.isdigit() else 0):
        led = run.session_ledger[sid]
        sess = sessions.get(sid, {})
        ledger_rows.append({"session_id": sid, "schema_version": led["schema_version"], "first_row_utc": utc(led["first_t"]),
                            "last_row_utc": utc(led["last_t"]), "session_stop_present": led["stop_present"],
                            "files": "|".join(led["files"]),
                            "dates_in_archive": "|".join(sess.get("dates_in_archive", [])),
                            "missing_day_files": "|".join(sess.get("missing_day_files", [])),
                            "header_consistent": sess.get("header_consistency", {}).get("consistent"),
                            "args_json": json.dumps(led["args"], sort_keys=True, separators=(",", ":"))})
    write_csv(qa_dir / "session_ledger.csv",
              ["session_id", "schema_version", "first_row_utc", "last_row_utc", "session_stop_present", "files",
               "dates_in_archive", "missing_day_files", "header_consistent", "args_json"],
              ledger_rows)
    write_json(out_root / "input_manifest.json",
               build_input_manifest(args.archive, archive_resolved, pin, entries, files, sessions, unlisted, run_days, args,
                                    late_records, run, selector))
    ended = time.time()
    write_json(out_root / "run_log.json", {
        "generator": "task7_quality_report.py", "started_utc": started_utc, "ended_utc": utc(ended),
        "elapsed_s": sig(ended - started), "python_version": sys.version, "platform": sys.platform,
        "argv": list(argv), "files_processed": [f["name"] for f in run.processed_files],
        "sidecar_files_processed": [f["name"] for f in run.processed_sidecar],
        "sidecar_files_read_for_context_only": [f["name"] for f in run.context_sidecar],
        "note": "not part of the byte-identity gate"})
    if not args.quiet:
        print_human_summary(day_reports, all_row, ended - started, v3_population(files), selector)
    return 0


def main(argv=None):
    try:
        return run_report(sys.argv[1:] if argv is None else argv)
    except ArchiveRefused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
