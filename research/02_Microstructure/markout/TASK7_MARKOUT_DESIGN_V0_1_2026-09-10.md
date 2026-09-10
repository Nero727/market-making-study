# Task 7 — the post-fill markout study: design v0.1

*Status: DESIGN DRAFT, revision 1 (the QMS #78 findings and rulings
applied), under audit for confirmation. **Approval certifies this design
document only; implementation requires a separate operator decision.**
This file is the working document the operator reads alongside the
paper. Author: Fable, 2026-09-10; auditor: Astra. Task 7 in
[TASKS.md](../../../TASKS.md); reading pair: Glosten and Milgrom (1985),
"Bid, Ask and Transaction Prices in a Specialist Market with
Heterogeneously Informed Traders", read through Proposition 1 (statement
at the bottom of p. 10; proof and interpretation on p. 11);
[reading guide](../../../notes/02_Glosten_Milgrom_1985_Reading_Guide.md).*

## 0. What this document is for

It says, in one place, how the paper's model motivates a set of
measurements on the study's data: which pages of the paper motivate which
definition, on which fills, with which cuts, and what the result may and
may not be called. Section 1 uses only what the paper establishes by page
11. The formulas in §3 are **our definitions, motivated by pages 9–11**;
they are not formulas the paper establishes. Section 10 records the
auditor's rulings on the design choices. Section 11 is a reading companion.

## 1. What the paper establishes by page 11, and what we take from it

1. **Equation (1), the trader's reservation value.**
   `Z_t = ρ_t · E[V | F_t]`. A trader buys if `Z_t > A`, sells if
   `Z_t < B`, otherwise leaves. `F_t` is what the trader knows; `ρ_t` is
   their weight on future value against cash now. The paper assumes
   (p. 10, conditions (i) and (ii)) that `ρ_t` carries no information about
   `V` and none about the trader's own opinion of `V`; it explicitly
   allows `ρ` to have different distributions for informed and uninformed
   traders (p. 8), so patience and type are not assumed to be independent
   draws — only patience and *information* are separated.
2. **Equation (4), the zero-profit quotes.**
   `A_t = E[V | S_t, Z_t > A_t]`, `B_t = E[V | S_t, Z_t < B_t]`: each
   quote equals the dealer's expectation of `V` given his own information
   and the event that the quote is accepted. The dealer earns zero
   expected profit **conditional on each trade direction** — on purchases
   and on sales separately (p. 9).
3. **Proposition 1.** `A_t ≥ E_t[V] ≥ B_t`. The inequalities are strict
   under the proposition's stated positive-probability conditions
   (`P{Z_t > E_t[V], E_t[V | F_t] > E_t[V]} > 0` and its mirror for
   sells) — not merely because an informed trader could arrive.
4. **The page-11 interpretation.** "Expectations of `V` are revised upward
   in response to specialist sales, and revised downward in response to
   specialist purchases," because the quotes are the revised expectations
   and transaction prices are public.

**What we take from this.** The model gives a reason to ask a question of
the data: *after the study wallet's resting order was hit, how did an
observable reference price move?* That is the whole of what the model
contributes here.

**What we do not take from it.** Equation (4) is a statement about the
dealer's conditional expectation of `V`. It does not predict where the
midpoint of this order book will be at any horizon after a fill, under
any weighting, with the observation gaps our snapshots have. The study
therefore makes no prediction that a markout "should" be zero or that a
drift measures how much information a quote "covered". It describes
fill-conditioned movements of a reference price; the model motivates
asking about them. The midpoint used below is an **observable
reference-price proxy**, not the market's expectation.

## 2. The paper's objects in our data

| in the paper | in the study's data |
|---|---|
| the specialist posting `A_t` and `B_t` | the study wallet's resting orders; 94.98% of task 2's analytical fill rows (350,409 of 368,937) have the wallet on the maker side |
| a trader arriving and accepting a quote | a counterparty taking the wallet's resting order: one row of the fills file |
| the arriving trader | also the wallet itself on its taker buys (4,794 of the 93,859 behavioural fills): those fit the arriving-trader side of the model and are read that way |
| `V`, revealed at `T_0` | the leg's settlement payoff, 1 or 0. The paper allows any nonnegative random value (pp. 6–7); binary settlement is this study's specialization |
| the market's revised expectation after a trade | **no direct counterpart.** The proxy is the same leg's snapshot mid, effective cadence about one second |
| the arrival's type and `ρ_t` | not observed. The cuts of §5 are where the study looks for structure without naming types |

