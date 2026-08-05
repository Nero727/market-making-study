"""Who trades in the BTC up/down markets? A wallet-relative participant check.

Revision 2 — applies QMS #11 finding 1: the analytical population follows the
canonical data contract (DATA_MAP rule 2). Target-wallet `role=TAKER` SELL
rows are a ~3x phantom tape artifact and are EXCLUDED from every behavioral
statistic; they are counted separately as a data diagnostic. The raw
`fee_usdc` field is not the venue fee (operator attestation 2026-08-05) and
is not summarised here at all.

Analytical population per market: every BUY row (any role) plus SELL rows
with role=MAKER. Within it:
- wallet-as-MAKER rows: the counterparty took liquidity;
- wallet-as-TAKER rows (BUY only, by construction): the counterparty MADE
  liquidity - the direct evidence of other liquidity providers.

Known bias, repeated in the output: we see only accounts that traded against
this one wallet; addresses are pseudonymous and are not identities.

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

FILLS = {"m15": "data/dune_0x8dxd_15min_backfill.csv",
         "m5": "data/dune_0x8dxd_5min_fills.csv"}
FILL_BUCKETS = [10_000, 1_000, 100, 10, 1]   # counterparty activity tiers


def market_section(path: Path) -> dict:
    fills_by_cp = Counter()
    usdc_by_cp = Counter()
    maker_cps, taker_cps = set(), set()
    usdc_when_cp_maker = Counter()
    n_raw = n_phantom = n = 0
    wallet_maker_rows = 0
    total_usdc = Decimal(0)

    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n_raw += 1
            if row["side"] == "SELL" and row["role"] == "TAKER":
                n_phantom += 1          # phantom artifact: excluded (DATA_MAP rule 2)
                continue
            n += 1
            cp = row["counterparty"]
            usdc = Decimal(row["usdc_amount"])
            total_usdc += usdc
            fills_by_cp[cp] += 1
            usdc_by_cp[cp] += float(usdc)
            if row["role"] == "TAKER":       # wallet took (BUY) -> counterparty MADE
                maker_cps.add(cp)
                usdc_when_cp_maker[cp] += float(usdc)
            else:                            # wallet made -> counterparty took
                wallet_maker_rows += 1
                taker_cps.add(cp)

    top = usdc_by_cp.most_common()
    tot = float(total_usdc)
    tiers = {}
    prev = None
    for lo in FILL_BUCKETS:
        label = f">={lo}" if prev is None else f"{lo}-{prev - 1}"
        tiers[label] = sum(1 for c in fills_by_cp.values() if lo <= c < (prev or 10**12))
        prev = lo
    cp_maker_vol = sum(usdc_when_cp_maker.values())

    return {
        "raw_rows_in_file": n_raw,
        "phantom_taker_sell_rows_excluded": n_phantom,
        "phantom_share_of_raw": round(n_phantom / n_raw, 4),
        "analytical_rows": n,
        "analytical_usdc": str(total_usdc),
        "wallet_maker_share_of_analytical": round(wallet_maker_rows / n, 4),
        "distinct_counterparties": len(fills_by_cp),
        "volume_share_top": {
            k: round(sum(v for _, v in top[:k]) / tot, 4) for k in (1, 5, 10, 50)},
        "counterparty_fill_count_tiers": tiers,
        "counterparty_addresses_acting_as_maker": len(maker_cps),
        "counterparty_addresses_acting_as_taker": len(taker_cps),
        "counterparty_addresses_acting_as_both": len(maker_cps & taker_cps),
        "usdc_volume_where_counterparty_was_maker": round(cp_maker_vol, 2),
        "cp_maker_volume_share_of_analytical": round(cp_maker_vol / tot, 4),
        "top_counterparty_maker_address_volume_share": round(
            max(usdc_when_cp_maker.values()) / cp_maker_vol, 4)
        if usdc_when_cp_maker else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    root = Path(args.root)

    report = {"caveats": [
        "wallet-relative sample: only accounts that traded against the "
        "target wallet are visible",
        "addresses are pseudonymous, not identities",
        "phantom role=TAKER SELL rows excluded per DATA_MAP rule 2",
    ], **{mkt: market_section(root / rel) for mkt, rel in FILLS.items()}}

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / "participants_summary.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    print("\nwrote", out_dir / "participants_summary.json")


if __name__ == "__main__":
    main()
