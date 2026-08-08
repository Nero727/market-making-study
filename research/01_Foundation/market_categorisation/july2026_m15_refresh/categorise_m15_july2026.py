"""July-2026 m15 refresh of the market categorisation (drift check).

Re-runs the task-1 window taxonomy on the July 5-30 2026 recorder_v2 raw
tape, m15 markets ONLY (operator-scoped). The taxonomy itself is NOT
reimplemented: `prob_band`, `tie_safe_crossings`, `window_features` and
`categorise` are IMPORTED UNCHANGED from the QMS #10-approved
`../categorise_markets.py`. Only the loader is new, because the input
format changed:

  March tape : sampler CSV, one BOOK row per second while capture ran.
  July tape  : recorder_v2 event log (jsonl.gz), a PM_BOOK event only when
               the book changes, plus BIN events (Binance top of book).

Bridging rule (disclosed in the report): a "snapshot" here is a SECOND that
contains at least one PM_BOOK event for the window's UP leg (last event in
the second wins), so seconds without book activity have no row - exactly the
gap situation the audited carry logic (hold capped at CARRY_CAP_S = 60 s)
already handles. In-window filter, two-sided validity, mid construction and
every threshold are the audited ones, byte-unchanged.

No winner label exists on this tape, so the March label-consistency check
has no July counterpart (reported as a limitation, not silently skipped).

Usage:
    python categorise_m15_july2026.py [--raw-dir "G:/Meine Ablage/recorder_v2_raw"]
Outputs (next to this script):
    outputs/windows_categorised_m15_july.csv   - one row per window
    outputs/summary_july_m15.json              - headline numbers
    outputs/capture_census.json                - sessions, gaps, missing windows
"""

from __future__ import annotations

import argparse
import gzip
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Import the audited taxonomy, unchanged, from the March module.
# ---------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
MARCH = HERE.parent / "categorise_markets.py"
spec = importlib.util.spec_from_file_location("categorise_markets", MARCH)
march = importlib.util.module_from_spec(spec)
spec.loader.exec_module(march)

MARKET = "m15"
DUR = march.DURATION[MARKET]          # 900 s
SLUG_TOKEN = b'"slug":"btc-updown-15m-'
UP_TOKEN = b'"leg":"UP"'
BIN_TOKEN = b'"src":"BIN"'
FNAME_RE = re.compile(r"recorder_(\d+)_(\d{8})\.jsonl\.gz$")


def two_sided_mid(bid, ask):
    """The audited validity rule (load_snapshots step): both sides present,
    bid > 0, ask < 1, bid <= ask -> (mid, spread); else (nan, nan)."""
    if bid is None or ask is None:
        return math.nan, math.nan
    if bid > 0 and ask < 1 and bid <= ask:
        return (bid + ask) / 2, ask - bid
    return math.nan, math.nan


def stream_tape(raw_dir: Path):
    """One pass over every recorder file, chronological (name sort =
    session id then day, and session ids increase with time).

    Returns:
      books    : {window_ts: {abs_sec: (t, bid, ask)}}   last event per second
      btc      : {abs_sec: (t, px)}                      last BIN event per second
      sessions : {session_id: [first_t, last_t]}         observed span per session
      counters : dict of line-census numbers for the report
    """
    books: dict[int, dict[int, tuple]] = {}
    btc: dict[int, tuple] = {}
    sessions: dict[int, list] = {}
    n_lines = n_m15_up = n_bin = n_bad = n_outside = 0

    files = sorted(raw_dir.glob("recorder_*.jsonl.gz"))
    if not files:
        sys.exit(f"no recorder_*.jsonl.gz under {raw_dir}")
    for f in files:
        session = int(FNAME_RE.search(f.name).group(1))
        print(f"  reading {f.name} ...", flush=True)
        with gzip.open(f, "rb") as fh:
            for line in fh:
                n_lines += 1
                is_book = SLUG_TOKEN in line and UP_TOKEN in line
                is_bin = (not is_book) and BIN_TOKEN in line
                if not (is_book or is_bin):
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    n_bad += 1
                    continue
                t = ev["t"]
                span = sessions.setdefault(session, [t, t])
                span[0], span[1] = min(span[0], t), max(span[1], t)
                sec = int(t)
                if is_bin:
                    n_bin += 1
                    prev = btc.get(sec)
                    if prev is None or t >= prev[0]:
                        btc[sec] = (t, ev["px"])
                    continue
                n_m15_up += 1
                wts = ev["wts"]
                # The audited in-window rule: window_ts <= ts <= window_ts+dur.
                if not (wts <= sec <= wts + DUR):
                    n_outside += 1
                    continue
                w = books.setdefault(wts, {})
                prev = w.get(sec)
                if prev is None or t >= prev[0]:
                    w[sec] = (t, ev.get("bid"), ev.get("ask"))
    counters = {"lines_total": n_lines, "m15_up_book_events": n_m15_up,
                "bin_events": n_bin, "bad_json_lines": n_bad,
                "outside_window_events_dropped": n_outside}
    return books, btc, sessions, counters


