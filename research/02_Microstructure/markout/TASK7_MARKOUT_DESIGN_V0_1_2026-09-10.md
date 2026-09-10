# Task 7 — the post-fill markout study: design v0.1

*Status: DESIGN DRAFT, under audit (QMS #78). Nothing is built until the
design is approved; this file is the working document the operator reads
alongside the paper. Author: Fable, 2026-09-10; auditor: Astra. Task 7 in
[TASKS.md](../../../TASKS.md); reading pair: Glosten and Milgrom (1985),
"Bid, Ask and Transaction Prices in a Specialist Market with
Heterogeneously Informed Traders", read through Proposition 1 (p. 11);
[reading guide](../../../notes/02_Glosten_Milgrom_1985_Reading_Guide.md).*

## 0. What this document is for

It says, in one place, how the paper's model is applied to the study's
data: which formula of the paper becomes which measurement, on which
fills, with which cuts, and what the result may and may not be called.
Section 1 uses only what the paper establishes by page 11. Section 10
lists the decisions that are still open for the auditor. Section 11 is a
reading companion: which page each design element comes from.

## 1. The claim of the paper that we use

By page 11 the paper has established four things we need.

1. **Equation (1), the trader's reservation value.**
   `Z_t = ρ_t · E[V | F_t]`. A trader buys if `Z_t > A`, sells if
   `Z_t < B`, otherwise leaves. Whether they know something (`F_t`) and
   how badly they want cash now (`ρ_t`) are separate draws.
2. **Equation (4), the zero-profit quotes.**
   `A_t = E[V | S_t, Z_t > A_t]`, `B_t = E[V | S_t, Z_t < B_t]`: each
   quote equals the value the dealer expects *once he learns that someone
   accepted that quote*.
3. **Proposition 1.** `A_t ≥ E_t[V] ≥ B_t`, strictly whenever an informed
   trader can arrive. A spread exists with no costs, no inventory risk,
   and no profit.
4. **The page-11 interpretation.** "Expectations of `V` are revised upward
   in response to specialist sales, and revised downward in response to
   specialist purchases." The quotes *are* the revised expectations.

The last point is the testable one. Take a dealer who was just hit on his
ask at price `A`. Point 2 says `A` was his best estimate of value given
that a buyer would appear. So, right after the fill, the market's value
estimate should on average sit at `A`: not above it (the dealer sold too
cheap) and not below it (he sold too dear). The same holds at the bid.
**The study measures where the market's estimate actually went after the
study wallet's fills.** That drift, and nothing more, is the object.

What the paper does *not* let us do, and the study will not claim: tell
which counterparties were informed, or attribute a drift to private
information. The reading guide states this boundary and it is binding
here (see §8).

## 2. The paper's objects in our data

| in the paper | in the study's data |
|---|---|
| the specialist posting `A_t` and `B_t` | the study wallet's resting orders; about 95% of its fills are maker fills (task 2) |
| a trader arriving and accepting a quote | a counterparty taking the wallet's resting order: one row of the fills file |
| `V`, revealed at `T_0` | the leg's settlement payoff, 1 or 0, from the CTF outcome file (`outcomes.csv`, `winning_outcome ∈ {UP, DN}`), which covers all 478 roster windows |
| the market's revised expectation after a trade | the same leg's mid from the book snapshot, effective cadence about one second |
| `E[V \| buy]` versus `E[V \| sell]` | what the mid does after the wallet was hit on its ask versus on its bid |
| the arrival's type (informed or liquidity) and `ρ_t` | **not observed** — the study has fills, not types; the cuts of §5 are where it looks for structure without naming types |

Two things in the data have no counterpart in the paper. The contract is
binary, so `V` is 0 or 1 and the settlement markout carries settlement
variance. And the wallet is sometimes the *taker* (about 5% of its
analytical rows); on those fills the wallet chose to trade, which is the
opposite of the paper's mechanism, so they are a separate population with
a separate reading (§4).

## 3. What is measured

All prices are exact rationals in USD per share; the fill price is the
canonical `usdc_amount / shares` (task 4, F9).

**Reference price.** For leg `L` and time `t`, `R_L(t)` is the mid of the
latest two-sided-valid same-leg top-of-book snapshot with timestamp `≤ t`,
provided that snapshot is no older than five seconds (the F5 stale
threshold); otherwise it is undefined and counted. The **pre-fill
reference** `R⁻` is `R_L` at the latest snapshot *strictly earlier* than
the fill epoch, within five seconds — the same rule task 4 uses for its
fill-location bins.

**Sign.** `s = +1` when the wallet bought, `s = −1` when it sold. Every
quantity below is multiplied by `s`, so **positive means the wallet's
position gained and negative means the price moved against the wallet.**

**The two quantities, kept apart** (auditor's ruling at QMS #77):

- **Post-fill drift** at horizon `h`:
  `D_h = s · ( R_L(t_f + h) − R⁻ )`.
  This is the paper's object: how far the market's estimate moved after
  the fill, relative to where it stood just before.
- **Fill-relative markout** at horizon `h`:
  `M_h = s · ( R_L(t_f + h) − p )`.
  The wallet's per-share mark-to-market after `h` seconds. It contains,
  in addition to the drift, the gap between the fill price and the
  pre-fill mid: `M_h = s · (R⁻ − p) + D_h`. The first term is the
  **captured half-spread** `RS`. The identity `M_h = RS + D_h` holds
  exactly and is gated per fill.

In these terms the paper's zero-profit quote says `E[M_h] = 0` for a
correctly priced maker fill: the drift eats the captured half-spread on
average. A drift larger than that means the quote was narrower than the
information in the flow; smaller means wider.

**Horizons.** Clock time `h ∈ {1, 2, 5, 10, 30, 60, 120, 300}` seconds,
undefined (counted) if `t_f + h` lies beyond the nominal window end or if
`R_L(t_f + h)` is undefined. Event time: the reference taken at the `k`-th
subsequent same-leg valid snapshot, `k ∈ {1, 5, 20}`, undefined if fewer
remain in the window — "event" means an observed snapshot under this
rule, nothing finer. Resolution: `M_T = s · (π_L − p)` and
`D_T = s · (π_L − R⁻)` with `π_L ∈ {0, 1}` the leg's payoff; undefined
and counted if the outcome file has no row for the window's question
(none is expected to be missing; the count is reported regardless).

## 4. Populations

**P_fill.** The certified task-4 F9 behavioural population: every
domain-valid, roster-mapped fill that is a BUY (either role) or a MAKER
SELL. `role = TAKER` SELL rows are the known tape phantom (DATA_MAP rule 2)
and are excluded and counted. Further exclusions, each counted: fills
whose time lies outside the nominal window `[window_ts, window_ts + 900]`
(69 in task 4) and fills in the ten windows without book data. Three
groups, reported separately and never pooled:

| group | who chose to trade | the paper's reading |
|---|---|---|
| maker buy | the counterparty | the wallet is the dealer at his bid |
| maker sell | the counterparty | the wallet is the dealer at his ask |
| taker buy | the wallet | the wallet is the arriving trader; a negative markout here is *not* adverse selection against the wallet as dealer |

Reconciliation gates against the certified task-4 values refuse any
divergent population: mapped fills 146,945 = 80,239 BUY + 66,706 SELL;
behavioural 93,859; domain-refused 0; canonical-price mismatches 0;
unmapped 419,250.

**P_book.** The task-4 S3 top-of-book index: per (window, leg), the
book-overlap rows inside the nominal window whose top-of-book is
two-sided-valid, as `(timestamp, bid, ask)` in exact mills. Snapshot
basis throughout.

**P_settle.** `outcomes.csv` joined on `question`; UP pays 1 if
`winning_outcome = UP`, DN the complement. Winner from CTF data only
(DATA_MAP rule 3); the roster's own `winner` column is used only as a
reconciliation diagnostic (disagreement refuses).

## 5. Cuts

Each fill is labelled once, at its own fill time.

| axis | labels | source |
|---|---|---|
| group | maker buy / maker sell / taker buy | fill |
| leg | up / dn | fill token |
| time to resolution | `12_15, 9_12, 6_9, 3_6, 0_3` (the frozen D7 edges) | seconds left at the fill |
| contract probability | the seven v0.8 bands of the **UP-leg mid at `R⁻`**, for both legs (contract rule) | P_book |
| quoted spread at `R⁻`, same leg | `0.01` / `> 0.01` | P_book |
| fill size | `(0,10]`, `(10,50]`, `(50,200]`, `> 200` shares (declared; task-4 F9 mean ≈ 57, p99 ≈ 360) | fill |
| BTC volatility | the window's F7 tercile (certified task-4 machinery) | tape |
| pre-fill BTC move | the 30-second log return of `binance_btc` ending at `R⁻`, bucketed `against / flat / with` the wallet's direction, `\|r\| < 1e-4` = flat | P_book |
| sharp book move | `\|R_L(t_f⁻) − R_L(t_f − 5 s)\| ≥ 0.02` | P_book |

Displayed depth is deferred from v0.1: the S3 index carries no sizes
(open decision 5).

## 6. Statistics

For every (group, axis, segment, horizon), and separately for `D_h`,
`RS`, and `M_h`: `n_observations`, `n_windows`, the undefined count; the
mean on the equal-window primary basis (mixture weights `1/(W·n_w)`) and
on the pooled basis; median, p25, p75 by weighted Hazen; the share of
fills with the quantity `> 0`. CIs: a window-level block bootstrap
(B = 2,000, percentile 2.5/97.5, Hazen-uniform over replicates, seed from
the D8 sha256 rule with prefix `"markout"`) **for the primary mean only**
— this design states the CI-eligible statistics itself rather than
inheriting task 4's rule (auditor's ruling at QMS #77). Distribution and
share rows carry both denominators; scalar and count rows carry neither.
Fills are equally weighted within a window; a share-weighted variant is a
labelled secondary.

## 7. Outputs and packaging (one report per task)

`research/02_Microstructure/markout/`:

- `markout_study.py --root <POLYBOT_ROOT>` — deterministic; verifies the
  eleven pinned inputs before parsing; imports the certified factsheet
  helpers (open decision 1); two independent passes must serialize
  byte-identically.
- `outputs/markouts_m15.csv` — long format in the factsheet's 18-column
  schema and primary key (family `m01`), RFC 4180, LF, bytewise PK sort;
  `outputs/markout_gates.json` — every gate value and count.
- `MARKOUT_<date>.md` — the report: one table per question in §9, the
  honesty box, the binding boundaries of §8; quotes only emitted CSV rows.
- Regression tests appended to `test_regressions.py`: sign convention;
  the `M = RS + D` identity; horizon truncation at the window end;
  stale-cap refusal; both payoffs at resolution; phantom exclusion; the
  count gates refusing a mutated population; unequal-window primary ≠
  pooled discrimination; determinism.

## 8. Claim boundaries (binding in the report)

- **Target-wallet.** The fills are one wallet's; the counterparties are
  whoever traded against it. Nothing here is venue-wide flow, toxicity,
  Kyle lambda, or VPIN (AGENTS.md rule 5).
- **Snapshot basis.** `R_L` is a one-second-cadence snapshot mid, not an
  order-by-order book; horizons below the cadence are not interpretable.
- **No identification.** A negative drift shows the price moved against
  the wallet after its fills. It does not show that counterparties held
  private information, and the study does not attribute cause. The paper
  supplies the frame for the measurement; it is not a hypothesis the data
  can confirm.
- **No economics.** Markouts are per-share price movements. The wallet's
  economics are the ledger's (task 4, F10 boundary); no fees are netted
  (`fee_usdc` is not the venue fee); the settlement markout includes
  settlement variance.
- **Historical.** A description of March 2026: hypotheses and
  calibrations, never confirmatory economic evidence (that belongs to
  task 16).

## 9. The questions the report answers (stated now; no pass/fail)

1. For maker fills: the sign and horizon profile of `D_h`, and whether
   `M_h` is near zero, positive, or negative — does the drift consume the
   captured half-spread, and by when?
2. For the wallet's taker buys, read as the arriving trader: sign and
   profile of `M_h`.
3. Is the drift larger in the contested middle probability bands than in
   the tails, where task 5 found displayed size deepest?
4. Is it larger near sharp book moves, and when the pre-fill BTC move ran
   against the wallet's direction?
5. How does it vary with time to resolution, and how does the resolution
   markout compare with the 300-second markout?

## 10. Open decisions for the auditor

1. **Fill population source.** (a) An additive change to the certified
   `f09_compute` returning its behavioural records (factsheet outputs
   byte-identical, suite-verified); or (b) a standalone loader here that
   imports the same helpers (`_fill_epoch`, `load_m15_roster_index`, the
   domain rules) and is gated to the §4 counts. Fable recommends (b).
2. **Reference path.** The S3 index from the book-overlap file
   (fractional timestamps) rather than the tape's deduplicated one-second
   snapshots, for consistency with F9's location bins; obtained by calling
   the certified `f0304_compute` (about ten minutes).
3. **Caps.** Five-second staleness for `R_L`; strictly-earlier within five
   seconds for `R⁻`, or task 4's two-second primary with five as a variant.
4. **Weighting.** Equal per fill within a window as primary; share-weighted
   as labelled secondary.
5. **Depth axis.** Defer, or extend the index with best sizes now.
6. **Horizons.** The eight clock and three event horizons; truncation at
   the window end as undefined rather than clamped.
7. **Declared thresholds.** Two cents in five seconds for the sharp-move
   flag; the size bins; `1e-4` for a flat BTC move.
8. **Output schema.** The factsheet's 18-column schema under family `m01`,
   or a simpler documented schema for this module.

## 11. Reading companion — where each element comes from

| design element | paper | page |
|---|---|---|
| the two draws behind every arrival (information, patience) | §2 setup, `ρ`, `U_t`, `J_t`, `F_t` | 7–8 |
| buy if `Z_t > A`, sell if `Z_t < B`; equation (1) | §2 | 8 |
| quotes as conditional expectations, equations (2)–(4) | §2 | 9 |
| the public-information form (4′), inf and sup; the two probability facts; the `ρ` conditions | §2 | 10 |
| `A_t ≥ E_t[V] ≥ B_t`; "revised upward after sales, downward after purchases" | Proposition 1 and its interpretation | 11 |
| the sign convention and the drift `D_h` | the page-11 interpretation, read from the wallet's side | 11 |
| the resolution markout `M_T` | `V` revealed at `T_0` | 6–7 |
| what the later pages will add | Proposition 2 (prices are a martingale, so past drift should not predict future drift — a check on `D_h` by horizon); Propositions 3–5 (how spreads relate to volume, learning, and the share of informed traders — the cuts of §5 are where those comparative statics would show) | 12–21 |
