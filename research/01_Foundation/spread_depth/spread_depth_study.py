"""Spread & depth study — task 5, the first factsheet implementation slice.

Questions (inherited from the categorisation and structure modules, framed
by Harris chs. 13-14): how does the quoted spread distribute and move with
time-to-resolution, probability level, BTC-volatility regime, and window
category; what do the m15 depth ladders hold, and how does depth behave
toward expiry and near price extremes; what does top-of-book imbalance look
like.

Definitions are REUSED from audited artifacts, not reinvented:
- analytical snapshot population: dedup keep-last per second, bounded to
  [window_ts, window_ts + duration] (QMS #5-family rule);
- leg validity: 0 < bid <= ask < 1, both fields present;
- probability partition: imported from the audited categorisation script
  (single source of truth for band edges);
- time-to-resolution buckets: the ruled quintiles (m5 4<m<=5 ... 0<=m<=1;
  m15 12<m<=15 ... 0<=m<=3); out-of-range refused and counted;
- vol terciles + window categories: joined from the audited module output
  windows_categorised_{market}.csv (our own published artifact);
- m15 ladder validation: the approved F3 rules — JSON [price, size] pairs,
  prices in (0,1) on the 0.001 grid, sizes > 0, bids strictly descending,
  asks strictly ascending, no duplicate levels, and the first level must
  equal the row's top-of-book price; a failing ladder is excluded and
  counted (that side only);
- exact arithmetic: spreads and price distances in integer thousandths.

Scope caveats: snapshot-based (~1 s cadence); depth exists for m15 ONLY;
book facts are venue-wide; no venue tick-size claim is made anywhere.

Usage:
    python spread_depth_study.py --root <POLYBOT_ROOT>
Outputs: outputs/spread_summary.json, outputs/depth_summary.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent

# single-source the ruled probability partition + durations
_spec = importlib.util.spec_from_file_location(
    "cat", HERE.parent / "market_categorisation" / "categorise_markets.py")
cat = importlib.util.module_from_spec(_spec)
sys.modules["cat"] = cat
_spec.loader.exec_module(cat)

TAPE = "data/overlap_data_complete/event_tape_full.csv.gz"
M15_BOOK = "data/overlap_data/m15_book_overlap.csv.gz"
DURATION = cat.DURATION                      # {"m5": 300, "m15": 900}
PROB_LABELS = cat.PROB_LABELS                # le0.20 ... ge0.80
TTR_EDGES = {"m5": [4, 3, 2, 1], "m15": [12, 9, 6, 3]}   # ruled quintiles
TTR_LABELS = {"m5": ["4_5", "3_4", "2_3", "1_2", "0_1"],
              "m15": ["12_15", "9_12", "6_9", "3_6", "0_3"]}
BANDS_MILLI = [10, 30, 50]                   # |price-best| <= 0.01/0.03/0.05


def ttr_bucket(mins_left: np.ndarray, market: str) -> np.ndarray:
    """Ruled quintiles; returns index 0..4, or -1 for out-of-range."""
    e = TTR_EDGES[market]
    dur_min = DURATION[market] / 60
    out = np.select(
        [mins_left > e[0], mins_left > e[1], mins_left > e[2], mins_left > e[3],
         mins_left >= 0],
        [0, 1, 2, 3, 4], default=-1)
    out[mins_left > dur_min] = -1
    return out


def dist(x: np.ndarray) -> dict:
    """n, mean, and standard quantiles of a 1-D array (pooled basis)."""
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return {"n": 0}
    qs = np.percentile(x, [25, 50, 75, 95])
    return {"n": int(len(x)), "mean": round(float(np.mean(x)), 5),
            "p25": round(float(qs[0]), 5), "p50": round(float(qs[1]), 5),
            "p75": round(float(qs[2]), 5), "p95": round(float(qs[3]), 5)}


def load_window_labels(market: str) -> pd.DataFrame:
    """Vol tercile + category per window, from our audited module output."""
    p = (HERE.parent / "market_categorisation" / "outputs"
         / f"windows_categorised_{market}.csv")
    df = pd.read_csv(p, usecols=["window_ts", "vol_tercile", "category"])
    return df.set_index("window_ts")


# ---------------------------------------------------------------------------
# Part 1 — spreads (both markets, both legs), on the analytical tape stream
# ---------------------------------------------------------------------------

def spread_section(root: Path) -> dict:
    cols = ["market", "window_ts", "etype", "ts_unix", "mins_left",
            "up_bid", "up_ask", "dn_bid", "dn_ask"]
    df = pd.read_csv(root / TAPE, usecols=cols)
    book = df[df.etype == "BOOK"].copy()
    book["ts"] = book.ts_unix.astype(np.int64)
    book["window_ts"] = book.window_ts.astype(np.int64)
    book = book.drop_duplicates(subset=["market", "window_ts", "ts"], keep="last")
    dur = book.market.map(DURATION)
    book = book[(book.ts >= book.window_ts) & (book.ts <= book.window_ts + dur)]

    out = {}
    for mkt, b in book.groupby("market"):
        labels = load_window_labels(mkt)
        sec: dict = {"analytical_snapshots": int(len(b))}
        for leg in ("up", "dn"):
            bid, ask = b[f"{leg}_bid"], b[f"{leg}_ask"]
            valid = bid.notna() & ask.notna() & (bid > 0) & (ask < 1) & (bid <= ask)
            v = b[valid].copy()
            # exact integer thousandths
            sp = np.rint((v[f"{leg}_ask"] - v[f"{leg}_bid"]) * 1000).astype(np.int64)
            leg_out: dict = {
                "valid_rows": int(len(v)),
                "overall": dist(sp / 1000),
                "share_spread_eq_0.001": round(float((sp == 1).mean()), 4),
                "share_spread_eq_0.010": round(float((sp == 10).mean()), 4),
                "share_spread_le_0.010": round(float((sp <= 10).mean()), 4),
                "share_spread_gt_0.020": round(float((sp > 20).mean()), 4),
            }
            # by time-to-resolution (ruled quintiles; out-of-range refused)
            tb = ttr_bucket(v.mins_left.to_numpy(), mkt)
            leg_out["ttr_out_of_range_refused"] = int((tb == -1).sum())
            leg_out["median_by_ttr"] = {
                TTR_LABELS[mkt][i]: round(float(np.median(sp[tb == i]) / 1000), 4)
                for i in range(5) if (tb == i).any()}
            # by probability band (mid of THIS leg, ruled partition)
            mid = ((v[f"{leg}_bid"] + v[f"{leg}_ask"]) / 2).to_numpy()
            pb = cat.prob_band(mid)
            leg_out["median_by_prob"] = {
                PROB_LABELS[i]: round(float(np.median(sp[pb == i]) / 1000), 4)
                for i in range(5) if (pb == i).any()}
            # by vol tercile and by window category (audited labels)
            lab = labels.reindex(v.window_ts)
            for col, key in (("vol_tercile", "median_by_vol_tercile"),
                             ("category", "median_by_category")):
                vals = lab[col].to_numpy()
                leg_out[key] = {
                    str(g): round(float(np.median(sp[vals == g]) / 1000), 4)
                    for g in pd.unique(vals) if isinstance(g, str) and g}
            # equal-window secondary basis: per-window median, then quantiles
            pw = pd.Series(sp / 1000).groupby(v.window_ts.to_numpy()).median()
            leg_out["per_window_median_spread"] = dist(pw.to_numpy())
            sec[f"{leg}_leg"] = leg_out
        out[mkt] = sec
    return out


# ---------------------------------------------------------------------------
# Part 2 — m15 depth ladders (m5 has no depth data anywhere: documented gap)
# ---------------------------------------------------------------------------

def parse_ladder(raw: str, side: str, best_milli: int):
    """Audited F3 validation. Returns list of (price_milli, size) or None."""
    try:
        lv = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(lv, list) or not lv:
        return None
    out = []
    prev = None
    for item in lv:
        if not (isinstance(item, list) and len(item) == 2):
            return None
        p, s = item
        pm = int(round(p * 1000))
        if not (0 < pm < 1000) or abs(p * 1000 - pm) > 1e-6 or not s or s <= 0:
            return None
        if prev is not None:
            if side == "bid" and pm >= prev:
                return None
            if side == "ask" and pm <= prev:
                return None
        prev = pm
        out.append((pm, float(s)))
    if out[0][0] != best_milli:      # first level must equal top-of-book
        return None
    return out


def depth_section(root: Path) -> dict:
    cols = ["timestamp", "m15_window_ts", "m15_mins_left",
            "m15_up_bid", "m15_up_ask", "m15_down_bid", "m15_down_ask",
            "m15_up_depth_bids", "m15_up_depth_asks"]
    df = pd.read_csv(root / M15_BOOK, usecols=cols)
    df = df[df.m15_window_ts.notna()].copy()
    df["window_ts"] = df.m15_window_ts.astype(np.int64)
    df["sec"] = df.timestamp.astype(float).astype(np.int64)
    df = df.drop_duplicates(subset=["window_ts", "sec"], keep="last")
    df = df[(df.sec >= df.window_ts) & (df.sec <= df.window_ts + 900)]

    valid_top = (df.m15_up_bid.notna() & df.m15_up_ask.notna()
                 & (df.m15_up_bid > 0) & (df.m15_up_ask < 1)
                 & (df.m15_up_bid <= df.m15_up_ask))
    df = df[valid_top]

    counts = Counter()
    rows = []
    for r in df.itertuples(index=False):
        bb = int(round(r.m15_up_bid * 1000))
        ba = int(round(r.m15_up_ask * 1000))
        rec = {"window_ts": r.window_ts, "mins_left": r.m15_mins_left,
               "mid_milli": (bb + ba) / 2}
        ok = 0
        for side, raw, best in (("bid", r.m15_up_depth_bids, bb),
                                ("ask", r.m15_up_depth_asks, ba)):
            if not isinstance(raw, str) or not raw:
                counts[f"{side}_ladder_missing"] += 1
                continue
            lad = parse_ladder(raw, side, best)
            if lad is None:
                counts[f"{side}_ladder_invalid"] += 1
                continue
            ok += 1
            rec[f"{side}_best_size"] = lad[0][1]
            for d in BANDS_MILLI:
                rec[f"{side}_within_{d}"] = sum(
                    s for pm, s in lad if abs(pm - lad[0][0]) <= d)
        if ok == 2:
            counts["rows_both_ladders_valid"] += 1
            rows.append(rec)
        else:
            counts["rows_dropped"] += 1
    d = pd.DataFrame(rows)

    sec: dict = {
        "analytical_rows_valid_top": int(len(df)),
        "ladder_validation": dict(counts),
        "note": "UP leg only; m5 depth does not exist in any input (gap). "
                "Sizes are captured-ladder totals; producer completeness "
                "is not established.",
    }
    if len(d):
        sec["best_bid_size"] = dist(d.bid_best_size.to_numpy())
        sec["best_ask_size"] = dist(d.ask_best_size.to_numpy())
        for band in BANDS_MILLI:
            sec[f"total_within_0.0{band // 10}"] = dist(
                (d[f"bid_within_{band}"] + d[f"ask_within_{band}"]).to_numpy())
        imb = ((d.bid_best_size - d.ask_best_size)
               / (d.bid_best_size + d.ask_best_size)).to_numpy()
        sec["imbalance_at_best"] = dist(imb)

        tb = ttr_bucket(d.mins_left.to_numpy(), "m15")
        depth10 = (d.bid_within_10 + d.ask_within_10).to_numpy()
        sec["median_depth_within_0.01_by_ttr"] = {
            TTR_LABELS["m15"][i]: round(float(np.median(depth10[tb == i])), 1)
            for i in range(5) if (tb == i).any()}
        pb = cat.prob_band(d.mid_milli.to_numpy() / 1000)
        sec["median_depth_within_0.01_by_prob"] = {
            PROB_LABELS[i]: round(float(np.median(depth10[pb == i])), 1)
            for i in range(5) if (pb == i).any()}
        sec["median_best_sizes_by_prob"] = {
            PROB_LABELS[i]: {
                "bid": round(float(np.median(d.bid_best_size.to_numpy()[pb == i])), 1),
                "ask": round(float(np.median(d.ask_best_size.to_numpy()[pb == i])), 1)}
            for i in range(5) if (pb == i).any()}
    return {"m15": sec}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    root = Path(args.root)

    out_dir = HERE / "outputs"
    out_dir.mkdir(exist_ok=True)

    spreads = spread_section(root)
    with open(out_dir / "spread_summary.json", "w", encoding="utf-8") as fh:
        json.dump(spreads, fh, indent=2)
    print(json.dumps(spreads, indent=2))

    depth = depth_section(root)
    with open(out_dir / "depth_summary.json", "w", encoding="utf-8") as fh:
        json.dump(depth, fh, indent=2)
    print(json.dumps(depth, indent=2))
    print("\nwrote", out_dir / "spread_summary.json", "and depth_summary.json")


if __name__ == "__main__":
    main()
