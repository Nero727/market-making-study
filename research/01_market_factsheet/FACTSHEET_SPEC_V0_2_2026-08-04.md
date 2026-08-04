# Market factsheet — measurement specification v0.2 (DRAFT)

Status: **draft for review — not locked.** Author: Fable. Date: 2026-08-04.
Supersedes v0.1 (preserved at study-repo commit
`3509320a43dc4d88da4c07001453663853465564`), applying all 18 findings and all
5 open-question rulings of Sol dispatch #167. Prerequisite reading:
`DATA_AUDIT_2026-08-04.md` (Revision 2, same directory) and
`<POLYBOT_ROOT>/DATA_MAP.md`. Input sha256 pins are added at lock time.

## 0. Purpose and scope

Produce the Phase-1 market factsheet of `READING_AND_PROJECT_PLAN.md`: a
versioned descriptive report of the m5 and m15 BTC up/down markets, reported
**separately per market**, that becomes the calibration reference for later
simulator work. Descriptive only — no strategy claims.

Sampling universe: the cohesive event tape
(`data/overlap_data_complete/event_tape_full.csv.gz`; 1,320 m5 + 478 m15
windows, 2026-03-02 → 03-22 overlap scope) plus the sources named per metric
family. **Stage 0d is not used anywhere in this revision** (#167 ruling 5): it
is outside the authoritative-data contract; inclusion would require an
operator-approved contract amendment and a dedicated audit first.

## 1. Global definitions

- **D1 Snapshot stream and deduplication (frozen).** Tape `ts_unix` is
  second-granular. Within each key `(market, window_ts, ts_unix)` over BOOK
  rows, keep the **last row in file order**; the kept record is the
  **end-of-second descriptive snapshot**. The resulting per-window sequence is
  the *snapshot stream*, the basis of every book metric. Expected stream sizes
  (F8 gates, re-derived 2026-08-04): m5 366,294 snapshots (172,913 keys had
  >1 row; 436,184 excess rows), m15 379,050 (177,667; 450,008). All book
  metrics are labeled *snapshot-based*.
- **D2 Book-window exclusion list.** Book-dependent metrics exclude the 10 m15
  `window_ts` pinned in `DATA_AUDIT_2026-08-04.md` §3. Fill- and
  economics-based metrics keep all 1,798 windows.
- **D3 Legs.** Each market has an `up` and `dn` leg. Per-leg metrics are
  computed for both; the report presents `up` with `dn` as a consistency check.
- **D4 Mid and probability.** `mid_up = (up_bid + up_ask)/2` on two-sided-valid
  rows (D5). Probability = `mid_up`.
- **D5 Row validity classes (frozen; #167 ruling 2).** Per leg, each snapshot
  is classified: *missing* (either field empty), *boundary-coded* (bid = 0.0
  or ask = 1.0 exactly), *crossed* (bid > ask), or *two-sided-valid*
  (`0 < bid ≤ ask < 1`). Only two-sided-valid rows enter spread/mid/imbalance
  statistics; the other three classes are counted per window and market in F8.
  No "empty side" interpretation is asserted for boundary values.
- **D6 Grid diagnostics (replaces "effective tick").** Grid membership cannot
  identify a tick (every 0.01 value is also a 0.001 value; #167 finding 9). No
  effective-tick claim is made anywhere. F2 reports observed spread-value and
  grid frequencies instead. If authoritative venue tick metadata is later
  added to the data contract, a tick-binding metric can be defined against it.
- **D7 Segmentation axes (frozen; #167 ruling 1).** Time-to-resolution
  buckets on `mins_left` = m: m5 `4<m≤5`, `3<m≤4`, `2<m≤3`, `1<m≤2`, `0≤m≤1`;
  m15 `12<m≤15`, `9<m≤12`, `6<m≤9`, `3<m≤6`, `0≤m≤3`. Out-of-range values are
  refused from bucketed metrics and counted in F8. Probability buckets:
  `[0,.05), [.05,.20), [.20,.40), [.40,.60), [.60,.80), [.80,.95), [.95,1]`.
  BTC volatility terciles per F7.
- **D8 Statistics (frozen).** Distributions: n, mean, quantiles
  p1/p5/p25/p50/p75/p95/p99 (empirical quantiles, linear interpolation).
  **Primary summaries weight windows equally** (each window's per-window
  statistic contributes once); pooled-snapshot summaries are secondary and
  labeled *pooled*. Confidence intervals: window-level block bootstrap —
  resample the metric's eligible-window set with replacement to its own size,
  recompute the statistic per replicate; B = 2,000; percentile CI (2.5/97.5,
  linear interpolation); one `numpy.random.default_rng(20260804)` stream per
  metric family, families processed in order F1…F10. Replicates with an
  undefined statistic are dropped and counted; if more than 1% drop, the CI is
  reported *unavailable* with the drop count. Observations within a window are
  never treated as independent.

## 2. Metric families

**F1 Spread.** Per two-sided-valid snapshot: `spread = ask − bid` per leg.
Distributions per market, segmented by D7. Source: snapshot stream.

**F2 Spread-value and grid frequencies (no tick claim; #167 finding 9).**
Histogram of exact spread values at 0.001 resolution; shares at
`spread = 0.001`, `= 0.01`, `≤ 0.01`, `≤ 0.02`; share of snapshots whose four
non-empty prices all lie on the 0.01 sub-grid. Per market and D7 segment.

**F3 Depth (m15 only; #167 ruling 3, finding 12).** Computed **directly on
each m15 book-overlap row** using that row's own timestamp, prices, depth, and
`mins_left` — no join to the tape. Window populations are reconciled to the
tape separately (window_ts set comparison, reported in F8). Ladder validation
(frozen): each depth field must JSON-parse to a list of `[price, size]` pairs
with `0 < price < 1` on the 0.001 grid and `size > 0`, bids strictly
descending, asks strictly ascending, no duplicate prices; rows failing any
check are excluded and counted in F8; best-of-ladder vs top-of-book mismatches
are counted, not repaired. Metrics per side per leg: size at best; cumulative
size within absolute price distance 0.01, 0.03, 0.05 of best; **captured-ladder
total** (labeled as such — producer completeness is not established). m5
historical depth does not exist in any factsheet input file: reported as an
explicit gap.

**F4 Book imbalance (m15 only).** On F3-valid rows:
`(bid_depth − ask_depth)/(bid_depth + ask_depth)` at best and within 0.03,
distributions segmented by D7.

**F5 Update intensity and staleness (frozen; #167 finding 13).** All
quantities are per window, on the snapshot stream, in clock time. Observed
span = last snapshot ts − first snapshot ts (reported next to the nominal
window length; the pre-first and post-last segments are *coverage*, reported
in F8, never inter-update gaps). Inter-update gaps: consecutive snapshots
within one window only — never across windows. Metrics: updates per minute of
observed span; gap distribution; share of observed span inside gaps > 5, 10,
30, 60 s.

**F6 Time-in-state (frozen).** Fraction of observed span spent in each
probability bucket and each spread state, integrating each snapshot's state
over `[t_i, t_{i+1})` with carry-forward capped at **60 s**: beyond the cap
the interval is *unobserved time* (reported per window). No state carries
across windows or into the pre-first/post-last segments. Transition counts
between probability buckets use consecutive snapshots within a window.

**F7 BTC volatility regimes (frozen; #167 finding 14).** Valid return: two
consecutive snapshots in one window, both with non-empty `btc`, gap ≤ 5 s;
return = `log(btc_t / btc_{t-1})`. Rows with missing `btc` are skipped and
counted. Per-window realized vol = sample std of valid returns, `ddof=1`,
requiring ≥ 30 valid returns — else vol is *undefined* and the window is
excluded from terciles and counted. Terciles per market over defined windows
(quantiles 1/3 and 2/3, linear interpolation); windows exactly on a boundary
go to the **lower** tercile. Reconciliation (read-only): cross-tab of F7
terciles against the v10 regime assignments
(`v10/window_regime9_2026-06-21.csv`, `…_5min.csv`); discrepancy counts are
reported, not reconciled.

**F8 Missingness, coverage, and run-time gates.** Per market: windows
with/without book (gate: the D2 list reproduces); D1 duplicate-key and
snapshot counts (gate: the D1 figures reproduce); D5 class rates; D7
out-of-range counts; coverage spans (F5); unobserved time (F6); undefined-vol
and missing-`btc` counts (F7); m15 depth-column coverage over the **full**
overlap file plus F3 validation-failure and window-reconciliation counts; F9
unclassified-fill counts; tape headline totals (gate: audit §2 figures
reproduce). Any gate mismatch fails the build.

**F9 Target-wallet fill behavior.** Population: the tape's BUY/SELL rows —
which the cohesive builder **copied from** the Dune fill files
(`v10/analysis/build_cohesive_dataset.py`); the Dune files are the tape's
source, **not** an independent cross-check (#167 finding 15). They supply what
the tape truncates or omits: sub-second `fill_time` and `fee_usdc`.
Window/leg assignment reproduces the builder's own mapping; F9 does not
re-invent it. Metrics: fill sizes (`shares`, `usd`), side/leg mix, `role` mix,
fills per window, timing by D7 segment, fee totals/rates, and fill-price
location relative to the book (at/inside/outside touch). Location
classification (frozen; #167 ruling 4): use the original Dune `fill_time` and
the latest **strictly earlier** row of the source book-overlap file in the
same market and window; primary maximum book age 2 s, sensitivities 1 s and
5 s; fills with no qualifying book row are *unclassified* and counted.
Tape-only same-second ordering is never used for classification (the tape
truncates timestamps). Sell-side behavioral statistics use the `role=MAKER`
subset only; the `role=TAKER` SELL phantom rate is reported once as a data
caveat, not as behavior. All F9 results are labeled **target-wallet
behavior**, never venue-wide flow.

**F10 Settlement-aware wallet economics.** From WINDOW rows and the per-window
ledgers only. Metrics: per-window `pnl` distribution; **positive-PnL window
rate** = share of windows with `pnl > 0` (gates, re-derived 2026-08-04:
m5 668/1,320, m15 287/478); **winner-leg buy concentration** = `comp_winner`
(winner-leg buy dollars / total buy dollars, per
`v10/rebuild_true_per_window.py` — this is *not* a win rate); `pair_cost`,
`sellback`, `buy_usd` distributions. Run-time gates: ledger `pnl` totals equal
**$3,060.13** (m5) and **$79,163.09** (m15) exactly, and the positive-PnL
counts above reproduce; mismatch fails the build. Fill `usd` sums appear only
in a single labeled reconciliation row demonstrating the ~4% basis trap, never
as economics.

## 3. Outputs

- `outputs/factsheet_m5.md` and `outputs/factsheet_m15.md` — the reports.
- `outputs/csv/` — one compact CSV per metric family per market.
- Deterministic pipeline: `build_factsheet.py --root <POLYBOT_ROOT> --market
  {m5,m15}`. The deterministic output set contains **no timestamps and no
  volatile values**; two consecutive clean runs must produce **byte-identical**
  deterministic outputs, verified by a committed two-run compare gate (#167
  finding 18). Run provenance (wall-clock, host) goes to
  `outputs/volatile/run_provenance.txt`, which is gitignored and outside the
  deterministic set.
- Tests: unit tests for every metric function on hand-built fixtures with
  known answers, plus the F8/F10 run-time gates and the two-run compare.

## 4. Non-claims

The factsheet does not estimate venue-wide order flow, toxicity, Kyle lambda,
or VPIN (target-wallet fills are not population flow); does not claim exact
queue positions; does not claim a venue tick size; does not use Stage 0d data;
and is not evidence that any strategy is profitable.

## 5. Conventions introduced in this revision (for review)

Frozen values chosen by Fable in v0.2 that no prior ruling dictates — flagged
here so they can be struck or amended rather than discovered (#167 lesson):

1. F6 carry-forward cap = 60 s (aligned to the top F5 stale threshold).
2. D8: B = 2,000; seed 20260804; percentile CI with linear interpolation;
   >1% dropped replicates ⇒ CI unavailable; per-family RNG streams in F1…F10
   order.
3. F7: 5 s valid-return gap; `ddof=1`; minimum 30 valid returns; boundary
   windows to the lower tercile.
4. F3: absolute price-distance bands 0.01 / 0.03 / 0.05 (tick-denominated
   bands are impossible without a tick claim).
5. F9: window/leg assignment delegated to the cohesive builder's mapping
   rather than re-derived independently.
