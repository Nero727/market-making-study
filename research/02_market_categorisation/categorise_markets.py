"""Ground-up market categorisation for the m5 / m15 BTC up/down markets.

Revision 2 — applies the four QMS #8 audit findings: tie-safe 0.5-crossing
counting, an explicit non-overlapping probability partition, correct
final-snapshot carry toward window end, and a THIN_DATA gate on USABLE
snapshots. Also emits the denominators the report must disclose.

Reads ONE input — the recorded event tape (a v10-era data file, used as raw
data only) — and re-derives everything else from scratch. The tape's own
`winner` column is used only at the very end as a label-consistency check.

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

# One explicit, non-overlapping probability partition, aligned with the
# decision rule (QMS #8 finding 2):
#   band 0: p <= 0.20          (terminal DOWN zone)
#   band 1: 0.20 < p < 0.40
#   band 2: 0.40 <= p <= 0.60  (the "middle" / undecided band)
#   band 3: 0.60 < p < 0.80
#   band 4: p >= 0.80          (terminal UP zone)
PROB_LABELS = ["le0.20", "0.20-0.40", "0.40-0.60", "0.60-0.80", "ge0.80"]
MIDDLE_LO, MIDDLE_HI = 0.40, 0.60
TERMINAL_HI, TERMINAL_LO = 0.80, 0.20

CARRY_CAP_S = 60             # a snapshot's state persists at most this long
WHIPSAW_CROSSINGS = 4        # >= this many TRUE side changes -> WHIPSAW
CONTESTED_SHARE = 0.50       # >= this share of valid state time in the middle band
EARLY_FRACTION = 0.50        # decided within the first half -> EARLY_DECIDED
THIN_MIN_USABLE = 30         # fewer USABLE snapshots than this -> THIN_DATA
MIN_VOL_RETURNS = 30         # 1-second BTC returns needed for a vol number


def prob_band(m: np.ndarray) -> np.ndarray:
    """Map mids to the five bands above (first matching rule wins)."""
    return np.select([m <= TERMINAL_LO, m < MIDDLE_LO, m <= MIDDLE_HI, m < TERMINAL_HI],
                     [0, 1, 2, 3], default=4)


def tie_safe_crossings(m: np.ndarray) -> int:
    """Count TRUE side changes of 0.5: touching 0.5 and returning to the same
    side is NOT a crossing (QMS #8 finding 1). Zero signs are discarded, then
    changes between the remaining signs are counted."""
    s = np.sign(m - 0.5)
    s = s[s != 0]
    return int(np.sum(np.diff(s) != 0)) if len(s) > 1 else 0


def load_snapshots(root: Path) -> pd.DataFrame:
    """Step 1 — one snapshot per second, inside the window's own lifetime."""
    cols = ["market", "window_ts", "etype", "ts_unix", "up_bid", "up_ask", "btc"]
    df = pd.read_csv(root / TAPE, usecols=cols)
    book = df[df.etype == "BOOK"].copy()
    book["ts"] = book.ts_unix.astype(np.int64)
    book["window_ts"] = book.window_ts.astype(np.int64)
    book = book.drop_duplicates(subset=["market", "window_ts", "ts"], keep="last")

    dur = book.market.map(DURATION)
    in_window = (book.ts >= book.window_ts) & (book.ts <= book.window_ts + dur)
    dropped = int((~in_window).sum())
    book = book[in_window]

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
    window_end = window_ts + dur
    ts = g.ts.to_numpy()
    mid = g.mid.to_numpy()
    valid = ~np.isnan(mid)

    out = {
        "market": market,
        "window_ts": window_ts,
        "n_snapshots": len(g),
        "n_usable_snapshots": int(valid.sum()),   # QMS #8 finding 4
        "observed_span_s": int(ts[-1] - ts[0]) if len(g) else 0,
        "coverage": (ts[-1] - ts[0]) / dur if len(g) else 0.0,
        "updates_per_min": (len(g) - 1) / ((ts[-1] - ts[0]) / 60)
        if len(g) > 1 and ts[-1] > ts[0] else np.nan,
        "median_spread": float(np.nanmedian(g.spread)) if g.spread.notna().any() else np.nan,
        "two_sided_share": float(valid.mean()) if len(g) else np.nan,
    }

    # --- duration-weighted time in each probability band --------------------
    # Each snapshot's state holds until the next snapshot, capped at
    # CARRY_CAP_S. The FINAL snapshot carries toward the nominal window end,
    # also capped (QMS #8 finding 3) — not a flat one second.
    hold = np.diff(ts).astype(float) if len(ts) > 1 else np.array([])
    final_hold = min(max(window_end - ts[-1], 0), CARRY_CAP_S) if len(ts) else 0.0
    hold = np.minimum(np.append(hold, final_hold), CARRY_CAP_S)

    band_time = np.zeros(len(PROB_LABELS))
    if valid.any():
        np.add.at(band_time, prob_band(mid[valid]), hold[valid])
    valid_state_time = float(band_time.sum())
    # The DENOMINATOR of every time share below is valid-state carried time,
    # NOT the full window (QMS #8 finding 5) — both are reported.
    out["valid_state_time_s"] = valid_state_time
    out["valid_state_share_of_window"] = valid_state_time / dur
    for lbl, t in zip(PROB_LABELS, band_time):
        out[f"time_share_{lbl}"] = t / valid_state_time if valid_state_time else np.nan
    out["middle_heavy"] = bool(valid_state_time
                               and band_time[2] / valid_state_time >= CONTESTED_SHARE)

    # --- path shape ---------------------------------------------------------
    m = mid[valid]
    t_valid = ts[valid]
    out["crossings_05"] = tie_safe_crossings(m)   # QMS #8 finding 1
    out["final_mid"] = float(m[-1]) if len(m) else np.nan

    # Decision point: first entry into a terminal zone after which the mid is
    # never SUBSEQUENTLY OBSERVED in the middle band. 0 = decided at the
    # open, 1 = at the close, NaN = no such point exists in this window.
    out["decision_frac"] = np.nan
    terminal = (m >= TERMINAL_HI) | (m <= TERMINAL_LO)
    in_middle = (m >= MIDDLE_LO) & (m <= MIDDLE_HI)
    if terminal.any():
        last_middle = np.where(in_middle)[0].max() if in_middle.any() else -1
        candidates = np.where(terminal)[0]
        candidates = candidates[candidates > last_middle]
        if len(candidates):
            out["decision_frac"] = float((t_valid[candidates[0]] - window_ts) / dur)

    # --- BTC realized volatility (our own, from 1-second returns) -----------
    btc = g.btc.to_numpy()
    ok = ~np.isnan(btc)
    r = np.diff(np.log(btc[ok]))[np.diff(ts[ok]) == 1]
    out["n_btc_returns"] = int(len(r))
    out["btc_vol_1s"] = float(np.std(r, ddof=1)) if len(r) >= MIN_VOL_RETURNS else np.nan
    return out


def categorise(row: pd.Series) -> str:
    """Step 3 — one label per window, first matching rule wins.

    Because WHIPSAW outranks CONTESTED, a window can be middle-heavy and
    still be labelled WHIPSAW; CONTESTED therefore means "middle-heavy
    WITHOUT an earlier THIN/WHIPSAW match". The `middle_heavy` column keeps
    the precedence-free fact.
    """
    if row.n_usable_snapshots < THIN_MIN_USABLE:
        return "THIN_DATA"
    if row.crossings_05 >= WHIPSAW_CROSSINGS:
        return "WHIPSAW"
    if row["time_share_0.40-0.60"] >= CONTESTED_SHARE:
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
    rows = [window_features(g, mkt, w)
            for (mkt, w), g in book.groupby(["market", "window_ts"], sort=True)]
    win = pd.DataFrame(rows)
    win["category"] = win.apply(categorise, axis=1)

    # Volatility terciles per market (windows with a vol number only).
    win["vol_tercile"] = ""
    for mkt in win.market.unique():
        sel = (win.market == mkt) & win.btc_vol_1s.notna()
        q1, q2 = win.loc[sel, "btc_vol_1s"].quantile([1 / 3, 2 / 3])
        win.loc[sel, "vol_tercile"] = np.select(
            [win.loc[sel, "btc_vol_1s"] <= q1, win.loc[sel, "btc_vol_1s"] <= q2],
            ["low", "mid"], default="high")

    # Label-consistency check (NOT an input, NOT an accuracy claim): our
    # final-mid-implied side vs the tape's recorded winner label.
    wrow = pd.read_csv(root / TAPE, usecols=["market", "window_ts", "etype", "winner"])
    wrow = wrow[wrow.etype == "WINDOW"][["market", "window_ts", "winner"]]
    win = win.merge(wrow, on=["market", "window_ts"], how="left")
    win["implied_winner"] = np.select(
        [win.final_mid > 0.5, win.final_mid < 0.5], ["UP", "DOWN"], default="TIED")
    win["winner_norm"] = win.winner.astype(str).str.upper().str[0].map({"U": "UP", "D": "DOWN"})
    win["winner_agrees"] = win.implied_winner == win.winner_norm

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    summary: dict = {}
    for mkt in ("m5", "m15"):
        w = win[win.market == mkt]
        w.to_csv(out_dir / f"windows_categorised_{mkt}.csv", index=False)
        dec = w.decision_frac.dropna()
        s = {
            "windows": int(len(w)),
            "categories": w.category.value_counts().to_dict(),
            "category_pct": (w.category.value_counts(normalize=True) * 100).round(1).to_dict(),
            "middle_heavy_windows": int(w.middle_heavy.sum()),
            "median_coverage": round(float(w.coverage.median()), 3),
            "median_valid_state_share": round(float(w.valid_state_share_of_window.median()), 3),
            "median_updates_per_min": round(float(w.updates_per_min.median()), 1),
            "median_spread": float(w.median_spread.median()),
            "decision_defined_windows": int(len(dec)),
            "median_decision_frac": round(float(dec.median()), 3) if len(dec) else None,
            "mean_crossings_05": round(float(w.crossings_05.mean()), 2),
            "time_share_means_pct": {
                lbl: round(float(w[f"time_share_{lbl}"].mean()) * 100, 1)
                for lbl in PROB_LABELS},
            "winner_agreement_pct": round(float(w.winner_agrees.mean()) * 100, 2),
            "winner_disagreements": int((~w.winner_agrees).sum()),
            "category_by_vol": {
                t: w[w.vol_tercile == t].category.value_counts().to_dict()
                for t in ("low", "mid", "high")},
        }
        summary[mkt] = s
        print(f"\n=== {mkt}: {s['windows']} windows ===")
        print("categories:", s["categories"])
        print("category % :", s["category_pct"])
        print("middle-heavy windows (precedence-free):", s["middle_heavy_windows"])
        print("median coverage:", s["median_coverage"],
              "| valid-state share:", s["median_valid_state_share"],
              "| updates/min:", s["median_updates_per_min"],
              "| median spread:", s["median_spread"])
        print(f"decision defined in {s['decision_defined_windows']} windows,"
              f" median point {s['median_decision_frac']}"
              f" | mean tie-safe crossings {s['mean_crossings_05']}")
        print("avg time share per prob band % (of valid state time):",
              s["time_share_means_pct"])
        print("label consistency:", s["winner_agreement_pct"], "% agree",
              f"({s['winner_disagreements']} disagree)")
        print("category by vol tercile:", s["category_by_vol"])

    with open(out_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print("\nwrote", out_dir / "summary.json")


if __name__ == "__main__":
    main()