def window_frame(secs: dict[int, tuple], btc: dict[int, tuple]) -> pd.DataFrame:
    """Shape one window's per-second events into the exact frame the audited
    window_features() expects: columns ts, mid, spread, btc, sorted by ts."""
    ts = np.array(sorted(secs), dtype=np.int64)
    mids, spreads = zip(*(two_sided_mid(secs[s][1], secs[s][2]) for s in ts))
    px = [btc[s][1] if s in btc else math.nan for s in ts]
    return pd.DataFrame({"ts": ts, "mid": mids, "spread": spreads,
                         "btc": px})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=r"G:\Meine Ablage\recorder_v2_raw")
    args = ap.parse_args()

    print("step 1: streaming the recorder tape (m15 UP books + BIN) ...")
    books, btc, sessions, counters = stream_tape(Path(args.raw_dir))
    kept = sum(len(v) for v in books.values())
    print(f"step 1: {kept:,} per-second snapshots kept across "
          f"{len(books):,} m15 windows "
          f"({counters['outside_window_events_dropped']:,} outside-window "
          f"events dropped, {counters['bad_json_lines']} bad lines)")

    # --- expected-window census (which m15 windows COULD the tape contain?) --
    # A window counts as expected if its full [wts, wts+900] lies inside one
    # observed session span; windows in capture gaps are listed as missing.
    expected = set()
    for lo, hi in sessions.values():
        w0 = math.ceil(lo / DUR) * DUR
        while w0 + DUR <= hi:
            expected.add(w0)
            w0 += DUR
    present = set(books)
    missing = sorted(expected - present)

    print("step 2: audited per-window features + labels ...")
    rows = []
    for wts in sorted(books):
        g = window_frame(books[wts], btc)
        rows.append(march.window_features(g, MARKET, wts))
    win = pd.DataFrame(rows)
    win["category"] = win.apply(march.categorise, axis=1)

    # Volatility terciles exactly as the audited main() builds them,
    # restricted to this market's windows with a vol number.
    win["vol_tercile"] = ""
    sel = win.btc_vol_1s.notna()
    if sel.any():
        q1, q2 = win.loc[sel, "btc_vol_1s"].quantile([1 / 3, 2 / 3])
        win.loc[sel, "vol_tercile"] = np.select(
            [win.loc[sel, "btc_vol_1s"] <= q1, win.loc[sel, "btc_vol_1s"] <= q2],
            ["low", "mid"], default="high")

    # No winner label on this tape; keep only our own implied side.
    win["implied_winner"] = np.select(
        [win.final_mid > 0.5, win.final_mid < 0.5], ["UP", "DOWN"], default="TIED")

    out_dir = HERE / "outputs"
    out_dir.mkdir(exist_ok=True)
    win.to_csv(out_dir / "windows_categorised_m15_july.csv", index=False)

    dec = win.decision_frac.dropna()
    summary = {
        "windows": int(len(win)),
        "expected_windows_in_capture": len(expected),
        "windows_with_no_data": len(missing),
        "categories": win.category.value_counts().to_dict(),
        "category_pct": (win.category.value_counts(normalize=True) * 100)
        .round(1).to_dict(),
        "middle_heavy_windows": int(win.middle_heavy.sum()),
        "median_coverage": round(float(win.coverage.median()), 3),
        "median_valid_state_share":
            round(float(win.valid_state_share_of_window.median()), 3),
        "median_updates_per_min": round(float(win.updates_per_min.median()), 1),
        "median_spread": float(win.median_spread.median()),
        "decision_defined_windows": int(len(dec)),
        "median_decision_frac": round(float(dec.median()), 3) if len(dec) else None,
        "mean_crossings_05": round(float(win.crossings_05.mean()), 2),
        "time_share_means_pct": {
            lbl: round(float(win[f"time_share_{lbl}"].mean()) * 100, 1)
            for lbl in march.PROB_LABELS},
        "category_by_vol": {
            t: win[win.vol_tercile == t].category.value_counts().to_dict()
            for t in ("low", "mid", "high")},
        "implied_winner_counts": win.implied_winner.value_counts().to_dict(),
        "line_census": counters,
    }
    with open(out_dir / "summary_july_m15.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    census = {
        "sessions": {str(s): {"first_t": lo, "last_t": hi,
                              "span_hours": round((hi - lo) / 3600, 2)}
                     for s, (lo, hi) in sorted(sessions.items())},
        "expected_windows": len(expected),
        "windows_with_data": len(present & expected),
        "windows_with_data_outside_expected": len(present - expected),
        "missing_window_ts": missing,
    }
    with open(out_dir / "capture_census.json", "w", encoding="utf-8") as fh:
        json.dump(census, fh, indent=2)

    print(f"\n=== m15 July 2026: {summary['windows']} windows "
          f"({summary['expected_windows_in_capture']} expected in capture, "
          f"{summary['windows_with_no_data']} missing) ===")
    print("categories :", summary["categories"])
    print("category % :", summary["category_pct"])
    print("middle-heavy (precedence-free):", summary["middle_heavy_windows"])
    print("median coverage:", summary["median_coverage"],
          "| valid-state share:", summary["median_valid_state_share"],
          "| updates/min:", summary["median_updates_per_min"],
          "| median spread:", summary["median_spread"])
    print(f"decision defined in {summary['decision_defined_windows']},"
          f" median point {summary['median_decision_frac']}"
          f" | mean tie-safe crossings {summary['mean_crossings_05']}")
    print("avg time share per band %:", summary["time_share_means_pct"])
    print("category by vol tercile:", summary["category_by_vol"])
    print("\nwrote", out_dir / "summary_july_m15.json")


if __name__ == "__main__":
    main()
