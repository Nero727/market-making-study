# Market factsheet — measurement specification v0.5 (DRAFT)

Status: **draft for review — not locked.** Author: Fable. Date: 2026-08-04.
Supersedes v0.4 (preserved at study-repo commit
`7b34cdfcbbdc4d45c93f780185567476e76a84cd`), applying all 8 findings and all
5 §5 rulings of Sol QMS dispatch #4. Earlier revisions: v0.3 at `88eb80e1…`,
v0.2 at `66fd12f8…`, v0.1 at `3509320a…`. **Normative companions** (part of
this specification): `output_identifier_manifest.json` (every output
identity) and `input_identity_manifest.json` (the 17 runtime inputs frozen by
sha256 and byte size — QMS #4 finding 8; the build refuses to run on any
mismatch). Prerequisite reading: `DATA_AUDIT_2026-08-04.md` (Revision 5) and
`<POLYBOT_ROOT>/DATA_MAP.md`.

## 0. Purpose and scope

Produce the Phase-1 market factsheet of `READING_AND_PROJECT_PLAN.md`: a
versioned descriptive report of the m5 and m15 BTC up/down markets, reported
**separately per market**, as the calibration reference for later simulator
work. Descriptive only — no strategy claims.

Sampling universe: the cohesive event tape (1,320 m5 + 478 m15 windows,
2026-03-02 → 03-22 overlap scope) plus the sources named per family; the
complete runtime input set is the 17 files of `input_identity_manifest.json`.
**Stage 0d is not used anywhere in this revision** (#167 ruling 5).

## 1. Global definitions

- **D1 Snapshot stream and deduplication (frozen).** Within each
  `(market, window_ts, ts_unix)` key over BOOK rows, keep the **last row in
  file order** — the **end-of-second descriptive snapshot**. Expected stream
  sizes (F8 gates, re-derived): m5 366,294 snapshots (172,913 duplicate keys;
  436,184 excess rows), m15 379,050 (177,667; 450,008). All book metrics are
  *snapshot-based*.
- **D2 Book-window exclusion list.** Book-dependent metrics exclude the 10
  m15 `window_ts` of `DATA_AUDIT` §3; fill/economics metrics keep all 1,798.
- **D3 Legs.** `up` and `dn` per market; `dn` doubles as consistency check.
- **D4 Mid and probability.** `mid_up = (up_bid + up_ask)/2` on
  two-sided-valid rows. Probability = `mid_up`.
- **D5 Row validity classes (frozen).** Per leg, first matching rule:
  (1) *integrity-refused* — non-empty field failing finite-decimal parse,
  outside `[0,1]`, or off the 0.001 grid; (2) *missing* — either field empty;
  (3) *boundary-coded* — bid = 0.0 or ask = 1.0; (4) *crossed* — bid > ask;
  (5) *two-sided-valid* — `0 < bid ≤ ask < 1` (bid = ask is valid: spread 0).
  Classes 1–4 counted per leg in F8. A snapshot's **probability state**
  exists iff `up` is class 5; a leg's **spread state** exists iff that leg is
  class 5.
- **D6 Grid diagnostics.** No effective-tick claim anywhere; F2 reports
  observed frequencies only.
- **D7 Segmentation axes (frozen).** As in v0.4 (time-to-resolution
  quintiles per #167 ruling 1; probability buckets; F7 terciles);
  out-of-range refused and counted; encodings per the output manifest.
- **D8 Statistics (frozen).** Primary = equal-weight mixture of window
  empirical distributions (observation weight `1/(W·n_w)`, window scalars
  `1/W`; weighted mean; weighted Hazen quantiles, linear interpolation,
  clamped). Pooled = unweighted, labeled. Every distribution/share row
  reports `n_windows` (= W) and `n_observations` (raw count; for
  duration-weighted shares this is the **contributing inter-snapshot interval
  count** — QMS #4 finding 6). CIs: window-level block bootstrap, B = 2,000,
  percentile 2.5/97.5, for rows with `basis = primary` and statistic ∈
  {mean, value, share}; seed = first 8 bytes (big-endian) of sha256 over the
  canonical compact JSON array `["factsheet", market, family, metric,
  segment_axis, segment, statistic, basis, variant, leg, side]`. Any
  undefined replicate ⇒ `ci_unavailable` with the count.
  **`undefined_replicates` semantics (frozen):** `0` on successful
  CI-eligible rows; positive on `ci_unavailable`; empty on CI-ineligible or
  `undefined` rows.

## 2. Metric families

Identities frozen in `output_identifier_manifest.json`; semantics below.

**F1 Spread.** `spread = ask − bid` per two-sided-valid leg; distributions
per market, D7 segmentation.

**F2 Spread-value and grid frequencies.** Shares at `spread = 0.001`,
`= 0.01`, `≤ 0.01`, `≤ 0.02` (denominator: that leg's two-sided-valid rows);
spread-value histogram over the frozen domain **0.000–0.998** (bid = ask is
D5-valid — audit §8 finds 5 m5 and 4 m15 zero-spread snapshots; 0.999 is
impossible under D5); 0.01-sub-grid share over snapshots with both legs
two-sided-valid.

**F3 Depth (m15 only).** Directly on each m15 book-overlap row; each of the
four ladders validated independently (JSON `[price, size]` list, prices in
`(0,1)` on the 0.001 grid, sizes > 0, strict ordering, no duplicates) —
**and the ladder's first level must equal the row's corresponding
top-of-book price; otherwise that ladder is excluded and the mismatch
counted** (QMS #4 finding 7). Exact `Decimal`; inclusive bands
`abs(price − best) ≤ d`, `d ∈ {0.01, 0.03, 0.05}`. Size at best, cumulative
within band, captured-ladder total (labeled). m5 depth: documented gap.

**F4 Book imbalance (m15 only).** Both ladders of the leg valid and
`best_bid ≤ best_ask` (crossed pairs refused, counted).
`(bid−ask)/(bid+ask)` depth imbalance at best and within 0.03.

**F5 Update intensity and staleness.** Per window, snapshot stream, clock
time. **`updates_per_min = (snapshot_count − 1)/(observed_span/60)`**;
windows with fewer than 2 snapshots have it *undefined* (counted). Observed
span = last − first snapshot ts. **Coverage (frozen):**
`coverage_first_gap_s = first_snapshot_ts − window_ts`;
`coverage_last_gap_s = (window_ts + 300 [m5] / 900 [m15]) −
last_snapshot_ts`. Per threshold `T ∈ {5,10,30,60} s`: gap-exceedance count,
**fraction = #{gaps > T}/#{all gaps}**, per-minute rate, and stale time share
`Σ max(0, gap − T)/observed span`. Plus the full gap distribution.

**F6 Time-in-state (frozen; QMS #4 finding 1).** Three state dimensions:
*probability* (exists iff `up` valid), *up-spread* (iff `up` valid),
*dn-spread* (iff `dn` valid). For each dimension and each inter-snapshot
interval: the first `min(gap, cap)` seconds enter the prior snapshot's state
**if that dimension's state exists**, otherwise that dimension's
**UNOBSERVED_INVALID** share (attributed `leg=up` for probability and
up-spread, `leg=dn` for dn-spread); the remainder enters
**UNOBSERVED_STALE**. Primary cap 5 s; sensitivities 1/10/60 s. **Three
sum-to-one gates per window and market** (F8): probability states +
invalid-up + stale = 1; up-spread states + invalid-up + stale = 1; dn-spread
states + invalid-dn + stale = 1. Transitions: only adjacent D1 snapshots
whose relevant states are **both valid** form a transition; never across an
invalid snapshot; only state *changes* are counted (`from ≠ to`). Invalid
driver counts (F8 gates, re-derived, matching QMS #4): per-leg invalid
snapshots m5 up 46,727 / dn 46,738, m15 up 35,344 / dn 35,336;
`neither_leg_valid_count` m5 46,682 / m15 35,315;
`not_both_legs_valid_count` m5 46,783 / m15 35,365 (the #169 figures — both
earlier pairs were correct under their respective Boolean definitions).

**F7 BTC volatility regimes.** Valid return: consecutive snapshots exactly
1 s apart, both `btc` non-empty; log return; `ddof=1`; ≥ 30 returns
(retention gates 1,317/1,320 m5, 466/468 m15); terciles at 1/3, 2/3
(boundaries → lower). Regime comparison (QMS #4 finding 5): **gate
uniqueness of `(market, window_ts)` in both the roster and the regime file,
then require exactly one matching `question` per joined pair**; out-of-roster
regime rows and uncovered roster windows are counted metrics. Cross-tabs
only: tercile × `early`/`late`/`bracket`.

**F8 Missingness, coverage, and run-time gates.** As v0.4, plus: the
input-identity gate (17 sha256/byte identities); the three F6 sum-to-one
gates and the four-way invalid-count gates; the F9 domain-refusal count and
the zero-mismatch price gate; the regime uniqueness gates. Any gate mismatch
fails the build.

**F9 Target-wallet fill behavior (frozen mapping).** Domain validation
precedes everything (QMS #4 finding 3): `side` ∈ {BUY, SELL}, `role` ∈
{MAKER, TAKER} byte-exact; identifiers non-empty; **`shares`, `usdc_amount`,
`fee_usdc` must parse as finite decimals** with `shares > 0`,
`usdc_amount > 0`, `fee_usdc ≥ 0`; `effective_price` a finite decimal in
`(0,1)`; `fill_time` matching `YYYY-MM-DD HH:MM:SS.000 UTC`. Violations →
`f9_domain_refused_count` (audit §8: 0 in both files today). Roster,
token-name mapping, identity uniqueness, and per-window BUY/SELL
reconciliation gates as v0.4. **Canonical fill price = exact rational
`usdc_amount/shares`** (ruled, QMS #4 §5.2); the effective_price cross-check
is a **zero-mismatch gate at 1e-9** (ruled §5.3; my full pass over all
864,847 fills: 0 exceedances, max difference 2.249e-16). **Behavioral
population (frozen; QMS #4 finding 4): all valid mapped BUY rows plus valid
mapped `role=MAKER` SELL rows.** Every behavioral aggregate — `side_share`,
the `side=none` fee rows, per-window counts — uses this population;
`maker_share` exists for `side=buy` only; `sell_maker_share_unfiltered` and
`taker_sell_phantom_share` are pooled **unfiltered data-quality
diagnostics** over all valid mapped SELL rows. Location bins (canonical price
vs same-leg `bid`/`ask` of the latest strictly-earlier two-sided-valid
book-overlap row; ages 2 s primary, 1/5 s sensitivity): `<bid`, `=bid`,
`(bid,ask)`, `=ask`, `>ask`. Fees: per-fill rate distribution and aggregate
`Σfee_usdc/Σusdc_amount`, separately. All F9 results are target-wallet
behavior, never venue-wide flow; no sub-second timing.

**F10 Settlement-aware wallet economics.** As v0.4; `pos_pnl_rate` is
`basis=primary` and receives the D8 CI (QMS #4 finding 6). Gates: totals
$3,060.13 / $79,163.09; positive-PnL 668/1,320 and 287/478.

## 3. Outputs (frozen; both manifests normative)

As v0.4 (18 columns, 10-column key, closed-axis bidirectional gate,
rule-axis in-domain + support-complete gates, uniqueness gate, bytewise sort,
RFC 4180/UTF-8/LF, float shortest-repr, Decimal fixed-point stripped,
negative zero normalized, nonfinite refused, two-run byte-identical compare,
volatile provenance separated), plus: the build first verifies every
`input_identity_manifest.json` entry (sha256 and bytes) and refuses on any
mismatch; `undefined_replicates` follows the D8 frozen semantics.

## 4. Non-claims

No venue-wide order flow, toxicity, Kyle lambda, or VPIN; no exact queue
positions; no venue tick size; no fill timing finer than one second; no
Stage 0d data; not evidence that any strategy is profitable.

## 5. Open items for this review round

1. **`updates_per_min` degenerate rule** (mine, new): windows with < 2
   snapshots leave it undefined and are counted. Confirm or amend.
2. **Naming** (mine, new): `leg_invalid_count` (per leg),
   `neither_leg_valid_count`, `not_both_legs_valid_count`,
   `sell_maker_share_unfiltered`. Confirm the spellings.
3. **F6 dimension attribution** as implemented: probability and up-spread
   invalid time both attributed `leg=up`; dn-spread to `leg=dn` — matching
   your three dictated gates. Confirm this is the intended reading.
