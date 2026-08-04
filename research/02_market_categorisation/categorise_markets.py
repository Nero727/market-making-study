"""Ground-up market categorisation for the m5 / m15 BTC up/down markets.

Reads ONE input — the recorded event tape (a v10-era data file, used as raw
data only) — and re-derives everything else from scratch: window census,
book coverage, price paths, volatility, and a five-way window taxonomy.
No v10 conclusion, label, or derived statistic is imported; the tape's own
`winner` column is used only at the very end as a cross-check against our
independently derived answer.

Reading guide: the script runs top to bottom in six numbered steps.
Every threshold is declared here at the top so nothing is buried.

Usage:
    python categorise_markets.py --root <POLYBOT_ROOT>
Outputs (next to this script):
    outputs/windows_categorised_m5.csv / _m15.csv  - one row per window
    outputs/summary.json                           - the headline numbers
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# All analysis choices, in one place.
# ----------------------------------------------------------------------------
TAPE = "data/overlap_data_complete/event_tape_full.csv.gz"
DURATION = {"m5": 300, "m15": 900}   # nominal window length in seconds

MIDDLE_BAND = (0.40, 0.60)   # "the market is undecided"
TERMINAL_BAND = 0.80         # mid >= 0.80 or <= 0.20 -> "effectively decided"
CARRY_CAP_S = 60             # a snapshot's state persists at most this long
                             # (prevents one data gap from dominating a window)
WHIPSAW_CROSSINGS = 4        # >= this many 0.5-crossings -> WHIPSAW
CONTESTED_SHARE = 0.50       # >= this share of time in the middle band -> CONTESTED
EARLY_FRACTION = 0.50        # decided within the first half -> EARLY_DECIDED
THIN_MIN_SNAPSHOTS = 30      # fewer usable snapshots than this -> THIN_DATA
MIN_VOL_RETURNS = 30         # need this many 1-second BTC returns for a vol number

PROB_BANDS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]  # where does the price live?
PROB_LABELS = ["0.0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"]


def load_snapshots(root: Path) -> pd.DataFrame:
    """Step 1 — load the book stream and reduce it to one snapshot per second.

    The tape holds several book rows within the same second; we keep the LAST
    one per (market, window, second) as that second's state.  Rows recorded
    outside the window's own lifetime (a few thousand arrive up to ~30 s after
    resolution) are dropped: they describe a market that has already resolved.
    """
    cols = ["market", "window_ts", "etype", "ts_unix",
            "up_bid", "up_ask", "btc"]
    df = pd.read_csv(root / TAPE, usecols=cols)
    book = df[df.etype == "BOOK"].copy()
    book["ts"] = book.ts_unix.astype(np.int64)
    book["window_ts"] = book.window_ts.astype(np.int64)

    book = book.drop_duplicates(subset=["market", "window_ts", "ts"], keep="last")

    dur = book.market.map(DURATION)
    in_window = (book.ts >= book.window_ts) & (book.ts <= book.window_ts + dur)
    dropped = int((~in_window).sum())
    book = book[in_window]

    # A leg is usable when both quotes exist and 0 < bid <= ask < 1.
    two_sided = (
        book.up_bid.notna() & book.up_ask.notna()
        & (book.up_bid > 0) & (book.up_ask < 1) & (book.up_bid <= book.up_ask)
    )
    book["mid"] = np.where(two_sided, (book.up_bid + book.up_ask) / 2, np.nan)
    book["spread"] = np.where(two_sided, book.up_ask - book.up_bid, np.nan)

    print(f"step 1: {len(book):,} one-second snapshots kept "
          f"({dropped:,} outside-window rows dropped)")
    return book


def window_features(g: pd.DataFrame, market: str, window_ts: int) -> dict:
    """Step 2 — describe one window's life as a handful of numbers."""
    dur = DURATION[market]
    ts = g.ts.to_numpy()
    mid = g.mid.to_numpy()

    out = {
        "market": market,
        "window_ts": window_ts,
        "n_snapshots": len(g),
        "observed_span_s": int(ts[-1] - ts[0]) if len(g) else 0,
        "coverage": (ts[-1] - ts[0]) / dur if len(g) else 0.0,
        "updates_per_min": (len(g) - 1) / ((ts[-1] - ts[0]) / 60)
        if len(g) > 1 and ts[-1] > ts[0] else np.nan,
        "median_spread": float(np.nanmedian(g.spread)) if g.spread.notna().any() else np.nan,
        "two_sided_share": float(g.mid.notna().mean()),
    }

    # --- duration-weighted time in each probability band -------------------
    # Each snapshot's mid "holds" until the next snapshot, capped at
    # CARRY_CAP_S so one long gap cannot dominate the picture.
    valid = ~np.isnan(mid)
    hold = np.minimum(np.diff(ts, append=ts[-1] + 1), CARRY_CAP_S)
    band_time = np.zeros(len(PROB_LABELS))
    band_idx = np.digitize(mid[valid], PROB_BANDS[1:-1])  # 0..4
    np.add.at(band_time, band_idx, hold[valid])
    total = band_time.sum()
    for lbl, t in zip(PROB_LABELS, band_time):
        out[f"time_share_{lbl}"] = t / total if total else np.nan

    # --- path shape --------------------------------------------------------
    m = mid[valid]
    t_valid = ts[valid]
    out["crossings_05"] = int(np.sum(np.diff(np.sign(m - 0.5)) != 0)) if len(m) > 1 else 0
    out["final_mid"] = float(m[-1]) if len(m) else np.nan

    # Decision time: first entry into the terminal band after which the mid
    # never returns to the middle band.  Expressed as a fraction of the
    # nominal window (0 = decided at the open, 1 = decided at the close).
    out["decision_frac"] = np.nan
    terminal = (m >= TERMINAL_BAND) | (m <= 1 - TERMINAL_BAND)
    in_middle = (m >= MIDDLE_BAND[0]) & (m <= MIDDLE_BAND[1])
    if terminal.any():
        last_middle = np.where(in_middle)[0].max() if in_middle.any() else -1
        candidates = np.where(terminal)[0]
        candidates = candidates[candidates > last_middle]
        if len(candidates):
            out["decision_frac"] = float((t_valid[candidates[0]] - window_ts) / dur)

    # --- BTC realized volatility (our own, from 1-second returns) ----------
    btc = g.btc.to_numpy()
    ok = ~np.isnan(btc)
    r = np.diff(np.log(btc[ok]))[np.diff(ts[ok]) == 1]
    out["n_btc_returns"] = int(len(r))
    out["btc_vol_1s"] = float(np.std(r, ddof=1)) if len(r) >= MIN_VOL_RETURNS else np.nan
    return out


