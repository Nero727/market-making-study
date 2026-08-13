"""Session-continuity numbers for the market-structure report (Task 2, rev. 3).

Derives every July-capture continuity quantity quoted in
MARKET_STRUCTURE_2026-08-05.md §3 from ONE certified input: the July 2026
m15 categorisation-refresh capture census (QMS #31 arc), an in-repo frozen
artifact. No raw tape is read here; this script re-derives, reconstructs,
and gates what the certified census establishes — and states plainly what
it cannot establish.

Semantics (QMS #39 finding 2): a census "session" records the FIRST and
LAST relevant captured event (filtered m15-UP-book or BIN candidate) per
recorder session ID — event bounds, NOT recorder process lifecycle. Gaps
between sessions are therefore intervals between the last relevant event
of one session and the first of the next; they are unobserved intervals,
never "measured downtime".

Input (runtime-pinned, refuse-on-mismatch):
    ../market_categorisation/july2026_m15_refresh/outputs/capture_census.json

What is derived (nothing typed from memory):
  - per-session spans re-computed from first_t/last_t and cross-checked
    against the census's own stored span_hours (refuse on mismatch);
  - the inter-session gap list, with a non-overlap gate;
  - wall span, summed session spans, session_span_share,
    inter_session_gap_hours;
  - a calendar-slot reconstruction from the session bounds alone
    (QMS #39 findings 1+3): every m15 slot in the wall span is classified
    full-session / gap-straddling session-edge / unobserved, the
    full-session count is reconciled against the census's expected
    population, and the session-edge set is reconciled ELEMENT-BY-ELEMENT
    against an independently reconstructed expected edge set (missing and
    extra timestamps both refuse);
  - window-accounting gates: expected == with-data, missing list EMPTY.

Output (next to this script, deterministic bytes, no run timestamps):
    outputs/session_continuity_summary.json

Run:  python session_continuity_from_census.py
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
CENSUS_PATH = (HERE.parent / "market_categorisation" / "july2026_m15_refresh"
               / "outputs" / "capture_census.json")

# Canonical LF/git-blob sha256 of the certified census (QMS #31 arc; created
# 4c30935, revised 5b22919, unchanged through HEAD at drafting time).
CENSUS_SHA256 = "8eb26ac86b9393d85ce3f49bd0ba1f9678fbec6baf65dbaaac125859ce38909d"

SLOT_S = 900            # one m15 calendar slot
SPAN_TOL_H = 0.006      # census stores span_hours rounded to 2 dp


class CensusRefused(RuntimeError):
    """The census failed a pin or a structural gate; nothing is derived."""


def load_census(path: Path = CENSUS_PATH) -> dict:
    """Read + pin-verify the certified census (CRLF-canonicalised to LF)."""
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != CENSUS_SHA256:
        raise CensusRefused(
            f"census sha256 {digest} != pinned {CENSUS_SHA256} ({path}); "
            "if the census was legitimately re-certified, update the pin "
            "under audit — never silently")
    return json.loads(raw.decode("utf-8"))


def _utc(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M")


def _slots(lo: int, hi: int) -> range:
    """All slot starts w (multiples of SLOT_S) with lo <= w <= hi."""
    first = SLOT_S * math.ceil(lo / SLOT_S)
    last = SLOT_S * math.floor(hi / SLOT_S)
    return range(first, last + 1, SLOT_S) if first <= last else range(0)


def derive(census: dict) -> dict:
    """Structural gates + arithmetic + slot reconstruction. Refuses rather
    than emit a summary the report's continuity claim would misstate."""
    sessions = sorted(
        ((sid, s["first_t"], s["last_t"], s["span_hours"])
         for sid, s in census["sessions"].items()),
        key=lambda x: x[1])

    # --- per-session spans, re-derived and cross-checked -------------------
    sess_rows = []
    for sid, first_t, last_t, stored_h in sessions:
        if last_t < first_t:
            raise CensusRefused(f"session {sid}: last_t < first_t")
        span_s = last_t - first_t
        if abs(span_s / 3600.0 - stored_h) > SPAN_TOL_H:
            raise CensusRefused(
                f"session {sid}: derived span {span_s / 3600.0:.4f} h "
                f"disagrees with stored span_hours {stored_h}")
        sess_rows.append({"session": sid,
                          "first_utc": _utc(first_t), "last_utc": _utc(last_t),
                          "span_s": round(span_s, 3),
                          "is_stub_session": span_s < SLOT_S})

    # --- inter-session gaps (event-bound intervals), non-overlap gate ------
    gaps = []
    for (sid_a, _, last_a, _), (sid_b, first_b, _, _) in zip(sessions, sessions[1:]):
        gap_s = first_b - last_a
        if gap_s < 0:
            raise CensusRefused(f"sessions {sid_a}->{sid_b} overlap ({gap_s:.3f} s)")
        gaps.append({"after_session": sid_a, "before_session": sid_b,
                     "gap_s": round(gap_s, 3)})

    # --- wall span / summed session spans / share --------------------------
    wall_s = sessions[-1][2] - sessions[0][1]
    span_sum_s = sum(last_t - first_t for _, first_t, last_t, _ in sessions)
    gap_sum_s = wall_s - span_sum_s

    # --- calendar-slot reconstruction from session bounds (QMS #39 f1+f3) --
    # Full-session slots: [w, w+SLOT_S] wholly inside one session's
    # [first_t, last_t] (float bounds — the certified loader's population
    # rule; the gate below reconciles the count against the census).
    full_session = set()
    for _, first_t, last_t, _ in sessions:
        full_session.update(
            _slots(math.ceil(first_t), math.floor(last_t) - SLOT_S))
    # Session-edge slots: overlap some session's observed event seconds
    # under the loader's inclusive in-window rule (wts <= sec <= wts+SLOT_S,
    # int() of a positive epoch = floor), but are not full-session slots.
    edge_expected = set()
    for _, first_t, last_t, _ in sessions:
        f, l = int(first_t), int(last_t)
        edge_expected.update(_slots(f - SLOT_S, l))
    edge_expected -= full_session
    # Wall-span calendar slots and their classification.
    wall_slots = set(_slots(math.ceil(sessions[0][1]),
                            math.floor(sessions[-1][2]) - SLOT_S))
    unobserved = sorted(wall_slots - full_session - edge_expected)

    # --- reconciliation gates ---------------------------------------------
    expected = census["expected_full_session_windows"]
    with_data = census["primary_windows_with_data"]
    missing = census["missing_window_ts"]
    edge_census = set(census["edge_window_ts"])
    edge_with_data = census["edge_windows_with_data"]
    if missing != []:
        raise CensusRefused(f"missing_window_ts is not empty: {missing}")
    if expected != with_data:
        raise CensusRefused(f"expected {expected} != with-data {with_data}")
    if len(full_session) != expected:
        raise CensusRefused(
            f"reconstructed full-session slot count {len(full_session)} "
            f"!= census expected {expected}")
    if edge_expected != edge_census:
        raise CensusRefused(
            "session-edge set mismatch: "
            f"missing from census {sorted(edge_expected - edge_census)}, "
            f"extra in census {sorted(edge_census - edge_expected)}")
    if len(edge_census) != edge_with_data:
        raise CensusRefused(
            f"{len(edge_census)} edge windows listed but "
            f"{edge_with_data} with data")
    n_straddling = len(edge_census & wall_slots)
    n_outer = len(edge_census - wall_slots)
    if len(wall_slots) != len(full_session) + n_straddling + len(unobserved):
        raise CensusRefused("slot classification does not partition the wall span")

    return {
        "input_census_sha256": CENSUS_SHA256,
        "capture_first_utc": _utc(sessions[0][1]),
        "capture_last_utc": _utc(sessions[-1][2]),
        "wall_span_days": round(wall_s / 86400.0, 2),
        "wall_span_hours": round(wall_s / 3600.0, 2),
        "session_span_hours_total": round(span_sum_s / 3600.0, 2),
        "inter_session_gap_hours": round(gap_sum_s / 3600.0, 2),
        "session_span_share": round(span_sum_s / wall_s, 4),
        "n_sessions": len(sess_rows),
        "n_stub_sessions": sum(r["is_stub_session"] for r in sess_rows),
        "sessions": sess_rows,
        "n_gaps": len(gaps),
        "largest_gap_s": round(max(g["gap_s"] for g in gaps), 3),
        "gaps": gaps,
        "n_calendar_slots_in_wall_span": len(wall_slots),
        "n_full_session_windows": expected,
        "n_missing_windows": len(missing),
        "n_session_edge_windows": len(edge_census),
        "n_gap_straddling_edge_windows": n_straddling,
        "n_outer_boundary_edge_windows": n_outer,
        "n_unobserved_full_slots": len(unobserved),
        "unobserved_slot_ts": unobserved,
    }


