# Phase 1 data audit — 2026-08-04 (Revision 3)

Author: Fable (research lead session). Status: audit note; scope limited to what
was actually checked, stated per item below.

Revision 3 applies the Sol dispatch #168 findings (Revision 2, which applied
the #167 findings, is preserved byte-exact at study-repo commit
`66fd12f8c153b55d957ea7c0307cb0e01b088b45`; Revision 1 at
`3509320a43dc4d88da4c07001453663853465564`).

Method: every figure in the "re-derived" position of this note was computed on
2026-08-04 by `audit_data_inventory.py` (committed alongside; machine-readable
results in `outputs/data_inventory_audit.json`) or by the direct derivations
described inline. Figures quoted from `DATA_MAP.md`, the study plan, or file
READMEs appear only as labeled comparison targets or labeled claims — they are
never presented as verified. CPython 3.12.10 on Windows.

## 1. File inventory — the 17 Phase-1 input files checked, all present

The 17 files that form the factsheet pipeline's complete runtime input set — a
selection from DATA_MAP's authoritative tables, **not** the complete DATA_MAP
authoritative population — all exist under `POLYBOT_ROOT`; paths and byte
sizes are in `outputs/data_inventory_audit.json` → `factsheet_input_files`.
Notable sizes: `event_tape_full.csv.gz` 15,653,225 B; `m15_book_overlap.csv.gz`
118,314,147 B; `m5_book_overlap.csv.gz` 18,464,762 B; the two Dune fill files
309,156,255 B and 164,529,562 B. This claim covers exactly those 17 files.

