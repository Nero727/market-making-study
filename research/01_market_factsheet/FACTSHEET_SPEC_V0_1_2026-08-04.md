# Market factsheet — measurement specification v0.1 (DRAFT)

Status: **draft for review — not locked.** Author: Fable. Date: 2026-08-04.
Prerequisite reading: `DATA_AUDIT_2026-08-04.md` (same directory) and
`<POLYBOT_ROOT>/DATA_MAP.md`. Input sha256 pins are added at lock time, not in
this draft.

## 0. Purpose and scope

Produce the Phase-1 market factsheet of `READING_AND_PROJECT_PLAN.md`: a
versioned descriptive report of the m5 and m15 BTC up/down markets, reported
**separately per market**, that becomes the calibration reference for every
later simulator assumption. Descriptive only — no strategy claims.

Sampling universe: the cohesive event tape
(`data/overlap_data_complete/event_tape_full.csv.gz`; 1,320 m5 + 478 m15
windows, 2026-03-02 → 03-22 overlap scope) plus the sources named per metric
family below. Stage 0d true-tick data (10 m15 windows, 2026-05-21) is reported
as a separate labeled section, never pooled with the snapshot data.

## 1. Global definitions

- **D1 Snapshot labeling.** Every metric computed from the historical book
  stream is labeled *snapshot* (~1 s effective cadence after same-timestamp
  dedup). Stage 0d metrics are labeled *true-tick*.
- **D2 Book-window exclusion list.** Book-dependent metrics exclude the 10 m15
  `window_ts` pinned in `DATA_AUDIT_2026-08-04.md` §3. Fill- and
  economics-based metrics keep all 1,798 windows.
- **D3 Legs.** Each market has an `up` and `dn` leg. Per-leg metrics are
  computed for both; the report presents `up` with `dn` as a consistency check.
- **D4 Mid and probability.** `mid_up = (up_bid + up_ask)/2` on rows where both
  sides are present. Probability = `mid_up`.
- **D5 Empty-side handling.** A book side encoded 0.0 (bid) or 1.0 (ask), or
  missing, is an *empty side*: the row is excluded from spread/mid/imbalance
  statistics and counted in the one-sided/empty-book rate (family F8).
- **D6 Effective tick.** Measured empirically per market from the distribution
  of price residues on the 0.001 and 0.01 grids, before any tick-binding
  statistic is computed. Not assumed.
- **D7 Segmentation axes** (used by every family where meaningful):
  time-to-resolution buckets (m5: [5,4), [4,3), [3,2), [2,1), [1,0) min;
  m15: [15,12), [12,9), [9,6), [6,3), [3,0) min), probability buckets
  ([0,.05), [.05,.20), [.20,.40), [.40,.60), [.60,.80), [.80,.95), [.95,1]),
  and BTC volatility terciles (family F7).
- **D8 Statistics.** Distributions are reported as n, mean, and quantiles
  p1/p5/p25/p50/p75/p95/p99. Where a mean is given a confidence interval, use a
  window-level block bootstrap (windows resampled whole, 2,000 draws, seed
  pinned); observations within a window are never treated as independent.

## 2. Metric families

**F1 Spread.** Per BOOK row with both sides present: `spread = ask − bid` per
leg. Distributions per market, segmented by D7. Source: tape BOOK rows.

**F2 Tick-binding frequency.** Share of two-sided BOOK rows with
`spread == effective tick` (D6), and separately `spread ≤ 2 ticks`, per market
and D7 segment. Source: tape BOOK rows.

**F3 Depth (m15 historical + Stage 0d only).** From the m15 book-overlap depth
ladders: size at best, cumulative size within 1/3/5 ticks of best, and total
ladder size, per side per leg. m5 historical depth is **not available** and is
reported as an explicit gap. Stage 0d top-10 ladders give the true-tick
counterpart for its 10 windows. Sources: `m15_book_overlap.csv.gz`, Stage 0d
captures (validation window excluded).

**F4 Book imbalance (m15 historical + Stage 0d only).**
`(bid_depth − ask_depth)/(bid_depth + ask_depth)` at best and within 3 ticks,
distributions segmented by D7. Same sources as F3.

