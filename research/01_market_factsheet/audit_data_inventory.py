"""Phase 1 data audit for the market factsheet.

Re-derives the headline dataset figures directly from the artifacts (never from
reports) and inventories the columns each factsheet metric family can use.

Reads only. Writes a single JSON result next to this script under outputs/.

Usage:
    python audit_data_inventory.py --root <POLYBOT_ROOT>
    (or set POLYBOT_ROOT in the environment)
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

# The 17 Phase-1 factsheet input files — the complete runtime input set of the
# factsheet pipeline, selected from DATA_MAP.md's authoritative tables; NOT the
# complete DATA_MAP authoritative population (raw captures and further derived
# files are deliberately not enumerated here).
# Note: the m5 regime file is v10/window_regime9_5min.csv on disk — DATA_MAP's
# "(+ _5min.csv)" shorthand does NOT expand to a dated name (verified 2026-08-04).
FACTSHEET_INPUTS = [
    "data/overlap_data_complete/event_tape_full.csv.gz",
    "data/overlap_data_complete/window_index.csv",
    "data/overlap_data_complete/his_token_usdc_ledger_overlap_q7690216.csv",
    "data/overlap_data_complete/true_per_window_ledger.csv",
    "data/overlap_data_complete/true_per_window_ledger_5min.csv",
    "data/overlap_data/outcomes.csv",
    "data/overlap_data/ctf_per_condition.csv",
    "data/overlap_data/ctf_redeem.csv",
    "data/dune_0x8dxd_5min_ctf_per_condition.csv",
    "data/dune_0x8dxd_15min_backfill.csv",
    "data/dune_0x8dxd_5min_fills.csv",
    "data/overlap_data/m15_book_overlap.csv.gz",
    "data/overlap_data/m5_book_overlap.csv.gz",
    "data/overlap_data_complete/completeness_audit_all_overlap_windows.csv",
    "data/overlap_data_complete/completeness_audit_5min.csv",
    "v10/window_regime9_2026-06-21.csv",
    "v10/window_regime9_5min.csv",
]

# Declared and excluded. The instrument never opens, enumerates, or stats these
# paths (Sol #167 finding 2): no facts are produced about forbidden files.
QUARANTINED_DECLARED_NOT_INSPECTED = [
    "data/_QUARANTINE_clipped_do_not_use",
    "v10/fill_behavior_enriched.csv",
]

TAPE = "data/overlap_data_complete/event_tape_full.csv.gz"


def open_maybe_gz(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return open(path, "rt", encoding="utf-8", newline="")


def file_entry(root: Path, rel: str) -> dict:
    p = root / rel
    entry = {"path": rel, "exists": p.is_file()}
    if p.is_file():
        entry["bytes"] = p.stat().st_size
    return entry


def csv_header(root: Path, rel: str) -> list[str] | None:
    p = root / rel
    if not p.is_file():
        return None
    with open_maybe_gz(p) as fh:
        return next(csv.reader(fh))


def count_rows(root: Path, rel: str) -> int | None:
    """Data rows (excluding header) of a small CSV."""
    p = root / rel
    if not p.is_file():
        return None
    with open_maybe_gz(p) as fh:
        n = sum(1 for _ in fh)
    return n - 1


def audit_tape(root: Path) -> dict:
    """Single streaming pass over the cohesive event tape."""
    p = root / TAPE
    result: dict = {"path": TAPE}
    etype_counts: Counter[str] = Counter()
    etype_by_market: dict[str, Counter[str]] = defaultdict(Counter)
    windows: dict[str, set[str]] = defaultdict(set)
    windows_with_book: dict[str, set[str]] = defaultdict(set)
    price_grid_ok = True
    min_price = None
    max_price = None
    rows = 0

    with open_maybe_gz(p) as fh:
        reader = csv.reader(fh)
        header = next(reader)
        result["columns"] = header
        col = {name: i for i, name in enumerate(header)}
        for req in ("etype", "market", "window_ts"):
            if req not in col:
                raise SystemExit(f"tape is missing required column {req!r}")
        i_etype, i_market, i_window = col["etype"], col["market"], col["window_ts"]
        price_cols = [col[c] for c in ("up_bid", "up_ask", "dn_bid", "dn_ask") if c in col]
        grid = Decimal("0.001")

        for row in reader:
            rows += 1
            etype = row[i_etype]
            market = row[i_market]
            window = row[i_window]
            etype_counts[etype] += 1
            etype_by_market[market][etype] += 1
            windows[market].add(window)
            if etype == "BOOK":
                windows_with_book[market].add(window)
                for i_p in price_cols:
                    v = row[i_p]
                    if not v:
                        continue
                    d = Decimal(v)
                    if d % grid != 0:
                        price_grid_ok = False
                    min_price = d if min_price is None else min(min_price, d)
                    max_price = d if max_price is None else max(max_price, d)

    result["data_rows"] = rows
    result["etype_counts"] = dict(sorted(etype_counts.items()))
    result["etype_counts_by_market"] = {
        m: dict(sorted(c.items())) for m, c in sorted(etype_by_market.items())
    }
    result["windows_by_market"] = {m: len(w) for m, w in sorted(windows.items())}
    result["windows_without_book_by_market"] = {
        m: sorted(windows[m] - windows_with_book[m]) for m in sorted(windows)
    }
    result["book_prices_all_on_0.001_grid"] = price_grid_ok
    result["book_price_min"] = str(min_price)
    result["book_price_max"] = str(max_price)
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    if not args.root:
        sys.exit("Set POLYBOT_ROOT or pass --root")
    root = Path(args.root)
    if not (root / "DATA_MAP.md").is_file():
        sys.exit(f"{root} does not look like the PolyBot root (no DATA_MAP.md)")

    report = {
        "script": "research/01_market_factsheet/audit_data_inventory.py",
        "polybot_root_valid": True,
        "python": sys.version,
        "factsheet_input_files": [file_entry(root, rel) for rel in FACTSHEET_INPUTS],
        "quarantined_declared_not_inspected": QUARANTINED_DECLARED_NOT_INSPECTED,
        "headers": {
            rel: csv_header(root, rel)
            for rel in FACTSHEET_INPUTS
            if rel != TAPE
        },
        "row_counts": {
            rel: count_rows(root, rel)
            for rel in (
                "data/overlap_data_complete/window_index.csv",
                "data/overlap_data_complete/true_per_window_ledger.csv",
                "data/overlap_data_complete/true_per_window_ledger_5min.csv",
            )
        },
        "event_tape": audit_tape(root),
    }

    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "data_inventory_audit.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(f"wrote {out_path}")
    print(json.dumps({k: report[k] for k in ("row_counts",)}, indent=2))
    print(json.dumps(report["event_tape"], indent=2)[:4000])


if __name__ == "__main__":
    main()