def main() -> None:
    summary = derive(load_census())
    out = HERE / "outputs" / "session_continuity_summary.json"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(summary, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"wrote {out.relative_to(HERE)}")
    print(f"capture {summary['capture_first_utc']} -> {summary['capture_last_utc']} UTC "
          f"({summary['wall_span_days']} days)")
    print(f"sessions {summary['n_sessions']} ({summary['n_stub_sessions']} stubs) | "
          f"session spans {summary['session_span_hours_total']} h | "
          f"inter-session gaps {summary['inter_session_gap_hours']} h "
          f"({summary['n_gaps']}, largest {summary['largest_gap_s']} s) | "
          f"span share {summary['session_span_share']:.2%}")
    print(f"slots in wall span {summary['n_calendar_slots_in_wall_span']} = "
          f"{summary['n_full_session_windows']} full-session (all with data, "
          f"{summary['n_missing_windows']} missing) + "
          f"{summary['n_gap_straddling_edge_windows']} gap-straddling edge + "
          f"{summary['n_unobserved_full_slots']} unobserved "
          f"({summary['unobserved_slot_ts']})")
    print(f"session-edge windows {summary['n_session_edge_windows']} "
          f"(+{summary['n_outer_boundary_edge_windows']} outer-boundary, "
          f"outside the wall-span slot set), set-reconciled against the census")


if __name__ == "__main__":
    main()
