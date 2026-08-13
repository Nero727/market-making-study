"""Session-continuity numbers for the market-structure report (Task 2, rev. 3).

Derives every July-capture continuity quantity quoted in
MARKET_STRUCTURE_2026-08-05.md §3 from ONE certified input: the July 2026
m15 categorisation-refresh capture census (QMS #31 arc), an in-repo frozen
artifact. No raw tape is read here; this script only re-derives and gates
what the certified census already establishes.

Input (runtime-pinned, refuse-on-mismatch):
    ../market_categorisation/july2026_m15_refresh/outputs/capture_census.json

What is derived (nothing typed from memory):
  - per-session spans re-computed from first_t/last_t and cross-checked
    against the census's own stored span_hours (refuse on mismatch);
  - the inter-session gap list (recorder restarts), with a non-overlap gate;
  - wall span, covered time, idle time, capture-uptime share;
  - window accounting gates: expected == with-data, missing list EMPTY,
    edge-window count consistent — the report's continuity claim depends on
    exactly these, so a census that no longer supports them must refuse.

Output (next to this script, deterministic bytes, no run timestamps):
    outputs/session_continuity_summary.json

Run:  python session_continuity_from_census.py
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
CENSUS_PATH = (HERE.parent / "market_categorisation" / "july2026_m15_refresh"
               / "outputs" / "capture_census.json")

# Canonical LF/git-blob sha256 of the certified census (QMS #31 arc; created
# 4c30935, revised 5b22919, unchanged through HEAD at drafting time).
CENSUS_SHA256 = "8eb26ac86b9393d85ce3f49bd0ba1f9678fbec6baf65dbaaac125859ce38909d"

WINDOW_S = 900          # one m15 window; sessions shorter than this = restart stubs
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


def derive(census: dict) -> dict:
    """Structural gates + arithmetic. Refuses rather than emit a summary the
    report's continuity claim would misstate."""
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
                          "is_restart_stub": span_s < WINDOW_S})

    # --- inter-session gaps (recorder restarts), non-overlap gate ----------
    gaps = []
    for (sid_a, _, last_a, _), (sid_b, first_b, _, _) in zip(sessions, sessions[1:]):
        gap_s = first_b - last_a
        if gap_s < 0:
            raise CensusRefused(f"sessions {sid_a}->{sid_b} overlap ({gap_s:.3f} s)")
        gaps.append({"after_session": sid_a, "before_session": sid_b,
                     "gap_s": round(gap_s, 3)})

    # --- wall / covered / idle / uptime ------------------------------------
    wall_s = sessions[-1][2] - sessions[0][1]
    covered_s = sum(last_t - first_t for _, first_t, last_t, _ in sessions)
    idle_s = wall_s - covered_s

    # --- window-accounting gates: the continuity claim itself --------------
    expected = census["expected_full_session_windows"]
    with_data = census["primary_windows_with_data"]
    missing = census["missing_window_ts"]
    edge_ts = census["edge_window_ts"]
    edge_with_data = census["edge_windows_with_data"]
    if missing != []:
        raise CensusRefused(f"missing_window_ts is not empty: {missing}")
    if expected != with_data:
        raise CensusRefused(f"expected {expected} != with-data {with_data}")
    if len(edge_ts) != edge_with_data:
        raise CensusRefused(
            f"{len(edge_ts)} edge windows listed but {edge_with_data} with data")

    return {
        "input_census_sha256": CENSUS_SHA256,
        "capture_first_utc": _utc(sessions[0][1]),
        "capture_last_utc": _utc(sessions[-1][2]),
        "wall_span_days": round(wall_s / 86400.0, 2),
        "wall_span_hours": round(wall_s / 3600.0, 2),
        "covered_hours": round(covered_s / 3600.0, 2),
        "idle_hours": round(idle_s / 3600.0, 2),
        "capture_uptime_share": round(covered_s / wall_s, 4),
        "n_sessions": len(sess_rows),
        "n_restart_stub_sessions": sum(r["is_restart_stub"] for r in sess_rows),
        "sessions": sess_rows,
        "n_gaps": len(gaps),
        "largest_gap_s": round(max(g["gap_s"] for g in gaps), 3),
        "gaps": gaps,
        "expected_full_session_windows": expected,
        "windows_with_data": with_data,
        "n_missing_windows": len(missing),
        "edge_windows_all_with_data": edge_with_data,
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
    print(f"sessions {summary['n_sessions']} ({summary['n_restart_stub_sessions']} restart stubs) | "
          f"covered {summary['covered_hours']} h | idle {summary['idle_hours']} h "
          f"({summary['n_gaps']} gaps, largest {summary['largest_gap_s']} s) | "
          f"uptime {summary['capture_uptime_share']:.2%}")
    print(f"windows: {summary['windows_with_data']}/{summary['expected_full_session_windows']} "
          f"expected with data, {summary['n_missing_windows']} missing; "
          f"all {summary['edge_windows_all_with_data']} edge windows had data")


if __name__ == "__main__":
    main()
