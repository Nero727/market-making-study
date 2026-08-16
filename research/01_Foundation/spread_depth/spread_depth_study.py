"""Spread & depth study — task 5, the first factsheet implementation slice.

Revision 3 — applies the six QMS #24 findings (probability states gated on
a valid UP leg with exclusions counted; depth top-of-book refusals counted
before exclusion; both bases and denominators on every grouped statistic)
on top of the eleven QMS #23 findings: the CONTROLLING v0.7
seven-band probability partition (UP-leg mid for BOTH legs' segmentation);
the contract's equal-window mixture with weighted-Hazen quantiles as the
primary basis (pooled secondary; window and observation counts on every
grouped result); exact Decimal price/ladder validation that REFUSES (and
counts) malformed, non-finite, and off-grid values instead of crashing or
passing them; side-independent ladder retention with explicit per-side
top-mismatch counts; label-join and TTR reconciliation gates; wide-window
counts and an off-cent quote-grid diagnostic emitted so the report can say
only what is measured.

Questions (Harris chs. 13-14): how the quoted spread distributes and moves
with time-to-resolution, probability, volatility regime, and window
category; what the m15 UP-leg depth ladders hold; imbalance at the touch.

Scope: snapshot-based (~1 s); March 2-22 segmented sample; depth ladders
exist in no authoritative factsheet input for m5; no venue tick claim.

Usage:
    python spread_depth_study.py --root <POLYBOT_ROOT>
Outputs: outputs/spread_summary.json, outputs/depth_summary.json
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent

TAPE = "data/overlap_data_complete/event_tape_full.csv.gz"
M15_BOOK = "data/overlap_data/m15_book_overlap.csv.gz"
DURATION = {"m5": 300, "m15": 900}

# The CONTROLLING v0.7 probability partition (seven bands, [a,b) with the
# top band closed): probability is ALWAYS the UP-leg mid.
PROB7_LABELS = ["p00_05", "p05_20", "p20_40", "p40_60",
                "p60_80", "p80_95", "p95_100"]

TTR_EDGES = {"m5": [4, 3, 2, 1], "m15": [12, 9, 6, 3]}
TTR_LABELS = {"m5": ["4_5", "3_4", "2_3", "1_2", "0_1"],
              "m15": ["12_15", "9_12", "6_9", "3_6", "0_3"]}
BANDS_MILLI = [10, 30, 50]
CATEGORY_VOCAB = {"WHIPSAW", "EARLY_DECIDED", "LATE_DECIDED",
                  "CONTESTED", "THIN_DATA"}
TERCILE_VOCAB = {"low", "mid", "high", ""}


def prob_band7(up_mid: np.ndarray) -> np.ndarray:
    """v0.7 contract bands on the UP-leg mid; index 0..6."""
    m = np.asarray(up_mid, dtype=float)
    return np.select([m < 0.05, m < 0.20, m < 0.40, m < 0.60,
                      m < 0.80, m < 0.95], [0, 1, 2, 3, 4, 5], default=6)


def ttr_bucket(mins_left: np.ndarray, market: str) -> np.ndarray:
    """Ruled quintiles; index 0..4, or -1 for out-of-range (refused)."""
    e = TTR_EDGES[market]
    m = np.asarray(mins_left, dtype=float)
    out = np.select([m > e[0], m > e[1], m > e[2], m > e[3], m >= 0],
                    [0, 1, 2, 3, 4], default=-1)
    out[m > DURATION[market] / 60] = -1
    return out


# ---------------------------------------------------------------------------
# Exact price parsing (D5-style): a price string must parse as a finite
# Decimal in [0, 1] on the 0.001 grid. Returns integer thousandths or None.
# ---------------------------------------------------------------------------

def price_milli(value) -> int | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    if not d.is_finite() or d < 0 or d > 1:
        return None
    m = d * 1000
    if m != int(m):
        return None
    return int(m)


def parse_price_column(series: pd.Series) -> np.ndarray:
    """Exact per-unique-string parse. Returns a pure-Python object array of
    int-or-None, built WITHOUT pandas inference: Series.map would coerce
    ints+None to float64 (None becoming NaN), defeating integer checks."""
    cache = {v: price_milli(v) for v in series.dropna().unique()}
    return np.array([cache.get(v) if isinstance(v, str) else None
                     for v in series.tolist()], dtype=object)


# ---------------------------------------------------------------------------
# The contract's statistics bases (v0.7 D8): PRIMARY = equal-weight mixture
# of window empirical distributions (observation weight 1/(W*n_w)) with
# weighted-Hazen quantiles; POOLED = unweighted, labeled secondary.
# ---------------------------------------------------------------------------

QS = [25, 50, 75, 95]


def hazen_weighted_quantiles(x: np.ndarray, w: np.ndarray, qs=QS) -> list[float]:
    order = np.argsort(x, kind="mergesort")
    xs, ws = x[order], w[order]
    u = ws / ws.sum()
    pos = np.cumsum(u) - u / 2
    return [float(np.interp(q / 100, pos, xs)) for q in qs]


def summarize(x: np.ndarray, window_ids: np.ndarray, full: bool = True) -> dict:
    """Primary (equal-window mixture) + pooled stats with both counts."""
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return {"n_windows": 0, "n_observations": 0}
    _, inv, counts = np.unique(window_ids, return_inverse=True,
                               return_counts=True)
    w = 1.0 / (len(counts) * counts[inv])
    out = {"n_windows": int(len(counts)), "n_observations": int(len(x))}
    pq = hazen_weighted_quantiles(x, w)
    oq = np.percentile(x, QS)
    if full:
        out["primary"] = {"mean": round(float(np.sum(x * w)), 5),
                          **{f"p{q}": round(v, 5) for q, v in zip(QS, pq)}}
        out["pooled"] = {"mean": round(float(np.mean(x)), 5),
                         **{f"p{q}": round(float(v), 5) for q, v in zip(QS, oq)}}
    else:
        out["primary_p50"] = round(pq[1], 5)
        out["pooled_p50"] = round(float(oq[1]), 5)
    return out


def share_stat(mask, window_ids) -> dict:
    """A share on both contract bases with both denominators: pooled mean of
    the indicator, and the equal-window mixture mean (weight 1/(W*n_w))."""
    m = np.asarray(mask, dtype=float)
    if len(m) == 0:
        return {"n_windows": 0, "n_observations": 0}
    _, inv, counts = np.unique(window_ids, return_inverse=True,
                               return_counts=True)
    w = 1.0 / (len(counts) * counts[inv])
    return {"n_windows": int(len(counts)), "n_observations": int(len(m)),
            "pooled": round(float(m.mean()), 4),
            "primary": round(float(np.sum(m * w)), 4)}


def load_window_labels(market: str) -> pd.DataFrame:
    p = (HERE.parent / "market_categorisation" / "outputs"
         / f"windows_categorised_{market}.csv")
    df = pd.read_csv(p, usecols=["window_ts", "vol_tercile", "category"])
    if df.window_ts.duplicated().any():
        raise SystemExit("label file has duplicate window_ts — refusing")
    bad_cat = set(df.category.dropna()) - CATEGORY_VOCAB
    bad_ter = set(df.vol_tercile.fillna("")) - TERCILE_VOCAB
    if bad_cat or bad_ter:
        raise SystemExit(f"label vocabulary violation: {bad_cat | bad_ter}")
    return df.set_index("window_ts")


# ---------------------------------------------------------------------------
# Part 1 — spreads, on the analytical tape stream, exact-grid arithmetic
# ---------------------------------------------------------------------------

def spread_section(root: Path) -> dict:
    cols = ["market", "window_ts", "etype", "ts_unix", "mins_left",
            "up_bid", "up_ask", "dn_bid", "dn_ask"]
    df = pd.read_csv(root / TAPE, usecols=cols,
                     dtype={c: str for c in ("up_bid", "up_ask",
                                             "dn_bid", "dn_ask")})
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

        # Parse prices LOCALLY per market slice — parsed arrays are never
        # stored back into the DataFrame, because pandas coerces an
        # object column of ints+None into float64 (ints become floats,
        # None becomes NaN), silently defeating integer presence checks.
        bidv_d, askv_d, valid, refuse = {}, {}, {}, {}
        for leg in ("up", "dn"):
            bid = parse_price_column(b[f"{leg}_bid"])
            ask = parse_price_column(b[f"{leg}_ask"])
            present = np.array([isinstance(x, (int, np.integer)) for x in bid]) \
                & np.array([isinstance(x, (int, np.integer)) for x in ask])
            raw_present = b[f"{leg}_bid"].notna().to_numpy() \
                & b[f"{leg}_ask"].notna().to_numpy()
            bidv = np.where(present, bid, -1).astype(np.int64)
            askv = np.where(present, ask, -1).astype(np.int64)
            ok = present & (bidv > 0) & (askv < 1000) & (bidv <= askv)
            bidv_d[leg], askv_d[leg], valid[leg] = bidv, askv, ok
            refuse[leg] = {
                "missing": int((~raw_present).sum()),
                "integrity_refused": int((raw_present & ~present).sum()),
                "boundary_or_crossed": int((present & ~ok).sum()),
            }

        # UP-leg mid drives probability bands for BOTH legs (contract rule)
        up_mid = np.where(valid["up"],
                          (bidv_d["up"] + askv_d["up"]) / 2000.0, np.nan)

        # off-cent quote-grid diagnostic: among rows where the leg is valid,
        # is bid or ask off the 0.01 grid? plus an any-valid-leg variant.
        offcent = {}
        for leg in ("up", "dn"):
            bidv = np.where(valid[leg], bidv_d[leg], 0)
            askv = np.where(valid[leg], askv_d[leg], 0)
            offcent[leg] = (bidv % 10 != 0) | (askv % 10 != 0)
        any_valid = valid["up"] | valid["dn"]
        off_any = ((offcent["up"] & valid["up"]) | (offcent["dn"] & valid["dn"]))
        all_wids = b.window_ts.to_numpy()
        sec["offcent_quote_share"] = {
            "up_leg_valid_rows": share_stat(offcent["up"][valid["up"]],
                                            all_wids[valid["up"]]),
            "dn_leg_valid_rows": share_stat(offcent["dn"][valid["dn"]],
                                            all_wids[valid["dn"]]),
            "any_valid_leg_rows": share_stat(off_any[any_valid],
                                             all_wids[any_valid]),
            "definition": "share of rows whose (valid) leg has bid or ask "
                          "off the 0.01 grid; 'any' pools both legs over "
                          "rows with at least one valid leg",
        }

        for leg in ("up", "dn"):
            ok = valid[leg]
            if not ok.any():
                sec[f"{leg}_leg"] = {"valid_rows": 0, "refusals": refuse[leg]}
                continue
            v = b[ok]
            sp = (askv_d[leg] - bidv_d[leg])[ok]
            wids = v.window_ts.to_numpy()
            leg_out: dict = {
                "valid_rows": int(ok.sum()),
                "refusals": refuse[leg],
                "overall": summarize(sp / 1000, wids),
                "share_spread_eq_0.001": share_stat(sp == 1, wids),
                "share_spread_eq_0.010": share_stat(sp == 10, wids),
                "share_spread_le_0.010": share_stat(sp <= 10, wids),
                "share_spread_gt_0.020": share_stat(sp > 20, wids),
                "share_semantics": "snapshot shares (no duration weighting); "
                                   "pooled + equal-window primary",
            }
            tb = ttr_bucket(v.mins_left.to_numpy(), mkt)
            leg_out["ttr_out_of_range_refused"] = int((tb == -1).sum())
            leg_out["by_ttr"] = {
                TTR_LABELS[mkt][i]: summarize(sp[tb == i] / 1000,
                                              wids[tb == i], full=False)
                for i in range(5) if (tb == i).any()}
            # a probability STATE exists only when the UP leg is valid —
            # rows of this leg without one are EXCLUDED and counted, never
            # defaulted into a band (QMS #24 finding 1)
            up_ok = valid["up"][ok]
            leg_out["prob_state_excluded"] = {
                "rows_up_invalid": int((~up_ok).sum()),
                "windows": int(len(np.unique(wids[~up_ok])))
                if (~up_ok).any() else 0}
            pb = prob_band7(up_mid[ok])
            leg_out["by_prob_upmid"] = {
                PROB7_LABELS[i]: summarize(sp[up_ok & (pb == i)] / 1000,
                                           wids[up_ok & (pb == i)], full=False)
                for i in range(7) if (up_ok & (pb == i)).any()}
            lab = labels.reindex(v.window_ts)
            leg_out["label_join"] = {
                "windows_without_label": int(
                    lab.category.isna().groupby(v.window_ts.to_numpy()).first().sum())}
            for col, key in (("vol_tercile", "by_vol_tercile"),
                             ("category", "by_category")):
                vals = lab[col].to_numpy()
                leg_out[key] = {
                    str(g): summarize(sp[vals == g] / 1000,
                                      wids[vals == g], full=False)
                    for g in pd.unique(vals) if isinstance(g, str) and g}
            # auxiliary (NOT the contract's equal-window basis): per-window
            # median spreads, plus wide-window counts
            pw = pd.Series(sp).groupby(wids).median() / 1000
            leg_out["per_window_median_spread_auxiliary"] = {
                "n_windows": int(len(pw)),
                # one median per window, so both denominators coincide:
                "n_observations": int(len(pw)),
                **{f"p{q}": round(float(np.percentile(pw, q)), 5) for q in QS},
                "windows_with_median_gt_0.010": int((pw > 0.010).sum()),
                "max_window_median": round(float(pw.max()), 5),
            }
            sec[f"{leg}_leg"] = leg_out

        # -------------------------------------------------------------------
        # QMS #48 ruling — m15-ONLY extension: the off-cent-quote and
        # $0.001-spread indicators conditioned on the seven contract bands,
        # plus the reverse conditional (share of positive observations in
        # the two EXTREME UP-MID PRICE STATES, p00_05 and p95_100 — price
        # extremity, NOT a window decision status). Population = UP-leg
        # valid rows, identical to offcent_quote_share.up_leg_valid_rows
        # and up_leg.share_spread_eq_0.001. No new m5 conditional results.
        # -------------------------------------------------------------------
        if mkt == "m15":
            ok = valid["up"]
            wids_ok = all_wids[ok]
            pb_ok = prob_band7(up_mid[ok])
            off_ok = offcent["up"][ok]
            sp1_ok = (askv_d["up"] - bidv_d["up"])[ok] == 1
            bands_out = {}
            for i, lab_ in enumerate(PROB7_LABELS):
                in_b = pb_ok == i
                entry = {"n_windows": int(len(np.unique(wids_ok[in_b]))),
                         "n_observations": int(in_b.sum())}
                for key, mask in (("offcent", off_ok),
                                  ("spread_eq_0.001", sp1_ok)):
                    st = share_stat(mask[in_b], wids_ok[in_b])
                    entry[key] = {"count": int((mask & in_b).sum()),
                                  "pooled": st.get("pooled"),
                                  "primary": st.get("primary")}
                bands_out[lab_] = entry
            extreme = (pb_ok == 0) | (pb_ok == 6)

            def reverse_conditional(mask):
                """Pooled = positives-in-extreme / positives-total; primary =
                equal-weight mean of the per-window tail share over windows
                with >=1 positive observation (contract convention on the
                positive-event subset, QMS #48)."""
                if not mask.any():
                    return {"positives_total": 0,
                            "positives_in_extreme_bands": 0,
                            "windows_with_positive": 0}
                per_w = (pd.Series(extreme[mask].astype(float))
                         .groupby(wids_ok[mask]).mean())
                return {"positives_total": int(mask.sum()),
                        "positives_in_extreme_bands": int((mask & extreme).sum()),
                        "windows_with_positive": int(len(per_w)),
                        "pooled": round(float((mask & extreme).sum()
                                              / mask.sum()), 4),
                        "primary": round(float(per_w.mean()), 4)}

            # reconciliation gates (QMS #48): refuse rather than emit an
            # inconsistent conditional
            if sum(e["n_observations"] for e in bands_out.values()) != int(ok.sum()):
                raise SystemExit("offcent-by-band: band populations do not "
                                 "partition the UP-valid rows — refusing")
            up_bands = sec.get("up_leg", {}).get("by_prob_upmid", {})
            for lab_ in PROB7_LABELS:
                expected = up_bands.get(lab_, {}).get("n_observations", 0)
                if bands_out[lab_]["n_observations"] != expected:
                    raise SystemExit(
                        f"offcent-by-band: {lab_} population "
                        f"{bands_out[lab_]['n_observations']} != existing "
                        f"by_prob_upmid population {expected} — refusing")
            for key, mask in (("offcent", off_ok), ("spread_eq_0.001", sp1_ok)):
                if sum(bands_out[l][key]["count"] for l in PROB7_LABELS) \
                        != int(mask.sum()):
                    raise SystemExit(f"offcent-by-band: {key} band counts do "
                                     "not sum to the overall count — refusing")
            agg_off = sec["offcent_quote_share"]["up_leg_valid_rows"]
            agg_sp1 = sec.get("up_leg", {}).get("share_spread_eq_0.001", {})
            if ok.any() and (
                    round(float(off_ok.mean()), 4) != agg_off.get("pooled")
                    or round(float(sp1_ok.mean()), 4) != agg_sp1.get("pooled")):
                raise SystemExit("offcent-by-band: pooled totals do not "
                                 "reproduce the aggregate shares — refusing")
            sec["offcent_by_prob_upmid"] = {
                "population": "UP-leg valid rows; bands on the UP-leg mid "
                              "(contract rule); m15 only (QMS #48 ruling). "
                              "Extreme bands are extreme UP-mid price "
                              "states, not window decision statuses.",
                "bands": bands_out,
                "reverse_conditional_extreme_bands": {
                    "definition": "share of positive observations lying in "
                                  "p00_05 or p95_100. pooled = "
                                  "positives-in-extreme / positives-total; "
                                  "primary = equal-weight mean of the "
                                  "per-window tail share over windows with "
                                  ">=1 positive observation",
                    "offcent": reverse_conditional(off_ok),
                    "spread_eq_0.001": reverse_conditional(sp1_ok),
                },
            }
        out[mkt] = sec
    return out


# ---------------------------------------------------------------------------
# Part 2 — m15 UP-leg depth ladders, exact Decimal validation,
# side-independent retention (QMS #23 findings 3-4)
# ---------------------------------------------------------------------------

def _refuse_const(_):
    raise ValueError("nonfinite JSON constant")


def parse_ladder(raw, side: str, best_milli: int):
    """Returns (status, levels) where status in
    {'ok','missing','invalid','top_mismatch'} and levels is a list of
    (price_milli:int, size:float) on 'ok'."""
    if not isinstance(raw, str) or not raw:
        return "missing", None
    try:
        lv = json.loads(raw, parse_float=Decimal, parse_constant=_refuse_const)
    except (json.JSONDecodeError, ValueError, TypeError):
        return "invalid", None
    if not isinstance(lv, list) or not lv:
        return "invalid", None
    out = []
    prev = None
    for item in lv:
        if not (isinstance(item, list) and len(item) == 2):
            return "invalid", None
        p, s = item
        if isinstance(p, int):
            p = Decimal(p)
        if isinstance(s, int):
            s = Decimal(s)
        if not isinstance(p, Decimal) or not isinstance(s, Decimal):
            return "invalid", None          # strings etc.: refused, not raised
        if not p.is_finite() or not s.is_finite() or s <= 0:
            return "invalid", None
        pm1000 = p * 1000
        if pm1000 != int(pm1000):
            return "invalid", None          # off the 0.001 grid: refused
        pm = int(pm1000)
        if not (0 < pm < 1000):
            return "invalid", None
        if prev is not None:
            if side == "bid" and pm >= prev:
                return "invalid", None
            if side == "ask" and pm <= prev:
                return "invalid", None
        prev = pm
        out.append((pm, float(s)))
    if out[0][0] != best_milli:
        return "top_mismatch", None
    return "ok", out


def depth_section(root: Path) -> dict:
    cols = ["timestamp", "m15_window_ts", "m15_mins_left",
            "m15_up_bid", "m15_up_ask",
            "m15_up_depth_bids", "m15_up_depth_asks"]
    df = pd.read_csv(root / M15_BOOK, usecols=cols,
                     dtype={"m15_up_bid": str, "m15_up_ask": str})
    df = df[df.m15_window_ts.notna()].copy()
    df["window_ts"] = df.m15_window_ts.astype(np.int64)
    df["sec"] = df.timestamp.astype(float).astype(np.int64)
    df = df.drop_duplicates(subset=["window_ts", "sec"], keep="last")
    df = df[(df.sec >= df.window_ts) & (df.sec <= df.window_ts + 900)]

    # top-of-book validity classes, counted BEFORE any filtering — refused
    # rows are never silently discarded (QMS #24 finding 2)
    bid_m = parse_price_column(df.m15_up_bid)
    ask_m = parse_price_column(df.m15_up_ask)
    raw_present = df.m15_up_bid.notna().to_numpy() \
        & df.m15_up_ask.notna().to_numpy()
    present = np.array([isinstance(x, (int, np.integer)) for x in bid_m]) \
        & np.array([isinstance(x, (int, np.integer)) for x in ask_m])
    bidv = np.where(present, bid_m, -1).astype(np.int64)
    askv = np.where(present, ask_m, -1).astype(np.int64)
    valid_top = present & (bidv > 0) & (askv < 1000) & (bidv <= askv)
    top_validity = {
        "source_rows_dedup_in_window": int(len(df)),
        "missing": int((~raw_present).sum()),
        "missing_windows": int(df.window_ts[~raw_present].nunique()),
        "integrity_refused": int((raw_present & ~present).sum()),
        "boundary_or_crossed": int((present & ~valid_top).sum()),
        "valid_top": int(valid_top.sum()),
    }
    df = df[valid_top].copy()
    df["bid_m"], df["ask_m"] = bidv[valid_top], askv[valid_top]

    counts = Counter()
    rows = []
    for r in df.itertuples(index=False):
        rec = {"window_ts": r.window_ts, "mins_left": r.m15_mins_left,
               "mid": (r.bid_m + r.ask_m) / 2000.0}
        for side, raw, best in (("bid", r.m15_up_depth_bids, r.bid_m),
                                ("ask", r.m15_up_depth_asks, r.ask_m)):
            status, lad = parse_ladder(raw, side, best)
            counts[f"{side}_{status}"] += 1
            if status == "ok":
                rec[f"{side}_best"] = lad[0][1]
                for d in BANDS_MILLI:
                    rec[f"{side}_within_{d}"] = sum(
                        s for pm, s in lad if abs(pm - lad[0][0]) <= d)
        rows.append(rec)
    d = pd.DataFrame(rows)
    bid_ok = d.get("bid_best", pd.Series(dtype=float)).notna()
    ask_ok = d.get("ask_best", pd.Series(dtype=float)).notna()
    both_ok = bid_ok & ask_ok

    # window-set reconciliation vs the audited categorisation roster: the
    # overlap file is NOT roster-gated, so its window population differs
    # from the tape's — disclosed, not silently pooled (QMS #23 finding 10)
    roster = set(load_window_labels("m15").index)
    depth_windows = set(int(w) for w in d.window_ts.unique())
    recon = {
        "depth_distinct_windows": len(depth_windows),
        "in_categorised_roster": len(depth_windows & roster),
        "not_in_roster": len(depth_windows - roster),
        "roster_windows_absent_here": len(roster - depth_windows),
    }

    sec: dict = {
        "top_of_book_validity": top_validity,
        "analytical_rows_valid_top": int(len(df)),
        "window_reconciliation_vs_categorised_roster": recon,
        "ladder_validation": {   # side-independent; top mismatch explicit
            "bid_valid": int(bid_ok.sum()), "ask_valid": int(ask_ok.sum()),
            "both_valid": int(both_ok.sum()),
            **{k: int(v) for k, v in sorted(counts.items())
               if not k.endswith("_ok")},
        },
        "note": "UP leg only (DOWN-leg ladders unparsed, follow-up). No "
                "authoritative factsheet input provides m5 depth ladders. "
                "Sizes are captured-ladder totals; producer completeness is "
                "not established. March 2-22 segmented sample.",
    }
    tb_all = ttr_bucket(d.mins_left.to_numpy(), "m15")
    sec["ttr_out_of_range_refused"] = int((tb_all == -1).sum())

    def side_stats(side, ok):
        dd = d[ok]
        wids = dd.window_ts.to_numpy()
        s = {"population": f"{side}-valid rows",
             f"best_{side}_size": summarize(dd[f"{side}_best"].to_numpy(), wids)}
        for band in BANDS_MILLI:
            s[f"{side}_within_0.0{band // 10}"] = summarize(
                dd[f"{side}_within_{band}"].to_numpy(), wids, full=False)
        return s

    sec["bid_side"] = side_stats("bid", bid_ok)
    sec["ask_side"] = side_stats("ask", ask_ok)

    bd = d[both_ok]
    wids = bd.window_ts.to_numpy()
    tot10 = (bd.bid_within_10 + bd.ask_within_10).to_numpy()
    sec["both_valid"] = {
        "population": "rows with both ladders valid",
        "total_within_0.01": summarize(tot10, wids),
        "total_within_0.05": summarize(
            (bd.bid_within_50 + bd.ask_within_50).to_numpy(), wids, full=False),
        "imbalance_at_best": summarize(
            ((bd.bid_best - bd.ask_best) / (bd.bid_best + bd.ask_best)
             ).to_numpy(), wids),
    }
    tb = ttr_bucket(bd.mins_left.to_numpy(), "m15")
    sec["both_valid"]["total_within_0.01_by_ttr"] = {
        TTR_LABELS["m15"][i]: summarize(tot10[tb == i], wids[tb == i], full=False)
        for i in range(5) if (tb == i).any()}
    pb = prob_band7(bd.mid.to_numpy())
    sec["both_valid"]["total_within_0.01_by_prob_upmid"] = {
        PROB7_LABELS[i]: summarize(tot10[pb == i], wids[pb == i], full=False)
        for i in range(7) if (pb == i).any()}
    sec["both_valid"]["best_sizes_by_prob_upmid"] = {
        PROB7_LABELS[i]: {
            "bid": summarize(bd.bid_best.to_numpy()[pb == i],
                             wids[pb == i], full=False),
            "ask": summarize(bd.ask_best.to_numpy()[pb == i],
                             wids[pb == i], full=False)}
        for i in range(7) if (pb == i).any()}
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