## 3. What is measured (our definitions, motivated by pp. 9–11)

All prices are exact rationals in USD per share; the fill price `p` is
the canonical `usdc_amount / shares` (task 4, F9).

### 3.1 The reference rows and their timing rules

The book source is task 4's S3 index: per (window, leg), the book-overlap
rows inside the nominal window `[window_ts, window_ts + 900]` whose
same-leg top of book is two-sided-valid, as `(timestamp, bid, ask)` in
exact mills. On top of the index, this design fixes the rules the index
itself does not:

- **Ties.** Rows sharing a timestamp collapse to one row if their quotes
  are identical. If they conflict, that timestamp is *ambiguous*: it is
  refused for reference use and counted.
- **Carry.** The latest valid row at or before a time is used even if
  invalid (one-sided or empty) rows occurred after it — task 4's
  latest-valid convention, retained and disclosed.
- **Pre-fill reference.** `τ⁻` is the timestamp of the latest valid row
  *strictly earlier* than the fill epoch `t_f`, with `t_f − τ⁻ ≤ 2 s`
  (primary; a 5 s variant is reported as a sensitivity). `R⁻` is the mid
  at `τ⁻`. Otherwise undefined, counted.
- **Post-fill reference at clock horizon `h`.** `R_L(t_f + h)` is the mid
  of the latest valid row with timestamp `≤ t_f + h` and age `≤ 5 s` (a
  declared convention, not an accuracy claim). If that row's timestamp is
  `≤ t_f`, the as-of match has **reused a pre-fill observation**: the value
  is used, flagged, and the share of such cases is reported per horizon,
  because it is not an observed post-fill update. Undefined, counted, if
  `t_f + h` exceeds the window end or no row lies within the cap. Observed
  reference ages (median, p90) are reported per horizon.
- **Event horizon `k`.** The reference is the `k`-th valid row (after tie
  collapse) with timestamp *strictly greater* than `t_f`; the elapsed time
  `t_k − t_f` is reported per `k` (median, p90). Undefined, counted, if
  fewer than `k` such rows remain before the window end.
- **Resolution.** `π_L ∈ {0, 1}` from `outcomes.csv`: UP pays 1 if
  `winning_outcome = UP`, DN the complement. Gates, each refusing the run:
  every roster question has exactly one outcome row; the label is in
  `{UP, DN}`; the payout pair is consistent with the label; the roster's
  own `winner` column agrees. A missing join refuses (none is expected;
  the count is reported regardless).

Horizons: clock `h ∈ {1, 2, 5, 10, 30, 60, 120, 300}` seconds; event
`k ∈ {1, 5, 20}`; and resolution.

### 3.2 The quantities

`s = +1` when the wallet bought, `s = −1` when it sold. `l = +1` for the
UP leg, `l = −1` for DN.

| symbol | definition | reads as |
|---|---|---|
| `G` | `s · (R⁻ − p)` | **signed fill-to-pre-fill-reference gap**: where the fill price sat relative to the last reference before it |
| `D_h` | `s · (R_L(t_f + h) − R⁻)` | **post-fill drift**: how the reference moved from its pre-fill value |
| `M_h` | `s · (R_L(t_f + h) − p)` | **fill-relative markout**: the reference after `h`, relative to the fill price |
| `D_T` | `s · (π_L − R⁻)` | drift to settlement |
| `M_T` | `s · (π_L − p)` | markout to settlement |

The identity `M_h = G + D_h` holds exactly where all three are defined
and is gated per fill. `G` is *not* called a captured half-spread: a
stale reference, an off-touch execution, or a taker fill need not
produce half the contemporaneous quoted spread, and "captured" would
claim execution economics this comparison does not establish.

