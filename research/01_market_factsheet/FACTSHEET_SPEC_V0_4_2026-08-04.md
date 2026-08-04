# Market factsheet — measurement specification v0.4 (DRAFT)

Status: **draft for review — not locked.** Author: Fable. Date: 2026-08-04.
Supersedes v0.3 (preserved at study-repo commit
`88eb80e184fb5e625ca3cfad312ee43783ef13f5`), applying all 10 findings and all
5 §5 rulings of Sol dispatch #169. Earlier revisions: v0.2 at `66fd12f8…`,
v0.1 at `3509320a…`. **Normative companion:**
`output_identifier_manifest.json` (same directory) freezes every output
identity; it is part of this specification. Prerequisite reading:
`DATA_AUDIT_2026-08-04.md` (Revision 4) and `<POLYBOT_ROOT>/DATA_MAP.md`.
Input sha256 pins are added at lock time.

## 0. Purpose and scope

Produce the Phase-1 market factsheet of `READING_AND_PROJECT_PLAN.md`: a
versioned descriptive report of the m5 and m15 BTC up/down markets, reported
**separately per market**, as the calibration reference for later simulator
work. Descriptive only — no strategy claims.

Sampling universe: the cohesive event tape (1,320 m5 + 478 m15 windows,
2026-03-02 → 03-22 overlap scope) plus the sources named per family; the
complete runtime input set is the 17 files of `DATA_AUDIT_2026-08-04.md` §1
(F8 gates their existence). **Stage 0d is not used anywhere in this revision**
(#167 ruling 5); inclusion would require an operator-approved contract
amendment and a dedicated audit first.

## 1. Global definitions

- **D1 Snapshot stream and deduplication (frozen).** Tape `ts_unix` is
  second-granular. Within each key `(market, window_ts, ts_unix)` over BOOK
  rows, keep the **last row in file order**; the kept record is the
  **end-of-second descriptive snapshot**. Expected stream sizes (F8 gates,
  re-derived 2026-08-04): m5 366,294 snapshots (172,913 keys had >1 row;
  436,184 excess rows), m15 379,050 (177,667; 450,008). All book metrics are
  labeled *snapshot-based*.
- **D2 Book-window exclusion list.** Book-dependent metrics exclude the 10 m15
  `window_ts` pinned in `DATA_AUDIT_2026-08-04.md` §3. Fill- and
  economics-based metrics keep all 1,798 windows.
- **D3 Legs.** Each market has an `up` and `dn` leg; per-leg metrics computed
  for both, `dn` as consistency check.
- **D4 Mid and probability.** `mid_up = (up_bid + up_ask)/2` on
  two-sided-valid rows (D5). Probability = `mid_up`.
- **D5 Row validity classes (frozen).** Per leg, first matching rule:
  1. *integrity-refused* — either field non-empty and failing finite-decimal
     parse, outside `[0,1]`, or off the 0.001 grid;
  2. *missing* — either field empty;
  3. *boundary-coded* — bid = 0.0 or ask = 1.0 exactly;
  4. *crossed* — bid > ask;
  5. *two-sided-valid* — `0 < bid ≤ ask < 1`.
  Exhaustive by construction; classes 1–4 counted per leg in F8. A snapshot's
  *probability state* exists iff the `up` leg is class 5; a leg's *spread
  state* exists iff that leg is class 5.
- **D6 Grid diagnostics (no tick claim).** Grid membership cannot identify a
  tick; no effective-tick claim is made anywhere (F2 reports observed
  frequencies). Tick-binding metrics require future authoritative tick
  metadata.
- **D7 Segmentation axes (frozen).** Time-to-resolution buckets on
  `mins_left` = m: m5 `4<m≤5`, `3<m≤4`, `2<m≤3`, `1<m≤2`, `0≤m≤1`; m15
  `12<m≤15`, `9<m≤12`, `6<m≤9`, `3<m≤6`, `0≤m≤3`; out-of-range refused and
  counted. Probability buckets `[0,.05), [.05,.20), [.20,.40), [.40,.60),
  [.60,.80), [.80,.95), [.95,1]`. BTC volatility terciles per F7. Identifier
  encodings per the manifest.
- **D8 Statistics (frozen; #169 findings 3–4).** Two bases:
  - *Primary (equal-window)*: snapshot-level distributions are the
    equal-weight **mixture of window empirical distributions** — observation
    weight `1/(W·n_w)`; per-window scalars weight `1/W`. Weighted mean;
    weighted quantiles by Hazen positions `p_i = Σ_{j≤i} u_j − u_i/2`, linear
    interpolation, clamped.
  - *Secondary (pooled)*: unweighted, labeled `pooled`.
  Every distribution/share row reports **both** `n_windows` (= W, the
  eligible-window count) and `n_observations` (= raw observation count); the
  term "weighted n" is not used. CIs: window-level block bootstrap (resample
  the eligible window set with replacement to its own size), B = 2,000,
  percentile 2.5/97.5, linear interpolation, computed exactly for rows with
  `basis = primary` and statistic ∈ {mean, value, share}. Seeds are
  per-estimand and call-order independent: seed =
  `int.from_bytes(sha256(canonical_json)[:8], 'big')` where `canonical_json`
  is the UTF-8 compact-separator JSON array
  `["factsheet", market, family, metric, segment_axis, segment, statistic,
  basis, variant, leg, side]` — every primary-key dimension (#169 finding 4).
  If **any** replicate's statistic is undefined, the CI is `ci_unavailable`
  with `undefined_replicates` reported; nothing is dropped.

## 2. Metric families

Output identities (metrics, axes, segments, statistics, bases, variants,
legs, sides, units) are frozen in `output_identifier_manifest.json`; the text
below defines semantics.

**F1 Spread.** Per two-sided-valid snapshot: `spread = ask − bid` per leg.
Distributions per market, D7 segmentation.

**F2 Spread-value and grid frequencies (no tick claim).** Shares of
two-sided-valid rows (per leg) at `spread = 0.001`, `= 0.01`, `≤ 0.01`,
`≤ 0.02`; full spread-value histogram (`spread_bin` axis); share of snapshots
with all four prices on the 0.01 sub-grid, computed only over snapshots with
**both legs two-sided-valid**.

**F3 Depth (m15 only).** Computed directly on each m15 book-overlap row (no
tape join; window sets reconciled separately). Each of the four ladders is
validated **independently**: JSON list of `[price, size]`, `0 < price < 1` on
the 0.001 grid, `size > 0`, bids strictly descending, asks strictly
ascending, no duplicates. A failing ladder excludes that ladder only
(counted). Exact `Decimal` arithmetic; inclusive bands
`abs(price − best) ≤ d`, `d ∈ {0.01, 0.03, 0.05}`. Metrics: size at best,
cumulative within band, captured-ladder total (labeled; producer completeness
not established). m5 depth: documented gap.

**F4 Book imbalance (m15 only).** Requires both ladders of the leg valid
**and** `best_bid ≤ best_ask` (crossed pairs refused, counted).
`(bid_depth − ask_depth)/(bid_depth + ask_depth)` at best and within 0.03.

**F5 Update intensity and staleness (#169 finding 1).** Per window, snapshot
stream, clock time. Observed span = last − first snapshot ts (pre-first /
post-last segments are coverage, not gaps). Per threshold
`T ∈ {5, 10, 30, 60} s`: *gap-exceedance count* = #{gaps > T};
*gap-exceedance fraction* = `#{gaps > T} / #{all gaps}`; *gap-exceedance rate
per minute* over observed span; *stale time share* =
`Σ max(0, gap − T) / observed span`. Plus updates/minute, full gap
distribution, coverage gaps.

**F6 Time-in-state (frozen; #169 dictated rule).** For each inter-snapshot
interval of length `gap`: the first `min(gap, cap)` seconds enter the prior
snapshot's state **if that state exists** (D5), otherwise
**UNOBSERVED_INVALID_STATE**; the remainder enters **UNOBSERVED_STALE**.
Primary cap 5 s; sensitivity caps 1, 10, 60 s. Per window and market, state
fractions plus **both** unobserved classes sum to exactly 1 over the observed
span (F8 gate). Transitions are **never bridged across an invalid state**: a
transition is counted only for consecutive snapshot pairs whose both members
have valid states. No state crosses windows or the pre-first/post-last
segments. The invalid-state driver population (snapshots lacking both valid
legs) is pinned after the §5.1 ruling.

**F7 BTC volatility regimes.** Valid return: consecutive snapshots with ts
difference **exactly 1 s**, both `btc` non-empty; `log(btc_t/btc_{t−1})`.
Missing-`btc` skipped and counted. Per-window vol = sample std, `ddof=1`,
≥ 30 valid returns required (else undefined, excluded, counted). Retention
gates (re-derived): 1,317/1,320 m5; 466/468 book-bearing m15. Terciles per
market (1/3, 2/3 quantiles, linear interpolation; boundaries → lower
tercile). Regime comparison (#169 finding 10): join the regime files
(`v10/window_regime9_2026-06-21.csv` m15, `v10/window_regime9_5min.csv` m5)
to the roster on `window_ts`; **gate**: every joined pair agrees on
`question`; regime rows outside the roster and roster windows without a
regime row are counted metrics (current values in audit §8), not gates.
**Cross-tabs only**: F7 tercile × each of `early`, `late`, `bracket`
(vocabularies frozen in the manifest from audit §8); no discrepancy metric.

**F8 Missingness, coverage, and run-time gates.** Per market: the 17-file
existence gate; D2 list gate; D1 count gates; D5 class counts; D7
out-of-range counts; F5 coverage; F6 sum-to-one gate and both unobserved
shares; F7 retention gates, missing-`btc` counts, regime-question gate and
coverage counts; m15 full-file depth coverage, ladder/crossed-pair/mismatch/
window-reconciliation counts; F9 domain-refusal, unmapped,
effprice-mismatch, and unclassified counts plus uniqueness/reconciliation
gates; tape headline gates (audit §2). Any gate mismatch fails the build.

**F9 Target-wallet fill behavior (frozen mapping).** Population: the two Dune
fill files — the tape's source. **Field/domain validation precedes everything
else** (#169 finding 8): `side` ∈ {BUY, SELL} and `role` ∈ {MAKER, TAKER}
byte-exact (normalized to lowercase for output); `tx_hash`, `evt_index`,
`order_hash`, `token_id` non-empty; `shares > 0`; `usdc_amount > 0`;
`fee_usdc ≥ 0` finite; `effective_price` finite in `(0,1)`; `fill_time`
matching `YYYY-MM-DD HH:MM:SS.000 UTC` exactly. Violations are
integrity-refused and counted (audit §8 found 0 in either file). Then:
- *Roster*: `(market, question) → window_ts` from `window_index.csv`; gate:
  per-market `question` uniqueness.
- *Mapping*: row maps iff `question` in roster and `token_outcome_name`
  equals `Up-<question>` or `Down-<question>` (leg); else unmapped, counted.
- *Identity*: `(tx_hash, evt_index, order_hash, token_id, side, role)`
  unique (gate).
- *Reconciliation gates*: per-window mapped BUY/SELL counts equal the tape's
  and `window_index`'s `n_buy`/`n_sell`.
`fill_time` is second-granular; no sub-second timing is claimed. **Canonical
fill price** (proposed, §5.2): the exact rational `usdc_amount / shares`
(`Fraction` over the decimal strings); `effective_price` is float-rendered
and partly genuinely off-grid (audit §8), so it is used only as a cross-check:
rows with `|usdc_amount/shares − effective_price| > 1e-9` are counted
(diagnostic, not gate). Location classification: compare the canonical price
against the same-leg `bid`/`ask` of the latest **strictly earlier**
two-sided-valid row of the source book-overlap file in the same market and
window; primary max age 2 s, sensitivities 1 s / 5 s; no qualifying row →
unclassified, counted. Bins: `<bid`, `=bid`, `(bid,ask)`, `=ask`, `>ask`
(exact rational-vs-Decimal comparison). Fee metrics (#169 finding 9): the
per-fill fee-rate distribution (`fee_usdc/usdc_amount`) **and** the aggregate
ratio-of-sums `Σfee_usdc / Σusdc_amount`, reported separately, plus totals.
Sell-side behavioral statistics use the `role=MAKER` subset only; the
`role=TAKER` SELL phantom rate is one labeled caveat row. All F9 results are
**target-wallet behavior**, never venue-wide flow.

**F10 Settlement-aware wallet economics.** From WINDOW rows and the
per-window ledgers only. Per-window `pnl` distribution; positive-PnL window
rate (gates: m5 668/1,320, m15 287/478); winner-leg buy concentration =
`comp_winner` (winner-leg buy dollars / total buy dollars — *not* a win
rate); `pair_cost`, `sellback`, `buy_usd` distributions. Gates: `pnl` totals
exactly **$3,060.13** (m5) / **$79,163.09** (m15) and the positive-PnL counts
reproduce. Fill `usd` sums appear only in one labeled reconciliation row.

## 3. Outputs (frozen; manifest is normative)

- `outputs/factsheet_m5.md`, `outputs/factsheet_m15.md` — the reports.
- `outputs/csv/f{NN}_{market}.csv` — the 18 manifest columns exactly:
  `family, market, metric, segment_axis, segment, statistic, basis, variant,
  leg, side, unit, status, value, n_windows, n_observations,
  undefined_replicates, ci_lo, ci_hi`. Primary key = the manifest's 10
  identity columns; uniqueness gate. Closed axes: emitted rows equal the full
  manifest expansion (bidirectional gate). Rule axes (`spread_bin`,
  `prob_transition`): emitted ⊆ rule domain and support-complete. `status` ∈
  {ok, ci_unavailable, undefined}; nulls = empty string. Sort:
  bytewise-ascending UTF-8 on the primary-key columns in key order. RFC 4180,
  UTF-8 no BOM, LF. Numbers: floats via shortest round-trip repr; `Decimal`
  fixed-point, trailing zeros stripped, never exponent; negative zero
  normalized to 0; nonfinite values refuse the build.
- Deterministic pipeline `build_factsheet.py --root <POLYBOT_ROOT> --market
  {m5,m15}`; no timestamps or volatile values in deterministic outputs;
  two-run byte-identical compare gate; volatile provenance in gitignored
  `outputs/volatile/run_provenance.txt`.
- Tests: per-metric unit tests on fixtures with known answers; all F8/F10
  gates; the two-run compare; a manifest-expansion reconciliation test.

## 4. Non-claims

No venue-wide order flow, toxicity, Kyle lambda, or VPIN; no exact queue
positions; no venue tick size; no fill timing finer than one second; no
Stage 0d data; not evidence that any strategy is profitable.

## 5. Open items for this review round

1. **Both-legs-invalid count discrepancy.** My re-derivation (definition in
   audit §8: D1 deduplicated stream, D5 class-5 validity per leg) gives
   m5 46,682 / m15 35,315; #169 stated 46,783 / 35,365 (+101/+50). I do not
   pin a gate on figures I cannot reproduce: please state the counting
   definition behind the #169 figures or confirm mine; the F8 gate is pinned
   on whichever definition is ruled.
2. **Canonical fill price = exact rational `usdc_amount/shares`.** Evidence
   (audit §8): `effective_price` is float-rendered with genuine off-grid mass
   (7,225 / 5,651 rows > 1e-4 from the grid, max 0.0005), and
   `usdc/shares = effective_price` to < 1e-9 in 4,000/4,000 sampled rows.
   Confirm the canonical-price rule, or amend.
3. **Effprice cross-check threshold** 1e-9 as a counted diagnostic (not a
   gate — the equality evidence is sample-based).
4. **Non-bridging reading.** I read "do not bridge invalid states" as:
   transitions counted only for consecutive snapshot pairs whose both members
   hold valid states (an invalid snapshot breaks the pair). Confirm.
5. **The manifest wholesale**: identifier spellings, axis encodings, the CI
   eligibility set {mean, value, share}, metric-level attribute choices, and
   the support-complete rule for rule axes.
