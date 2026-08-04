# Phase 1 data audit — 2026-08-04

Author: Fable (research lead session). Status: audit note; scope limited to what
was actually checked, stated per item below.

Method: every number in this note was re-derived on 2026-08-04 by
`audit_data_inventory.py` (committed alongside; full machine-readable results in
`outputs/data_inventory_audit.json`) or by the direct peeks described inline.
CPython 3.12.10 on Windows. Nothing here is copied from a report.

## 1. File inventory — 15 files checked, all present

The 15 DATA_MAP-authoritative files that the factsheet plans to use all exist
under `POLYBOT_ROOT`; paths and byte sizes are recorded in
`outputs/data_inventory_audit.json` → `authoritative_files`. Notable sizes:
`event_tape_full.csv.gz` 15,653,225 B; `m15_book_overlap.csv.gz` 118,314,147 B;
`m5_book_overlap.csv.gz` 18,464,762 B; the two Dune fill files 309,156,255 B and
164,529,562 B. This claim covers exactly those 15 files, not all of DATA_MAP.

Quarantined inputs are present and will not be read:
`data/_QUARANTINE_clipped_do_not_use/` (3 files) and
`v10/fill_behavior_enriched.csv`.

## 2. Cohesive event tape — headline figures re-derived, all match the plan

Single streaming pass over `data/overlap_data_complete/event_tape_full.csv.gz`:

| figure | re-derived | plan/DATA_MAP claim | match |
|---|---:|---:|---|
| data rows | 2,078,931 | 2,078,931 | yes |
| BOOK rows | 1,631,536 | 1,631,536 | yes |
| BUY rows | 249,617 | 249,617 | yes |
| SELL rows | 195,980 | 195,980 | yes |
| WINDOW rows | 1,798 | 1,798 | yes |
| m15 windows | 478 | 478 | yes |
| m5 windows | 1,320 | 1,320 | yes |

Per-market split (re-derived, not previously stated in the plan): m15 = 829,058
BOOK / 80,239 BUY / 66,706 SELL; m5 = 802,478 BOOK / 169,378 BUY / 129,274 SELL.

`window_index.csv` has 1,798 data rows; `true_per_window_ledger.csv` 478;
`true_per_window_ledger_5min.csv` 1,320. Consistent with the tape.

## 3. The ten m15 windows without book data — now pinned exactly

The plan says "ten m15 windows have no book data". Re-derived: exactly 10 m15
`window_ts` values have zero BOOK rows in the tape, and zero m5 windows do:

`1772460000, 1772561700, 1772562600, 1772643600, 1772644500, 1773346500,
1773743400, 1774134000, 1774134900, 1774135800`

Book-dependent factsheet metrics exclude these windows by this exact list.

## 4. Price grid

Every non-empty `up_bid/up_ask/dn_bid/dn_ask` value in all 1,631,536 BOOK rows
lies on the 0.001 grid; observed range 0.0–1.0. A small sample of the m15 book
overlap file showed prices on the coarser 0.01 grid, so the effective tick must
be measured empirically per market in the factsheet, not assumed. Values 0.0/1.0
likely encode an empty book side; the spec defines their handling.

## 5. Depth availability — the main asymmetry found

- `m15_book_overlap.csv.gz` carries `m15_up/down_depth_bids/asks` columns holding
  **full L2 ladders** as JSON `[price, size]` lists. Peek at the first 20,000
  data rows: 19,364 had non-empty `m15_up_depth_bids`. This is a peek, not a
  population measurement; the implementation must measure depth coverage over
  the full file.
- `m5_book_overlap.csv.gz` has **no depth columns**, and the header of the
  earliest raw capture file (`market_data_20260302_142929.csv`) defines m5
  columns without any depth fields while defining m15 depth fields. Only that
  one raw header was inspected; the implementation should sweep the headers of
  the Mar 2–22 raw files before declaring m5 depth definitively absent for the
  whole overlap period.
- Consequence for the factsheet: depth/imbalance metrics are historically
  supportable for **m15 only**; for m5 they are a documented gap.

## 6. Stage 0d true-tick capture

`v10/data/stage0d_book_capture_2026-05-21/`: 14 files, 1,295,828,182 B total,
of which 11 are `stage0d_cap_*.jsonl` captures. Per its README (claims not yet
re-derived): 10 real m15 windows plus 1 validation window
(`stage0d_cap_1779387522.jsonl` — **exclude from analysis**), 1,692,410 book
events in total; book lines carry top-10 `[price, size]` bids/asks, snapshots
and price changes, no trade events; `ws_close`/`ws_reconnect` pairs mark gaps.
The implementation must re-derive the event counts before quoting them.

## 7. Column inventories

Full headers for all checked files are in `outputs/data_inventory_audit.json` →
`headers` and `event_tape.columns`. Facts that shape the spec:

- Tape BOOK rows carry top-of-book prices, `btc`, `mins_left` — **no sizes**.
  Depth joins must come from the m15 book overlap file.
- Dune fill files carry `role`, `side`, `effective_price`, `shares`,
  `usdc_amount`, `fee_usdc`, `counterparty`, tx/order identifiers — enough for
  fill-size/side/timing/fee analyses beyond the tape's BUY/SELL rows.
- Per-window ledgers carry `pnl`, `pair_cost`, `comp_winner`, `sellback`,
  `w_vwap`/`l_vwap` — the authoritative economics for the factsheet.

## 8. Standing constraints carried into the spec

From `DATA_MAP.md` (not re-litigated here): economics from transfers +
redemptions only (never fill sums); behavioral sell analyses use the
`role=MAKER` subset only (`role=TAKER` SELL rows are a ~3× tape phantom); winner
from CTF/redemption data; ~1 s effective book cadence ⇒ all historical book
metrics are labeled snapshot-based; scope is the ~118 h / 17-segment overlap
(2026-03-02 → 03-22), not the wallet's whole career.