**F5 Update intensity and staleness.** Inter-update gap distribution of the
deduplicated book stream per window; stale-interval rates at thresholds 5, 10,
30, 60 s; updates per minute by D7 segment. Stage 0d section: same metrics on
true-tick timestamps (`recv_mono_ns`), with `ws_close`/`ws_reconnect` gaps
excised, plus the intra-second burst profile the snapshot stream cannot show.

**F6 Time-in-state.** Fraction of window time spent in each probability bucket
and each spread state, per market; transition counts between probability
buckets at 1 s resolution. Source: tape BOOK rows.

**F7 BTC volatility regimes.** Per window: realized vol = std of 1 s log
returns of `btc` (annualization-free, reported per-window); regime = tercile
within market. Used as a segmentation axis elsewhere; the factsheet reports the
tercile boundaries and per-regime book behavior (F1/F2/F5 conditioned on
regime). Consistency note (not a dependency): v10 regime files exist but the
factsheet re-derives its regimes from the tape's `btc` column.

**F8 Missingness and coverage.** Per market: windows with/without book; the D2
exclusion list; one-sided/empty-book row rate (D5); same-timestamp duplicate
rate; book-gap statistics per window; depth-column coverage over the **full**
m15 book-overlap file (the audit only peeked); Stage 0d event counts re-derived
vs its README claims. This family also re-verifies tape totals (audit §2) at
run time and fails the build on mismatch.

**F9 Target-wallet fill behavior.** From tape BUY/SELL rows (cross-checked
against the Dune fill files for fees): fill sizes (`shares`, `usd`), side/leg
mix, `role` mix, fills per window, timing by D7 segment, fill-price location
relative to the contemporaneous book (at/inside/outside touch). Sell-side
behavioral statistics use the `role=MAKER` subset only; the `role=TAKER` SELL
phantom rate is reported once, as a data caveat, not as behavior. Labeled
**target-wallet behavior**, never venue-wide flow.

**F10 Settlement-aware wallet economics.** From WINDOW rows and the per-window
ledgers only: per-window `pnl` distribution, win rate (`comp_winner`),
`pair_cost`, `sellback`, `buy_usd`; totals must reproduce the ledger totals
(+$3,060 m5 / +$79,163 m15 — re-derived at run time, build fails on mismatch).
Fill `usd` sums appear only in a single labeled reconciliation row demonstrating
the ~4% basis trap, never as economics.

## 3. Outputs

- `outputs/factsheet_m5.md` and `outputs/factsheet_m15.md` — the reports.
- `outputs/csv/` — one compact CSV per metric family per market (committed;
  large intermediates are not written).
- Deterministic pipeline: `build_factsheet.py --root <POLYBOT_ROOT>
  --market {m5,m15}`; pinned seed for bootstrap; identical reruns must be
  byte-identical except a single timestamped provenance line.
- Tests: unit tests for every metric function on hand-built fixtures with known
  answers, plus the F8/F10 run-time reverification gates.

## 4. Non-claims

The factsheet does not estimate venue-wide order flow, toxicity, Kyle lambda,
or VPIN (target-wallet fills are not population flow); does not claim exact
queue positions; does not treat Stage 0d (2026-05) and the overlap tape
(2026-03) as one population; and is not evidence that any strategy is
profitable.

## 5. Open questions for review

1. Bucket boundaries in D7 — acceptable, or align to buckets already used by
   the v10 regime/reversal work?
2. D5 encodes empty sides as 0.0/1.0 — confirm this interpretation against the
   book builder (`build_overlap_dataset*.py`) before implementation.
3. F3/F4 join of tape timeline to m15 depth ladders: exact `timestamp`
   equality, or nearest-within-1 s tolerance?
4. F9 fill-vs-book location: maximum acceptable book-age at fill time
   (propose: last BOOK row ≤ 2 s before the fill, else unclassified)?
5. Stage 0d section: include the validation window in a labeled appendix, or
   omit entirely (propose: omit)?
