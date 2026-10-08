# TASKS.md — the authoritative task table

*One row per planned research or engineering task: what it asks, which
reading it pairs with, where its answer lives, and where it stands. Analysis
outcomes are self-contained, human-readable MD reports with a rerunnable
script beside them; task 3's outcome is an approved specification/manifest
package. Status: ✅ done & audited · 🔨 in progress · 🗓 planned.*

*Updated 2026-09-10. **Scope: the study is m15-only** (operator directive
2026-08-08); historical artifacts retain their m5 content. Curriculum details:
[READING_AND_PROJECT_PLAN.md](READING_AND_PROJECT_PLAN.md). Working log:
[PROGRESS.md](PROGRESS.md).*

| # | Task | Reading | Outcome | Status |
|---|---|---|---|---|
| 1 | Market categorisation — how do the m15 windows behave? | Harris chs. 1–10 | [Report](research/01_Foundation/market_categorisation/MARKET_CATEGORISATION_M15_2026-08-09.md) · [scripts](research/01_Foundation/market_categorisation/) | ✅ *(supporting result for task 4)* |
| 2 | Market-structure characterisation — what kind of market is this? (CLOB, session, fees, participants, MM feasibility) | Harris chs. 3–7 | [Report](research/01_Foundation/market_structure/MARKET_STRUCTURE_2026-08-05.md) · [scripts](research/01_Foundation/market_structure/) | ✅ *(supporting result for task 4; rev. 3 certified QMS #40, rev. 4 March fee schedule certified QMS #44)* |
| 3 | Factsheet measurement contract — frozen metric definitions, manifests, input pins | Harris chs. 1–10 (method) | [Spec v0.8 (controlling, m15)](research/01_Foundation/measurement_contract/FACTSHEET_SPEC_V0_8_2026-08-10.md) · [manifests](research/01_Foundation/measurement_contract/) | ✅ |
| 4 | **m15 market factsheet** — the Phase-1 deliverable: tested pipeline + versioned report of spreads, depth, staleness, missingness, wallet economics *(contract v0.8, m15-only)* | Harris first-pass selections (chs. 1–2, 4–6, 8–10, 13–14, 19, 21, 27) | [Report](research/01_Foundation/market_factsheet/outputs/factsheet_m15.md) · [pipeline](research/01_Foundation/market_factsheet/build_factsheet.py) · [csv outputs](research/01_Foundation/market_factsheet/outputs/csv/) | ✅ certified (QMS #75, 2026-08-23) |
| 5 | Spread & depth study — what does the $0.01 spread compensate; how do the m15 ladders behave? | Harris chs. 13–14 *(reading next)* | [Report](research/01_Foundation/spread_depth/SPREAD_DEPTH_2026-08-06.md) · [script](research/01_Foundation/spread_depth/spread_depth_study.py) | ✅ *(rev. 5 sub-cent-by-band extension certified QMS #49; rev. 4 m15-only certified QMS #47)* |
| 6 | **MM-feasibility assessment** — what do the study's certified m15 results currently establish about structural feasibility, favourable and unfavourable historical findings, remaining unknowns, and the measurements required to evaluate the economics? Uses study-certified outputs only, with numeric claims re-derived from the underlying certified artifacts; explicitly *not* an EV or go/no-go verdict. Historical results are hypotheses and calibrations; confirmatory economic evidence requires the preregistered untouched-forward evaluation (task 16) | Harris chs. 13–14 (conceptual frame) | [Report](research/01_Foundation/mm_feasibility/MM_FEASIBILITY_2026-08-14.md) · [claim ledger](research/01_Foundation/mm_feasibility/) | ✅ *(initial checkpoint certified QMS #57, arc #52–#57; CLOB-definition amendment certified QMS #60, arc #58–#60; operator-added 2026-08-14, renumbered 17→6 per operator directive; initial checkpoint = certified outputs currently available from tasks 1–5; one versioned in-place report serves as the rolling checkpoint — later task outputs admitted only once certified, each substantive revision audited)* |
| 7 | Glosten–Milgrom on Polymarket m15: theoretical application and empirical feasibility | Glosten–Milgrom (1985) | [Paper](research/02_Microstructure/markout/summary/TASK7_PAPER.md) ([Word](research/02_Microstructure/markout/summary/TASK7_PAPER.docx)) · [technical report](research/02_Microstructure/markout/summary/TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md) · [code](research/02_Microstructure/markout/code/) · [outputs](research/02_Microstructure/markout/outputs/) *(19 UTC dates of our own m15 capture, listed AUTHORITATIVE in DATA_MAP by the operator 2026-10-05; implementation certified QMS #90; results re-issued after the QMS #91 repair; paper reviewed QMS #92; trade-side labels checked on-chain, PASS 2,050/2,050, QMS #93–#95; capture completeness checked on-chain, 0.91% of settled trades missed in 60 random windows, QMS #96–#98)* | 🔨 *(results and paper complete and independently reviewed; the completion mark awaits the operator)* |
| 8 | Inventory-skew simulator | Ho–Stoll (1981) | — | 🗓 |
| 9 | Baseline market maker | Avellaneda–Stoikov (2008) | — | 🗓 |
| 10 | Model comparison and sensitivity study | Guéant–Lehalle–Fernandez-Tapia (2011) | — | 🗓 |
| 11 | Snapshot-OFI research note | Cont–Kukanov–Stoikov (2014) | — | 🗓 |
| 12 | Queue-depletion and fill-probability model | Huang–Lehalle–Rosenbaum (2015) | — | 🗓 |
| 13 | Binary-contract quoting extension | Feil–Nendel (2026) | — | 🗓 |
| 14 | Prediction-market adverse-selection comparison | Bartlett–O'Hara (2026) | — | 🗓 |
| 15 | Queue-aware backtester with P&L attribution | integration (plan Phase 6) | — | 🗓 |
| 16 | Preregistered untouched-forward evaluation | plan Phase 7 | — | 🗓 |

## Retired tasks

- *Price-impact study, with explicit flow limitations (Kyle 1985)* —
  retired 2026-09-04 by operator decision (audited QMS #76, APPROVE). The
  authoritative data carries
  the study wallet's own fills, not venue-wide signed order flow
  (AGENTS.md data rule 5; plan Phase 2, Deliverable B), so no population
  price-impact coefficient can be estimated from it; the supportable
  residue — price behaviour around the wallet's own fills, and snapshot
  order-flow imbalance — falls under tasks 7 and 11 as scoped. Kyle (1985)
  stays in the curriculum as reading. A venue-wide impact study would
  need a venue-wide trade sidecar under its own data contract and would
  enter the table as a new row. The former row 8 was removed and the
  former rows 9–17 renumbered 8–16; historical PROGRESS bullets keep the
  numbering that was current when written.

## Key results so far

- *Task 1* (m15, both certified samples — July 2026 primary, March 2026
  baseline): a churning market — WHIPSAW 62.1% of the 2,363 July windows
  (63.5% of 468 in March) with mean true side-changes 6.71 (8.09);
  middle-heavy windows are 7.3% (8.3%) and overwhelmingly churning, not
  parked; median decision point 0.596 (0.626) under the observed-path
  decision rule; median quoted spread $0.01 in both samples; the March
  volatility→earlier-decisions association only half-replicated in July
  (falling LATE_DECIDED yes, rising EARLY_DECIDED no).
- *Task 2*: a hybrid CLOB with no designated dealer; maker-free fees with a
  maker-rebate program (takers pay); tight quote-centre complementarity of
  the $1 pair (within one cent in 98.9% of the 343,682 both-legs-valid m15
  snapshots) with executable pair sums straddling $1; the study wallet ran
  ~95% maker; wallet-relative counterparty-address volume is extremely
  top-heavy (addresses, not identities). Market making is structurally
  possible and practiced; its economics for us are the study's central open
  question.
- *Task 5* (m15-only report since rev. 4; the m5 content of earlier
  revisions is preserved in git history at `7c54dc4`): the
  median quoted spread is $0.01 in every cut (both legs, all
  TTR/probability/volatility/category groups, on both the equal-window
  primary and pooled bases); spread tails are thin (>2-cent snapshot
  share 2.0%) while displayed quantity varies sharply: within-a-cent depth is
  U-shaped ~5:1 across the seven probability bands (pooled medians: tails
  ~7,513 / ~7,473 vs ~1,449–1,476 in the contested middle), dips at 9–12
  min then peaks in the final three minutes (pooled 1,640 → 2,365), and
  tail queues are >2:1 one-sided (pooled p50s; the primary basis shows
  the same >2:1 pattern); off-cent quotes appear in 4.89% pooled
  (equal-window primary 4.98%) of leg-valid snapshots — sub-cent levels
  were displayable and displayed at those observations.

## Working rules

v10 data files may serve as raw inputs, but every result is re-derived by
our own readable code — no prior conclusion or label is imported. Every
deliverable is audited by the study's adversarial reviewer (Sol through
QMS #76; Astra, on `gpt-6-astra`, from QMS #77) before it is pushed.
Historical results are
hypotheses and calibrations; evidence comes only from untouched forward
data (plan Phase 7). Artifact hashes are canonical LF/git-blob sha256.