**Reading the signs.** Positive `D_h` means the reference moved in the
wallet's favour *from where it stood before the fill*. Positive `M_h`
means the wallet's position is worth more than it paid *relative to the
fill price*. The two can have opposite signs. A hypothetical example: a
maker buy at 0.49 when the pre-fill mid is 0.50, and the mid five seconds
later is 0.495. Then `G = +0.01` (bought below the reference),
`D_5 = −0.005` (the reference fell), `M_5 = +0.005` (still ahead of the
fill price).

### 3.3 Availability, per quantity

Each quantity has its own eligible set; nothing is thrown away wholesale:

| quantity | needs | does not need |
|---|---|---|
| `M_T` | the fill and the payoff | any book row |
| `G`, `D_h`, `D_T` | `R⁻` | — |
| `M_h` | the post-fill reference | `R⁻` |

The identity is gated only where `G`, `D_h`, `M_h` all exist. Decomposition
comparisons are reported on that **common eligible set**; means computed
on different eligible sets are never equated. Horizon comparisons are
reported two ways: horizon-specific coverage (each horizon on its own
eligible set) and a **common-population comparison** on the fills eligible
at every clock horizon — noting that the 300-second set excludes late
fills that remain eligible at settlement.

## 4. Populations

**Step 1 — the certified base.** The task-4 F9 behavioural population is
reconstructed and gated *before* any task-7 exclusion: mapped fills
146,945 = 80,239 BUY + 66,706 SELL; behavioural 93,859; domain-refused 0;
canonical-price mismatches 0; unmapped 419,250. Behavioural = every
domain-valid, roster-mapped BUY (either role) plus every MAKER SELL;
`role = TAKER` SELL rows are the known tape phantom (DATA_MAP rule 2),
excluded and counted. Any divergence refuses the run.

**Step 2 — task-7 exclusions, counted, then metric-specific eligibility.**
The 69 behavioural fills outside the nominal window are excluded from
every quantity (their time to resolution is undefined). The ten windows
without book data (the frozen D2 set) hold 1,617 behavioural fills
(1,172 maker buys, 318 maker sells, 127 taker buys): they remain eligible
for `M_T` and are absent only from book-dependent quantities, per §3.3.
The task-7 population is therefore *not* the certified F9 population; it
is derived from it under stated rules.

