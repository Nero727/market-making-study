# TASKS.md — the authoritative task table

*One row per planned research or engineering task: what it asks, which
reading it pairs with, where its answer lives, and where it stands. Analysis
outcomes are self-contained, human-readable MD reports with a rerunnable
script beside them; task 3's outcome is an approved specification/manifest
package. Status: ✅ done & audited · 🔨 in progress · 🗓 planned.*

*Updated 2026-08-08. Curriculum details:
[READING_AND_PROJECT_PLAN.md](READING_AND_PROJECT_PLAN.md). Working log:
[PROGRESS.md](PROGRESS.md).*

| # | Task | Reading | Outcome | Status |
|---|---|---|---|---|
| 1 | Market categorisation — how do the m5/m15 windows behave? | Harris chs. 1–10 | [Report](research/01_Foundation/market_categorisation/MARKET_CATEGORISATION_2026-08-04.md) · [script](research/01_Foundation/market_categorisation/categorise_markets.py) · companion: [July 2026 m15 refresh](research/01_Foundation/market_categorisation/july2026_m15_refresh/MARKET_CATEGORISATION_M15_JULY2026_2026-08-08.md) *(under audit)* | ✅ *(supporting result for task 4)* |
| 2 | Market-structure characterisation — what kind of market is this? (CLOB, session, fees, participants, MM feasibility) | Harris chs. 3–7 | [Report](research/01_Foundation/market_structure/MARKET_STRUCTURE_2026-08-05.md) · [scripts](research/01_Foundation/market_structure/) | ✅ *(supporting result for task 4)* |
| 3 | Factsheet measurement contract — frozen metric definitions, manifests, input pins | Harris chs. 1–10 (method) | [Spec v0.7 (controlling)](research/01_Foundation/measurement_contract/FACTSHEET_SPEC_V0_7_2026-08-05.md) · [manifests](research/01_Foundation/measurement_contract/) | ✅ |
| 4 | **Market factsheet** — the Phase-1 deliverable: tested pipeline + versioned report of spreads, depth, staleness, missingness, wallet economics | Harris first-pass selections (chs. 1–2, 4–6, 8–10, 13–14, 19, 21, 27) | first implementation slice = task 5 | 🔨 in progress |
| 5 | Spread & depth study — what does the $0.01 spread compensate; how do the m15 ladders behave? | Harris chs. 13–14 *(reading next)* | [Report](research/01_Foundation/spread_depth/SPREAD_DEPTH_2026-08-06.md) · [script](research/01_Foundation/spread_depth/spread_depth_study.py) | ✅ |
| 6 | Post-fill markout study (target-wallet adverse selection) | Glosten–Milgrom (1985) | — | 🗓 |
| 7 | Price-impact study, with explicit flow limitations | Kyle (1985) | — | 🗓 |
| 8 | Inventory-skew simulator | Ho–Stoll (1981) | — | 🗓 |
| 9 | Baseline market maker | Avellaneda–Stoikov (2008) | — | 🗓 |
| 10 | Model comparison and sensitivity study | Guéant–Lehalle–Fernandez-Tapia (2011) | — | 🗓 |
| 11 | Snapshot-OFI research note | Cont–Kukanov–Stoikov (2014) | — | 🗓 |
| 12 | Queue-depletion and fill-probability model | Huang–Lehalle–Rosenbaum (2015) | — | 🗓 |
| 13 | Binary-contract quoting extension | Feil–Nendel (2026) | — | 🗓 |
| 14 | Prediction-market adverse-selection comparison | Bartlett–O'Hara (2026) | — | 🗓 |
| 15 | Queue-aware backtester with P&L attribution | integration (plan Phase 6) | — | 🗓 |
| 16 | Preregistered untouched-forward evaluation | plan Phase 7 | — | 🗓 |

## Key results so far

- *Task 1*: churning markets — 53% (m5) / 63% (m15) of windows flip across
  50/50 at least 4 times (mean 5.1/8.1 true side-changes); median
  terminal-decision point at ~⅔ of the window; higher BTC volatility is
  associated with earlier decisions **in the March sample** — the July
  m15 refresh (row 1 companion) replicated only the falling LATE_DECIDED
  count; the rising EARLY_DECIDED pattern did not replicate.
- *Task 2*: a hybrid CLOB with no designated dealer; maker-free fees with a
  maker-rebate program (takers pay); tight quote-centre complementarity of
  the $1 pair (within one cent in 98.9% of the 343,682 both-legs-valid m15
  snapshots) with executable pair sums straddling $1; the study wallet ran
  ~95% maker; wallet-relative counterparty-address volume is extremely
  top-heavy (addresses, not identities). Market making is structurally
  possible and practiced; its economics for us are the study's central open
  question.
- *Task 5*: the median quoted spread is $0.01 in every cut (both markets,
  both legs, all TTR/probability/volatility/category groups, on both the
  equal-window primary and pooled bases); risk lives in the tails (m5
  >2-cent snapshot share 10.4% vs m15 2.0%) and in quantity: m15
  within-a-cent depth is U-shaped ~5:1 across the seven probability bands
  (pooled medians: tails ~7,513 / ~7,473 vs ~1,449–1,476 in the contested
  middle), dips at 9–12 min then peaks in the final three minutes (pooled
  1,640 → 2,365), and tail queues are >2:1 one-sided (pooled p50s; the
  primary basis shows the same >2:1 pattern); off-cent quotes appear in
  4.89% (m15) / 0.41% (m5) of leg-valid snapshots pooled (equal-window
  primary 4.98% / 0.47%) — sub-cent levels were displayable and displayed
  at those observations.

## Working rules

v10 data files may serve as raw inputs, but every result is re-derived by
our own readable code — no prior conclusion or label is imported. Every
deliverable is Sol-audited before it is pushed. Historical results are
hypotheses and calibrations; evidence comes only from untouched forward
data (plan Phase 7). Artifact hashes are canonical LF/git-blob sha256.