Path deviation found (#168 finding 1, verified on disk 2026-08-04): the m5
regime file is `v10/window_regime9_5min.csv` — DATA_MAP's
"`v10/window_regime9_2026-06-21.csv` (+ `_5min.csv`)" shorthand does **not**
expand to a dated m5 name; no `v10/window_regime9_2026-06-21_5min.csv` exists.
Both regime files share the header `window_ts, question, early, late, bracket,
pair, churn_pct, roi_pct`.

Quarantined inputs (`data/_QUARANTINE_clipped_do_not_use/`,
`v10/fill_behavior_enriched.csv`) are declared and excluded. The instrument
does not open, enumerate, or stat those paths and produces no facts about them.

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

Per-market split (re-derived; not previously stated in the plan): m15 = 829,058
BOOK / 80,239 BUY / 66,706 SELL; m5 = 802,478 BOOK / 169,378 BUY / 129,274 SELL.

`window_index.csv` has 1,798 data rows; `true_per_window_ledger.csv` 478;
`true_per_window_ledger_5min.csv` 1,320. Consistent with the tape.

## 3. The ten m15 windows without book data — pinned exactly

Re-derived: exactly 10 m15 `window_ts` values have zero BOOK rows in the tape,
and zero m5 windows do:

`1772460000, 1772561700, 1772562600, 1772643600, 1772644500, 1773346500,
1773743400, 1774134000, 1774134900, 1774135800`

Book-dependent factsheet metrics exclude these windows by this exact list.

## 4. Price grid and timestamp granularity

Every non-empty `up_bid/up_ask/dn_bid/dn_ask` value in all 1,631,536 BOOK rows
lies on the 0.001 grid; observed range 0.0–1.0. The `price` column of BUY/SELL
rows was **not** grid-checked. Because every 0.01-grid value also lies on the
0.001 grid, grid membership cannot identify an effective tick (Sol #167
finding 9); the spec therefore reports observed spread/grid frequencies and
makes no tick-size claim. Boundary values 0.0/1.0 are tracked as
*boundary-coded*, separately from missing values; no "empty side"
interpretation is asserted (#167 open-question ruling 2).

Tape `ts_unix` values are second-granular (the cohesive builder truncates
timestamps), so same-second BOOK rows are common. Re-derived duplicate
book-second key counts, where a key is `(market, window_ts, ts_unix)` over
BOOK rows: m5 172,913 keys with more than one row (436,184 excess rows;
366,294 distinct keys); m15 177,667 (450,008 excess; 379,050 distinct). These
match the counts Sol reported independently in #167 and are pinned as F8
diagnostics in the spec.

## 5. Depth availability — the main asymmetry found

- `m15_book_overlap.csv.gz` carries `m15_up/down_depth_bids/asks` columns
  holding L2 ladders **as serialized in the file** — JSON `[price, size]`
  lists. Whether these ladders are complete relative to the producer's book is
  not established; no completeness claim is made. Peek at the first 20,000 data
  rows: 19,364 had non-empty `m15_up_depth_bids`. This is a peek, not a
  population measurement; the implementation must measure depth coverage over
  the full file.
- The materialized `m5_book_overlap.csv.gz` has **no depth columns**. The
  header of one raw capture file (`market_data_20260302_142929.csv`) defines
  m5 columns without depth fields while defining m15 depth fields; the
  remaining raw-header population is unchecked, so **no claim is made about
  the raw capture as a whole**.
- Consequence for the factsheet: depth/imbalance metrics are supportable from
  the m15 overlap file only; for m5, no factsheet input file provides depth,
  and that is a documented gap.

## 6. Stage 0d — excluded from this revision

Stage 0d (`v10/data/stage0d_book_capture_2026-05-21/`) is not part of
DATA_MAP's authoritative population, and per Sol #167 (finding 7, open-question
ruling 5) it is omitted from this revision entirely: no Stage 0d facts are
derived, relayed, or used. If the operator later amends the authoritative-data
contract to include it, it must receive its own audit before any analytical
use; its validation window could then appear only in a QA appendix, never in
the analytical population.

## 7. Column inventories

Full headers for all checked files are in `outputs/data_inventory_audit.json`
→ `headers` and `event_tape.columns`. Facts that shape the spec:

- Tape BOOK rows carry top-of-book prices, `btc`, `mins_left` — **no sizes**.
  Depth metrics come from the m15 book-overlap file directly (no tape join;
  #167 open-question ruling 3).
- The Dune fill files are the **source** the cohesive builder copied fills
  from (`v10/analysis/build_cohesive_dataset.py`), not an independent
  cross-check of the tape. Correcting a Revision-2 error (#168 finding 9,
  re-derived 2026-08-04): their `fill_time` is **second-granular, not
  sub-second** — 0 of 566,195 (m15) and 0 of 298,652 (m5) values carry a
  nonzero sub-second part (all end `.000`), and the builder's `ts_of` parses
  only the first 19 characters anyway. What the Dune files uniquely carry is
  `fee_usdc`, `effective_price`, `counterparty`, and the tx/order identifiers
  (`tx_hash`, `evt_index`, `order_hash`, `token_id`).
- F7 retention under the exactly-one-second return rule (#168 ruling 3,
  re-derived 2026-08-04 from the deduplicated tape stream): 1,317 of 1,320 m5
  windows and 466 of 468 book-bearing m15 windows have ≥ 30 valid one-second
  BTC returns. These match Sol's #168 figures and are F7/F8 gates.
- Per-window ledgers carry `pnl`, `pair_cost`, `comp_winner`, `sellback`,
  `w_vwap`/`l_vwap` — the authoritative economics for the factsheet. Note:
  `comp_winner` is winner-leg buy dollars over total buy dollars
  (`v10/rebuild_true_per_window.py`), **not** a win rate.
- Re-derived economics gates from the ledger files (exact, Decimal
  arithmetic): m5 `pnl` total $3,060.13 with 668 of 1,320 windows strictly
  positive; m15 $79,163.09 with 287 of 478. These match Sol's #167 figures and
  are the F10 run-time gates.

## 8. Standing constraints carried into the spec

From `DATA_MAP.md` (not re-litigated here): economics from transfers +
redemptions only (never fill sums); behavioral sell analyses use the
`role=MAKER` subset only (`role=TAKER` SELL rows are a ~3× tape phantom);
winner from CTF/redemption data; ~1 s effective book cadence ⇒ all historical
book metrics are labeled snapshot-based; scope is the ~118 h / 17-segment
overlap (2026-03-02 → 03-22), not the wallet's whole career.