**Groups**, before task-7 exclusions (re-derived from the pinned fills file
on 2026-09-10, matching the auditor's independent count):

| group | count | who chose to trade | the paper's reading |
|---|---:|---|---|
| maker buy | 75,445 | the counterparty | the wallet is the dealer at his bid |
| maker sell | 13,620 | the counterparty | the wallet is the dealer at his ask |
| taker buy | 4,794 | the wallet | the wallet is the arriving trader |

Groups are reported separately and never pooled. A negative markout on a
taker buy is the arriving trader's experience, not adverse selection
against the wallet as dealer.

## 5. Cuts

Each fill is labelled once, at its own fill time. Boundary equality is
stated for every threshold.

| axis | labels | rule |
|---|---|---|
| group | maker buy / maker sell / taker buy | fill |
| leg | up / dn | fill token |
| time to resolution | `12_15, 9_12, 6_9, 3_6, 0_3` | seconds left at the fill, the frozen D7 edges |
| contract probability | the seven v0.8 bands of the **UP-leg mid** | for both legs (contract rule); the UP-leg row is the latest UP-valid row with timestamp `≤ τ⁻` within the same 2 s cap; undefined otherwise |
| quoted spread at `τ⁻`, same leg | `< 0.01` / `= 0.01` / `> 0.01` / undefined | exhaustive |
| fill size (shares) | `(0, 10]`, `(10, 50]`, `(50, 200]`, `(200, ∞)` | upper bounds inclusive; declared bins. For scale, task 4's F9 primary means are 56.61 (UP buys), 56.85 (DN buys), 65.35 (UP sells), 65.84 (DN sells), and the primary p99 values lie between 354 and 365 shares |
| BTC volatility | the window's F7 tercile | certified task-4 machinery |
| pre-fill BTC move | `with` / `flat` / `against` / undefined | see below |
| sharp book move | yes / no / undefined | `\|R_L(τ⁻) − R_L(τ⁻ − 5 s)\| ≥ 0.02`, inclusive, the earlier value by the same as-of rule with the same 5 s cap |

**BTC series.** The S3 index carries no BTC prices, so a separate
per-window series is built from the same book-overlap rows: `binance_btc`
where it is a positive finite number, with the tie rule of §3.1. `b(τ)` is
the latest value with timestamp `≤ τ` and age `≤ 5 s`. The pre-fill move
is `r = ln( b(τ⁻) / b(τ⁻ − 30 s) )`, and the directional alignment is
`a = s · l · r`, so that positive `a` means BTC had moved in the direction
that favours the wallet's position: `with` if `a > 1e-4`, `against` if
`a < −1e-4`, `flat` if `|a| ≤ 1e-4`; undefined and counted if either
endpoint is missing.

Displayed depth is deferred (ruling 5).

## 6. Statistics

**Cell.** A cell is one combination of (group, leg, quantity, horizon type,
horizon value, segment axis, segment, reference variant). Leg is always
retained in the key. The reference variant is `age2` (primary) or `age5`.

**Eligible set and denominators.** The cell's eligible set is the fills in
that group, leg, and segment for which the quantity is defined (§3.3).
`W` is the number of windows with at least one eligible fill; `n_w` is
the number of eligible fills in window `w`; `n = Σ n_w`. Both are
reported on every distribution and share row; scalar and count rows
carry neither. The undefined count of a cell is the number of fills of
that group, leg, and segment for which the quantity is undefined.

**Bases.** Primary = the equal-window mixture: each fill carries weight
`1 / (W · n_w)`; the primary mean is `Σ_w (1/W) · (Σ_i x_i / n_w)`;
primary quantiles (median, p25, p75) are weighted Hazen quantiles with
those weights; the primary positive share is the mixture-weighted share
of fills with `x > 0`. Pooled = uniform weights over the `n` fills, Hazen
with uniform weights. Secondary weighting: share weights normalized
within each contributing window, then windows equally weighted; any
globally share-weighted figure, if reported, is labelled as such.

**Empty and small cells.** An empty eligible set gives status `undefined`
(no value). A cell with `W < 2` carries a value but no interval, status
`ci_unavailable`.

**Intervals.** CI-eligible statistics: the **primary mean** of each
quantity, in cells with `W ≥ 2`. Window-level block bootstrap, B = 2,000
replicates of the equal-window mean over resampled windows, percentile
2.5/97.5 by Hazen-uniform over the replicates. Seed: the first eight
bytes, big-endian, of sha256 over the canonical compact JSON array
`["markout", group, leg, quantity, horizon_type, horizon_value,
segment_axis, segment, basis, reference_variant, statistic]` encoded
UTF-8 (fields in that order, strings; horizon value as a string). The
intervals are **pointwise exploratory summaries**: no simultaneous
inference across cuts is claimed, and clustering by window does not
remove dependence between windows.

## 7. Prospective artifacts (none exists; listed so the reader knows the shape)

If implementation is later authorized, `research/02_Microstructure/markout/`
would hold:

- `markout_study.py --root <POLYBOT_ROOT>` — deterministic; verifies the
  eleven pinned inputs before parsing; obtains the fill population by
  minimally exposing F9's validated behavioural records from the certified
  factsheet builder, with the factsheet outputs required unchanged and
  regression-checked (ruling 1); obtains the book index from the certified
  S3 stage; two independent passes must serialize byte-identically.
- `outputs/markouts_m15.csv` — a task-specific schema (ruling 8):
  columns `group, leg, quantity, horizon_type, horizon_value, segment_axis,
  segment, basis, reference_variant, statistic, value, n_windows,
  n_observations, undefined_count, ci_lo, ci_hi, status`; primary key =
  the first ten; `status ∈ {ok, undefined, ci_unavailable}` with the
  semantics of §6; RFC 4180, LF, bytewise key sort.
- `outputs/markout_gates.json` — every gate value and count, including the
  pre-fill-reuse shares and reference ages of §3.1.
- `MARKOUT_<date>.md` — the report: one table per question in §9, the
  honesty box, the binding boundaries of §8; quotes only emitted rows.
- Regression tests: sign convention; the identity on the common set;
  truncation at the window end; stale-cap refusal; pre-fill-reuse
  flagging; tie refusal; both payoffs at resolution; phantom exclusion;
  the outcome gates refusing a duplicated or mislabelled row; the count
  gates refusing a mutated population; unequal-window primary ≠ pooled;
  determinism.

## 8. Claim boundaries (binding in any report)

- **Target-wallet.** The fills are one wallet's; the counterparties are
  whoever traded against it. Nothing here is venue-wide flow, toxicity,
  Kyle lambda, or VPIN (AGENTS.md rule 5).
- **Snapshot basis, proxy reference.** `R_L` is a one-second-cadence
  snapshot mid used as an observable proxy; it is not the market's
  expectation and not an order-by-order book; horizons below the cadence
  are not interpretable.
- **No identification, no prediction.** A negative drift shows the
  reference moved against the wallet after its fills. It does not show
  that counterparties held private information, does not attribute cause,
  and is not the test of a prediction the paper makes about this market.
- **No economics.** These are per-share price movements. The wallet's
  economics are the ledger's (task 4, F10 boundary); no fees are netted
  (`fee_usdc` is not the venue fee); the settlement quantities include
  settlement variance.
- **Historical.** A description of March 2026: hypotheses and
  calibrations, never confirmatory economic evidence (that belongs to
  task 16).

## 9. The questions the report would answer (stated now; descriptive; no pass/fail)

1. For maker buys and maker sells: the sign and horizon profile of `D_h`
   and of `M_h`, and how `G` compares with `D_h` on the common set.
2. For the wallet's taker buys, read as the arriving trader: the same.
3. Do the profiles differ between the contested middle probability bands
   and the tails, where task 5 found displayed size deepest?
4. Do they differ near sharp book moves, and by the pre-fill BTC alignment?
5. How do they vary with time to resolution, and how do `M_T` and `D_T`
   compare with the 300-second quantities on the common population?

## 10. Rulings recorded (QMS #78)

| question | ruling |
|---|---|
| 1. fill population source | (a): minimally expose F9's validated behavioural records; factsheet outputs unchanged and regression-checked. Count equality alone does not establish population identity. |
| 2. reference path | the S3 index, with the tie, validity, and timing rules of §3.1 |
| 3. caps | 2 s pre-fill primary, 5 s sensitivity; 5 s future cap as a declared convention with reference ages and pre-fill reuse disclosed |
| 4. weighting | equal-fill-within-window primary; share weights normalized within window then windows equal; global share weighting labelled separately |
| 5. depth axis | deferred |
| 6. horizons | the proposed sets; nominal-end truncation as undefined; settlement valued separately; event rules and coverage comparisons as in §3 |
| 7. thresholds | accepted as declared exploratory choices, not paper-derived or calibrated; boundary equality defined in §5 |
| 8. output schema | task-specific schema of §7; the factsheet key is not overloaded |

Open: nothing in the design. Implementation remains a separate operator
decision.

## 11. Reading companion — where each element comes from

| design element | paper | page |
|---|---|---|
| the trader's information `F_t` and patience `ρ_t`; `ρ` may differ by type | §2 setup | 7–8 |
| buy if `Z_t > A`, sell if `Z_t < B`; equation (1) | §2 | 8 |
| quotes as conditional expectations; zero expected profit per direction; equations (2)–(4) | §2 | 9 |
| the public-information form (4′); the two probability facts; the two `ρ` conditions | §2 | 10 |
| Proposition 1: statement | §2 | 10 (bottom) |
| Proposition 1: proof and the "revised upward after sales, downward after purchases" interpretation | §2 | 11 |
| the sign convention, `G`, `D_h`, `M_h`, and the settlement quantities | our definitions, motivated by pp. 9–11 | — |

Later propositions are outside this document's scope.
