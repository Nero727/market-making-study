# Market factsheet — measurement specification v0.3 (DRAFT)

Status: **draft for review — not locked.** Author: Fable. Date: 2026-08-04.
Supersedes v0.2 (preserved at study-repo commit
`66fd12f8c153b55d957ea7c0307cb0e01b088b45`), applying all 12 findings and all
5 §5 rulings of Sol dispatch #168. v0.1 is preserved at
`3509320a43dc4d88da4c07001453663853465564`. Prerequisite reading:
`DATA_AUDIT_2026-08-04.md` (Revision 3, same directory) and
`<POLYBOT_ROOT>/DATA_MAP.md`. Input sha256 pins are added at lock time.

## 0. Purpose and scope

Produce the Phase-1 market factsheet of `READING_AND_PROJECT_PLAN.md`: a
versioned descriptive report of the m5 and m15 BTC up/down markets, reported
**separately per market**, that becomes the calibration reference for later
simulator work. Descriptive only — no strategy claims.

Sampling universe: the cohesive event tape
(`data/overlap_data_complete/event_tape_full.csv.gz`; 1,320 m5 + 478 m15
windows, 2026-03-02 → 03-22 overlap scope) plus the sources named per metric
family. The complete runtime input set is the 17 files inventoried in
`DATA_AUDIT_2026-08-04.md` §1 (F8 gates their existence). **Stage 0d is not
used anywhere in this revision** (#167 ruling 5): it is outside the
authoritative-data contract; inclusion would require an operator-approved
contract amendment and a dedicated audit first.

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
- **D5 Row validity classes (frozen; #167 ruling 2, #168 finding 4).** Per
  leg, each snapshot is classified by the first matching rule, in this order:
  1. *integrity-refused* — either field is non-empty and fails to parse as a
     finite decimal, or parses outside `[0,1]`, or lies off the 0.001 grid;
  2. *missing* — either field is empty;
  3. *boundary-coded* — bid = 0.0 or ask = 1.0 exactly;
  4. *crossed* — bid > ask;
  5. *two-sided-valid* — `0 < bid ≤ ask < 1`.
  The classification is exhaustive by construction. Only two-sided-valid rows
  enter spread/mid/imbalance statistics; classes 1–4 are counted per window
  and market in F8. No "empty side" interpretation is asserted for boundary
  values.
- **D6 Grid diagnostics (no tick claim).** Grid membership cannot identify a
  tick (every 0.01 value is also a 0.001 value; #167 finding 9). No
  effective-tick claim is made anywhere. F2 reports observed spread-value and
  grid frequencies instead. If authoritative venue tick metadata is later
  added to the data contract, a tick-binding metric can be defined against it.
- **D7 Segmentation axes (frozen; #167 ruling 1).** Time-to-resolution
  buckets on `mins_left` = m: m5 `4<m≤5`, `3<m≤4`, `2<m≤3`, `1<m≤2`, `0≤m≤1`;
  m15 `12<m≤15`, `9<m≤12`, `6<m≤9`, `3<m≤6`, `0≤m≤3`. Out-of-range values are
  refused from bucketed metrics and counted in F8. Probability buckets:
  `[0,.05), [.05,.20), [.20,.40), [.40,.60), [.60,.80), [.80,.95), [.95,1]`.
  BTC volatility terciles per F7.
- **D8 Statistics (frozen; #168 ruling 2).** Two summary bases:
  - *Primary (equal-window)*: snapshot-level distributions are the
    equal-weight **mixture of window empirical distributions** — each
    observation in window `w` carries weight `1/(W·n_w)`, where `W` is the
    eligible-window count and `n_w` the window's observation count; per-window
    scalar statistics carry weight `1/W`. Reported statistics: weighted n
    (= raw observation count), weighted mean, weighted quantiles
    p1/p5/p25/p50/p75/p95/p99 using Hazen positions
    `p_i = Σ_{j≤i} u_j − u_i/2` over ascending values with normalized weights
    `u_i`, linear interpolation between positions, clamped to the extremes.
  - *Secondary (pooled)*: unweighted, labeled *pooled*.
  Confidence intervals: window-level block bootstrap — resample the eligible
  window set with replacement to its own size, recompute the statistic per
  replicate; B = 2,000; percentile CI (2.5/97.5, linear interpolation). Seeds
  are **per estimand and independent of call order**: seed =
  `int.from_bytes(sha256(estimand_id)[:8], 'big')` with
  `estimand_id = "factsheet|<market>|<family>|<metric>|<segment_axis>|<segment>|<statistic>"`
  (exact lowercase strings as they appear in the output CSV key). If **any**
  replicate's statistic is undefined, the CI is reported *unavailable*
  together with the undefined-replicate count — no replicate is dropped.
  Observations within a window are never treated as independent.

## 2. Metric families

**F1 Spread.** Per two-sided-valid snapshot: `spread = ask − bid` per leg.
Distributions per market, segmented by D7. Source: snapshot stream.

**F2 Spread-value and grid frequencies (no tick claim).** Histogram of exact
spread values at 0.001 resolution; shares at `spread = 0.001`, `= 0.01`,
`≤ 0.01`, `≤ 0.02` (denominator: two-sided-valid rows of that leg); share of
snapshots whose four prices all lie on the 0.01 sub-grid, computed only over
snapshots with **both legs two-sided-valid** (#168 finding 5). Per market and
D7 segment.

**F3 Depth (m15 only; #167 ruling 3, #168 finding 6 + ruling 4).** Computed
**directly on each m15 book-overlap row** using that row's own timestamp,
prices, depth, and `mins_left` — no join to the tape. Window populations are
reconciled to the tape separately (window_ts set comparison, reported in F8).
Ladder validation (frozen): each of the four ladders is validated
**independently** — it must JSON-parse to a list of `[price, size]` pairs with
`0 < price < 1` on the 0.001 grid and `size > 0`, bids strictly descending,
asks strictly ascending, no duplicate prices. A failing ladder excludes **that
ladder only**; per-side metrics require that side's ladder valid; failures are
counted in F8 per side and leg. Best-of-ladder vs top-of-book mismatches are
counted, not repaired. All arithmetic on prices/sizes is exact `Decimal`;
distance bands are inclusive: `abs(price − best) ≤ d` for
`d ∈ {0.01, 0.03, 0.05}`. Metrics per side per leg: size at best; cumulative
size within each band; **captured-ladder total** (labeled as such — producer
completeness is not established). m5 historical depth does not exist in any
factsheet input file: reported as an explicit gap.

**F4 Book imbalance (m15 only).** Requires, per leg, **both** the bid and ask
ladders valid **and** `best_bid ≤ best_ask` (crossed ladder pairs are refused
and counted in F8). On qualifying rows:
`(bid_depth − ask_depth)/(bid_depth + ask_depth)` at best and within 0.03,
distributions segmented by D7.

**F5 Update intensity and staleness (frozen; #168 finding 3).** All
quantities are per window, on the snapshot stream, in clock time. Observed
span = last snapshot ts − first snapshot ts (reported next to the nominal
window length; the pre-first and post-last segments are *coverage*, reported
in F8, never inter-update gaps). Inter-update gaps: consecutive snapshots
within one window only. Two distinct staleness metrics per threshold
`T ∈ {5, 10, 30, 60} s`:
- *gap-exceedance frequency*: count of gaps with `gap > T` (and its per-minute
  rate over observed span);
- *stale clock time share*: `Σ max(0, gap − T) / observed span` — only the
  portion of each gap beyond `T` counts as stale.
Plus updates per minute of observed span and the full gap distribution.

**F6 Time-in-state (frozen; #168 ruling 1).** Fraction of observed span spent
in each probability bucket and each spread state. Each inter-snapshot interval
contributes `min(gap, 5 s)` to the prior snapshot's state; the remainder is
classified **UNOBSERVED_STALE**. Per window and market, the state fractions
plus UNOBSERVED_STALE must sum to exactly 1 over the observed span (F8 gate).
Sensitivity variants at caps 1, 10, and 60 s. No state carries across windows
or into the pre-first/post-last segments. Transition counts between
probability buckets use consecutive snapshots within a window.

**F7 BTC volatility regimes (frozen; #168 ruling 3).** Valid return: two
consecutive snapshots in one window with `ts` difference **exactly 1 s**, both
with non-empty `btc`; return = `log(btc_t / btc_{t−1})`. Rows with missing
`btc` are skipped and counted. Per-window realized vol = sample std of valid
returns, `ddof=1`, requiring ≥ 30 valid returns — else vol is *undefined* and
the window is excluded from terciles and counted. Retention gates (re-derived
2026-08-04): 1,317/1,320 m5 windows and 466/468 book-bearing m15 windows
qualify. Terciles per market over defined windows (quantiles 1/3 and 2/3,
linear interpolation); windows exactly on a boundary go to the **lower**
tercile. Reconciliation (read-only; #168 finding 8): **cross-tabs only** — F7
tercile × each of the regime columns `early`, `late`, `bracket` from
`v10/window_regime9_2026-06-21.csv` (m15) and `v10/window_regime9_5min.csv`
(m5), joined on `window_ts`; unjoined windows counted. No "discrepancy" metric
is defined.

**F8 Missingness, coverage, and run-time gates.** Per market: existence of all
17 inventoried input files; windows with/without book (gate: the D2 list
reproduces); D1 duplicate-key and snapshot counts (gate: D1 figures
reproduce); D5 class counts (including integrity-refused); D7 out-of-range
counts; coverage spans (F5); UNOBSERVED_STALE shares and the sum-to-one gate
(F6); undefined-vol, missing-`btc` counts and the F7 retention gates; m15
depth-column coverage over the **full** overlap file plus F3
validation-failure, crossed-pair, and window-reconciliation counts; F9 roster-
and identity-uniqueness gates, mapping and reconciliation counts,
unclassified-fill counts; tape headline totals (gate: audit §2 figures
reproduce). Any gate mismatch fails the build.

**F9 Target-wallet fill behavior (frozen mapping; #168 ruling 5).**
Population: the Dune fill files (`data/dune_0x8dxd_15min_backfill.csv`,
`data/dune_0x8dxd_5min_fills.csv`) — the tape's **source** (#167 finding 15) —
mapped as follows:
- *Roster*: `(market, question) → window_ts` from `window_index.csv`; gate:
  within each market, `question` is unique.
- *Row mapping*: a Dune row maps iff its `question` is in that market's
  roster **and** `token_outcome_name` equals exactly `Up-<question>` or
  `Down-<question>` (determining the leg); all other rows are *unmapped*,
  excluded and counted.
- *Row identity*: `(tx_hash, evt_index, order_hash, token_id, side, role)`;
  gate: unique within each file's mapped subset.
- *Reconciliation gates*: per-window mapped BUY/SELL counts (side normalized
  case-insensitively) equal both the tape's per-window BUY/SELL row counts and
  `window_index.csv`'s `n_buy`/`n_sell`.
`fill_time` is second-granular (audit §7; no sub-second timing is claimed).
Metrics: fill sizes (`shares`, `usdc_amount`), side/leg mix, `role` mix, fills
per window, timing by D7 segment, fees, and fill-price location. Fee metrics
(frozen): per-fill fee rate = `fee_usdc / usdc_amount` (undefined and counted
when `usdc_amount = 0`); per-window and per-market `fee_usdc` totals. Location
classification (frozen; #167 ruling 4, #168 ruling 5): compare the fill's
`effective_price` (`Decimal`) against the same-leg `bid`/`ask` of the latest
**strictly earlier** row of the source book-overlap file in the same market
and window; that row must be two-sided-valid for the leg, else *unclassified*;
primary maximum book age 2 s, sensitivities 1 s and 5 s; fills with no
qualifying book row are *unclassified* and counted. Five bins, `Decimal`
comparison: `<bid`, `=bid`, `(bid,ask)`, `=ask`, `>ask`. Tape-only
same-second ordering is never used. Sell-side behavioral statistics use the
`role=MAKER` subset only; the `role=TAKER` SELL phantom rate is reported once
as a data caveat, not as behavior. All F9 results are labeled **target-wallet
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

## 3. Outputs (frozen format; #168 finding 12)

- `outputs/factsheet_m5.md` and `outputs/factsheet_m15.md` — the reports.
- `outputs/csv/f{NN}_{market}.csv`, `NN ∈ {01..10}` — one file per family per
  market. Uniform long format:
  - Columns, exactly and in order: `family, market, metric, segment_axis,
    segment, statistic, unit, value, n, ci_lo, ci_hi`.
  - `family` = `f01`…`f10`; `market` = `m5`/`m15`; `metric`, `segment_axis`,
    `segment`, `statistic` = frozen lowercase identifiers (the report defines
    the full identifier tables); `unit` names the measurement unit
    (`price`, `shares`, `usd`, `seconds`, `fraction`, `count`, `log_return`).
  - `value`, `ci_lo`, `ci_hi`: numeric or empty; `n`: integer or empty. Null
    encoding: **empty string**, everywhere.
  - Primary key: `(family, market, metric, segment_axis, segment, statistic)`;
    a uniqueness gate fails the build on duplicates.
  - Sort: bytewise-ascending on the UTF-8 primary-key columns, in key order.
  - Encoding: RFC 4180, UTF-8 without BOM, LF line endings, header row equal
    to the column list.
  - Number serialization: floats via Python shortest round-trip `repr`;
    `Decimal`-exact quantities in fixed-point notation, never exponent form.
- Deterministic pipeline: `build_factsheet.py --root <POLYBOT_ROOT> --market
  {m5,m15}`. The deterministic output set contains **no timestamps and no
  volatile values**; two consecutive clean runs must produce **byte-identical**
  deterministic outputs, verified by a committed two-run compare gate. Run
  provenance goes to `outputs/volatile/run_provenance.txt`, gitignored and
  outside the deterministic set.
- Tests: unit tests for every metric function on hand-built fixtures with
  known answers, plus the F8/F10 run-time gates and the two-run compare.

## 4. Non-claims

The factsheet does not estimate venue-wide order flow, toxicity, Kyle lambda,
or VPIN (target-wallet fills are not population flow); does not claim exact
queue positions; does not claim a venue tick size; does not claim fill timing
finer than one second; does not use Stage 0d data; and is not evidence that
any strategy is profitable.

## 5. Conventions introduced in this revision (for review)

Frozen values chosen by Fable in v0.3 that no ruling dictates — flagged so
they can be struck or amended rather than discovered:

1. D8 weighted-quantile convention for the mixture distribution: Hazen
   positions `p_i = Σ_{j≤i} u_j − u_i/2` with linear interpolation, clamped at
   the extremes.
2. D8 estimand-id string format
   (`factsheet|market|family|metric|segment_axis|segment|statistic`) and the
   8-byte big-endian SHA-256 prefix as the seed.
3. D5 integrity domain: non-empty book prices must parse as finite decimals in
   `[0,1]` on the 0.001 grid; anything else is integrity-refused.
4. F9 fee rate defined as `fee_usdc / usdc_amount`, and `effective_price` as
   the fill price used for location bins.
5. §3 serialization details: the exact column set, unit vocabulary,
   bytewise-UTF-8 sort, and the float/`Decimal` formatting rules.
