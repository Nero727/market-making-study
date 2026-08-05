"""Who trades in the BTC up/down markets? A wallet-relative participant check.

The fill files record, for every one of the target wallet's fills, the
COUNTERPARTY address and which side was maker vs taker. That gives a
participant sample with a known bias: we only see accounts that traded
*against this one very active wallet*. Within that limit we can measure:

- how many distinct counterparties exist and how concentrated they are;
- whether counterparties are recurring (many fills) or one-off;
- whether other participants act as MAKERS (when our wallet was the taker,
  the counterparty supplied the resting order) - direct evidence that
  liquidity provision by others exists;
- the per-fill fee-rate distribution (fee_usdc / usdc_amount), reported
  without interpreting what the fee field economically is.

Usage:
    python participants_check.py --root <POLYBOT_ROOT>
Outputs: outputs/participants_summary.json (+ printed summary)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter
from decimal import Decimal
from pathlib import Path

import numpy as np

FILLS = {"m15": "data/dune_0x8dxd_15min_backfill.csv",
         "m5": "data/dune_0x8dxd_5min_fills.csv"}
FILL_BUCKETS = [10_000, 1_000, 100, 10, 1]   # counterparty activity tiers


def market_section(path: Path) -> dict:
    fills_by_cp = Counter()          # counterparty -> fill count
    usdc_by_cp = Counter()           # counterparty -> usdc volume (float ok for shares-of-total)
    maker_cps, taker_cps = set(), set()
    usdc_when_cp_maker = Counter()   # volume where the COUNTERPARTY was the maker
    fee_rates = []
    n = 0
    total_usdc = Decimal(0)

    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n += 1
            cp = row["counterparty"]
            usdc = Decimal(row["usdc_amount"])
            total_usdc += usdc
            fills_by_cp[cp] += 1
            usdc_by_cp[cp] += float(usdc)
            fee_rates.append(float(Decimal(row["fee_usdc"]) / usdc))
            if row["role"] == "TAKER":       # our wallet took -> counterparty MADE
                maker_cps.add(cp)
                usdc_when_cp_maker[cp] += float(usdc)
            else:                            # our wallet made -> counterparty took
                taker_cps.add(cp)

    top = usdc_by_cp.most_common()
    tot = float(total_usdc)
    fr = np.array(fee_rates)
    tiers = {}
    prev = None
    for lo in FILL_BUCKETS:
        label = f">={lo}" if prev is None else f"{lo}-{prev - 1}"
        tiers[label] = sum(1 for c in fills_by_cp.values() if lo <= c < (prev or 10**12))
        prev = lo

    return {
        "n_fills_wallet_scope": n,
        "total_usdc": str(total_usdc),
        "distinct_counterparties": len(fills_by_cp),
        "volume_share_top": {
            k: round(sum(v for _, v in top[:k]) / tot, 4) for k in (1, 5, 10, 50)},
        "counterparty_fill_count_tiers": tiers,
        "counterparties_acting_as_maker": len(maker_cps),
        "counterparties_acting_as_taker": len(taker_cps),
        "counterparties_acting_as_both": len(maker_cps & taker_cps),
        "usdc_volume_where_counterparty_was_maker": round(sum(usdc_when_cp_maker.values()), 2),
        "top_counterparty_maker_volume_share": round(
            max(usdc_when_cp_maker.values()) / sum(usdc_when_cp_maker.values()), 4)
        if usdc_when_cp_maker else None,
        "per_fill_fee_rate": {   # fee_usdc / usdc_amount; NOT interpreted here
            "p25": round(float(np.percentile(fr, 25)), 4),
            "median": round(float(np.percentile(fr, 50)), 4),
            "p75": round(float(np.percentile(fr, 75)), 4),
            "share_zero": round(float((fr == 0).mean()), 4),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    root = Path(args.root)

    report = {"caveat": "wallet-relative sample: only accounts that traded "
                        "against the target wallet are visible",
              **{mkt: market_section(root / rel) for mkt, rel in FILLS.items()}}

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / "participants_summary.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    print("\nwrote", out_dir / "participants_summary.json")


if __name__ == "__main__":
    main()
