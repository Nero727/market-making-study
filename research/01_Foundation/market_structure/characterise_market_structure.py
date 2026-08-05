"""Surface-level market-structure characterisation of the BTC up/down markets.

Revision 3 — applies the QMS #11 findings (exact integer-grid parity;
executable pair sums alongside quote-centre parity; segmented-sample session
facts instead of a 24/7 implication; fee semantics dropped per the operator
attestation 2026-08-05; raw fills labeled as file composition including the
phantom TAKER-SELL artifact rows) and the QMS #12 findings (the fill-price
grid distribution is additionally computed on the phantom-excluded
analytical population, which carries the execution claim; the raw
distribution is retained only as labeled export composition). Behavioral
populations live in participants_summary.json.

Usage:
    python characterise_market_structure.py --root <POLYBOT_ROOT>
Outputs: outputs/structure_summary.json (+ printed summary)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

TAPE = "data/overlap_data_complete/event_tape_full.csv.gz"
FILLS = {"m15": "data/dune_0x8dxd_15min_backfill.csv",
         "m5": "data/dune_0x8dxd_5min_fills.csv"}
DURATION = {"m5": 300, "m15": 900}


def leg_frame(book: pd.DataFrame, leg: str) -> pd.Series:
    """Validity of one leg under the usual rule 0 < bid <= ask < 1."""
    bid, ask = book[f"{leg}_bid"], book[f"{leg}_ask"]
    return bid.notna() & ask.notna() & (bid > 0) & (ask < 1) & (bid <= ask)


def tape_section(root: Path) -> dict:
    cols = ["market", "window_ts", "etype", "ts_unix",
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
        up_valid = leg_frame(b, "up")
        dn_valid = leg_frame(b, "dn")
        both = up_valid & dn_valid
        bb = b[both]

        # --- parity in EXACT integer grid units (QMS #11 finding 3) --------
        # All prices sit on the 0.001 grid, so 1000*(sum of the four prices)
        # rounds to an exact integer s. parity = (up_mid + dn_mid) - 1
        # = (s - 2000)/2000; |parity| <= 0.001 iff |s - 2000| <= 2, and
        # |parity| <= 0.01 iff |s - 2000| <= 20. Integer comparisons only.
        s = np.rint((bb.up_bid + bb.up_ask + bb.dn_bid + bb.dn_ask) * 1000
                    ).astype(np.int64)
        d = np.abs(s - 2000)
        parity = (s - 2000) / 2000.0

        # --- executable pair sums (QMS #11 finding 4): what you would PAY
        # to buy both legs at ask, or RECEIVE selling both at bid -----------
        ask_sum = np.rint((bb.up_ask + bb.dn_ask) * 1000).astype(np.int64) / 1000.0
        bid_sum = np.rint((bb.up_bid + bb.dn_bid) * 1000).astype(np.int64) / 1000.0

        # --- session: segmented-sample facts (QMS #11 finding 2) -----------
        wts = np.sort(b.window_ts.unique())
        nominal_span = (int(wts[-1]) - int(wts[0])) // DURATION[mkt] + 1
        max_gap_h = float(np.max(np.diff(wts)) - DURATION[mkt]) / 3600 if len(wts) > 1 else 0.0
        dates = pd.to_datetime(wts, unit="s", utc=True)
        hours = pd.to_datetime(b.ts, unit="s", utc=True).dt.hour
        hour_counts = hours.value_counts().sort_index()

        up_spread = (b.up_ask - b.up_bid)[up_valid]
        dn_spread = (b.dn_ask - b.dn_bid)[dn_valid]

        out[mkt] = {
            "snapshots": int(len(b)),
            "up_leg_valid_share": round(float(up_valid.mean()), 4),
            "dn_leg_valid_share": round(float(dn_valid.mean()), 4),
            "both_legs_valid_share": round(float(both.mean()), 4),
            "median_spread_up": float(up_spread.median()),
            "median_spread_dn": float(dn_spread.median()),
            "parity_quote_centre": {   # up_mid + dn_mid - 1, exact grid units
                "n": int(both.sum()),
                "median": float(np.median(parity)),
                "mean_abs": float(np.mean(np.abs(parity))),
                "p95_abs": float(np.percentile(np.abs(parity), 95)),
                "share_abs_le_0.001": round(float((d <= 2).mean()), 4),
                "share_abs_le_0.01": round(float((d <= 20).mean()), 4),
            },
            "executable_pair_sums": {   # NOT arbitrage evidence: top-of-book only,
                "median_ask_sum": float(np.median(ask_sum)),   # no depth/fees/latency
                "median_bid_sum": float(np.median(bid_sum)),
            },
            "session_sample": {   # segmented capture - NOT evidence of 24/7 hours
                "windows_observed": int(len(wts)),
                "nominal_windows_in_span": int(nominal_span),
                "window_coverage_of_span": round(len(wts) / nominal_span, 4),
                "distinct_utc_dates": int(len(np.unique(dates.date))),
                "max_gap_hours": round(max_gap_h, 1),
                "utc_hour_bins_with_activity": int((hour_counts > 0).sum()),
                "min_hour_bin_share": round(float(hour_counts.min() / len(b)), 4),
                "max_hour_bin_share": round(float(hour_counts.max() / len(b)), 4),
            },
        }
    return out


def fills_section(root: Path) -> dict:
    """RAW file composition, target-wallet scope. Includes the phantom
    TAKER-SELL artifact rows (counted); behavioral statistics live in
    participants_summary.json on the DATA_MAP-conforming population."""
    out = {}
    for mkt, rel in FILLS.items():
        roles, sides = Counter(), Counter()
        n = phantom = 0
        grid_raw = Counter()          # raw export composition incl. phantoms
        grid_analytical = Counter()   # DATA_MAP population: execution evidence
        with open(root / rel, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                n += 1
                roles[row["role"]] += 1
                sides[row["side"]] += 1
                is_phantom = row["side"] == "SELL" and row["role"] == "TAKER"
                phantom += is_phantom
                r = Fraction(Decimal(row["usdc_amount"])) / Fraction(Decimal(row["shares"]))
                if (r * 100).denominator == 1:
                    key = "0.01"
                elif (r * 1000).denominator == 1:
                    key = "0.001"
                else:
                    key = "finer_than_0.001"
                grid_raw[key] += 1
                if not is_phantom:
                    grid_analytical[key] += 1
        n_analytical = n - phantom
        out[mkt] = {
            "raw_rows": n,
            "raw_roles": dict(roles),
            "raw_sides": dict(sides),
            "phantom_taker_sell_rows": phantom,
            "analytical_rows": n_analytical,
            "exact_price_grid_analytical": dict(grid_analytical),
            "analytical_share_on_0.01_grid": round(
                grid_analytical["0.01"] / n_analytical, 4),
            "exact_price_grid_raw_export_composition_only": dict(grid_raw),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    root = Path(args.root)

    report = {
        "generated_from": [TAPE, FILLS["m15"], FILLS["m5"]],
        "book_venue_wide": tape_section(root),
        "fills_raw_composition_target_wallet_only": fills_section(root),
    }

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / "structure_summary.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    print("\nwrote", out_dir / "structure_summary.json")


if __name__ == "__main__":
    main()