def categorise(row: pd.Series) -> str:
    """Step 3 — one label per window, first matching rule wins."""
    if row.n_snapshots < THIN_MIN_SNAPSHOTS:
        return "THIN_DATA"
    if row.crossings_05 >= WHIPSAW_CROSSINGS:
        return "WHIPSAW"
    if row["time_share_0.4-0.6"] >= CONTESTED_SHARE:
        return "CONTESTED"
    if not np.isnan(row.decision_frac) and row.decision_frac <= EARLY_FRACTION:
        return "EARLY_DECIDED"
    return "LATE_DECIDED"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    root = Path(args.root)

    book = load_snapshots(root)

    # Step 2+3: one feature row per window, then a category.
    rows = [window_features(g, mkt, w)
            for (mkt, w), g in book.groupby(["market", "window_ts"], sort=True)]
    win = pd.DataFrame(rows)
    win["category"] = win.apply(categorise, axis=1)

    # Step 4: volatility terciles per market (only windows with a vol number).
    win["vol_tercile"] = ""
    for mkt in win.market.unique():
        sel = (win.market == mkt) & win.btc_vol_1s.notna()
        q1, q2 = win.loc[sel, "btc_vol_1s"].quantile([1 / 3, 2 / 3])
        win.loc[sel, "vol_tercile"] = np.select(
            [win.loc[sel, "btc_vol_1s"] <= q1, win.loc[sel, "btc_vol_1s"] <= q2],
            ["low", "mid"], default="high")

    # Step 5: OUR winner vs the tape's label — a cross-check, not an input.
    wrow = pd.read_csv(root / TAPE, usecols=["market", "window_ts", "etype", "winner"])
    wrow = wrow[wrow.etype == "WINDOW"][["market", "window_ts", "winner"]]
    win = win.merge(wrow, on=["market", "window_ts"], how="left")
    win["implied_winner"] = np.select(
        [win.final_mid > 0.5, win.final_mid < 0.5], ["UP", "DOWN"], default="TIED")
    win["winner_norm"] = win.winner.astype(str).str.upper().str[0].map({"U": "UP", "D": "DOWN"})
    win["winner_agrees"] = win.implied_winner == win.winner_norm

    # Step 6: write outputs and print the story.
    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    summary: dict = {}
    for mkt in ("m5", "m15"):
        w = win[win.market == mkt]
        w.to_csv(out_dir / f"windows_categorised_{mkt}.csv", index=False)
        s = {
            "windows": int(len(w)),
            "categories": w.category.value_counts().to_dict(),
            "category_pct": (w.category.value_counts(normalize=True) * 100).round(1).to_dict(),
            "median_coverage": round(float(w.coverage.median()), 3),
            "median_updates_per_min": round(float(w.updates_per_min.median()), 1),
            "median_spread": float(w.median_spread.median()),
            "median_decision_frac": round(float(w.decision_frac.median()), 3),
            "mean_crossings_05": round(float(w.crossings_05.mean()), 2),
            "time_share_means_pct": {
                lbl: round(float(w[f"time_share_{lbl}"].mean()) * 100, 1)
                for lbl in PROB_LABELS},
            "winner_agreement_pct": round(float(w.winner_agrees.mean()) * 100, 2),
            "winner_disagreements": int((~w.winner_agrees).sum()),
            "vol_tercile_bounds": {
                "q33": float(w[w.btc_vol_1s.notna()].btc_vol_1s.quantile(1 / 3)),
                "q67": float(w[w.btc_vol_1s.notna()].btc_vol_1s.quantile(2 / 3))},
            "category_by_vol": {
                t: w[w.vol_tercile == t].category.value_counts().to_dict()
                for t in ("low", "mid", "high")},
        }
        summary[mkt] = s
        print(f"\n=== {mkt}: {s['windows']} windows ===")
        print("categories:", s["categories"])
        print("category % :", s["category_pct"])
        print("median coverage:", s["median_coverage"],
              "| updates/min:", s["median_updates_per_min"],
              "| median spread:", s["median_spread"])
        print("median decision point:", s["median_decision_frac"],
              "of the window | mean 0.5-crossings:", s["mean_crossings_05"])
        print("avg time share per prob band %:", s["time_share_means_pct"])
        print("our winner vs tape label:", s["winner_agreement_pct"], "% agree",
              f"({s['winner_disagreements']} disagree)")
        print("category by vol tercile:", s["category_by_vol"])

    with open(out_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print("\nwrote", out_dir / "summary.json")


if __name__ == "__main__":
    main()
