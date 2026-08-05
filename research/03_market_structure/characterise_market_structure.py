"""Surface-level market-structure characterisation of the BTC up/down markets.

Harris-style institutional questions, answered from OUR data where the data
can answer them: does the book behave like a continuous two-sided limit-order
market; does trading run around the clock; what price increments do book and
fills actually use; how tightly does UP + DOWN price to $1 (the binary-pair
parity that mint/merge arbitrage should enforce); what do maker/taker roles
and fees look like in the recorded fills.

Scope caveats, deliberately repeated in the outputs:
- Book facts are venue-wide observations (the recorded book is the venue's).
- Fill facts are TARGET-WALLET fills only - they say nothing about
  venue-wide flow.
- Matching/priority rules cannot be verified from this data at all; those are
  documentary claims and live in the report, labeled as such.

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
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd

TAPE = "data/overlap_data_complete/event_tape_full.csv.gz"
FILLS = {"m15": "data/dune_0x8dxd_15min_backfill.csv",
         "m5": "data/dune_0x8dxd_5min_fills.csv"}
DURATION = {"m5": 300, "m15": 900}
PARITY_TOL = [Decimal("0.001"), Decimal("0.01")]   # |up_mid + dn_mid - 1| within


def leg_frame(book: pd.DataFrame, leg: str) -> tuple[pd.Series, pd.Series]:
    """Return (valid, mid) for one leg under the usual rule 0 < bid <= ask < 1."""
    bid, ask = book[f"{leg}_bid"], book[f"{leg}_ask"]
    valid = bid.notna() & ask.notna() & (bid > 0) & (ask < 1) & (bid <= ask)
    mid = np.where(valid, (bid + ask) / 2, np.nan)
    return valid, pd.Series(mid, index=book.index)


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
        up_valid, up_mid = leg_frame(b, "up")
        dn_valid, dn_mid = leg_frame(b, "dn")
        both = up_valid & dn_valid
        parity = (up_mid + dn_mid - 1)[both]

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
            "parity": {   # up_mid + dn_mid - 1 on both-legs-valid snapshots
                "n": int(both.sum()),
                "median": float(parity.median()),
                "mean_abs": float(parity.abs().mean()),
                "p95_abs": float(parity.abs().quantile(0.95)),
                **{f"share_abs_le_{t}": round(float((parity.abs() <= float(t)).mean()), 4)
                   for t in PARITY_TOL},
            },
            "around_the_clock": {   # continuous-session evidence
                "utc_hours_with_activity": int((hour_counts > 0).sum()),
                "min_hour_share": round(float(hour_counts.min() / len(b)), 4),
                "max_hour_share": round(float(hour_counts.max() / len(b)), 4),
            },
        }
    return out


def fills_section(root: Path) -> dict:
    """TARGET-WALLET fills only - never venue-wide flow."""
    out = {}
    for mkt, rel in FILLS.items():
        roles, sides = Counter(), Counter()
        n = fee_pos = 0
        fee_sum = Decimal(0)
        usdc_sum = Decimal(0)
        grid = Counter()   # finest grid the exact price ratio sits on
        with open(root / rel, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                n += 1
                roles[row["role"]] += 1
                sides[row["side"]] += 1
                fee = Decimal(row["fee_usdc"])
                fee_sum += fee
                usdc_sum += Decimal(row["usdc_amount"])
                if fee > 0:
                    fee_pos += 1
                # exact fill price = usdc/shares as a rational (no float noise)
                r = Fraction(Decimal(row["usdc_amount"])) / Fraction(Decimal(row["shares"]))
                if (r * 100).denominator == 1:
                    grid["0.01"] += 1
                elif (r * 1000).denominator == 1:
                    grid["0.001"] += 1
                else:
                    grid["finer_than_0.001"] += 1
        out[mkt] = {
            "n_fills_wallet_scope": n,
            "roles": dict(roles),
            "sides": dict(sides),
            "fills_with_positive_fee": fee_pos,
            "total_fee_usdc": str(fee_sum),
            "total_usdc": str(usdc_sum),
            "exact_price_grid": dict(grid),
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
        "fills_target_wallet_only": fills_section(root),
    }

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / "structure_summary.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    print("\nwrote", out_dir / "structure_summary.json")


if __name__ == "__main__":
    main()
