# Quant Trading and Market Making: Reading and Project Plan

Updated: 2026-09-04

> **Scope amendment (operator directive, 2026-08-08): the study is
> m15-only.** Every deliverable prescription below that says "for `m5`
> and `m15` separately" (or lists both markets as an analysis axis) reads
> as **m15-only** for all new work, unless the operator explicitly
> reopens scope. Historical data descriptions and certified artifacts
> retain their m5 content.

## Objective

Build a defensible market-microstructure portfolio around the existing PolyBot repository, culminating in a queue-aware prediction-market market-making system that is evaluated first on untouched forward data, then in shadow mode, and only then at tiny live size.

This is a research and engineering plan, not a promise of profitability. The repository is valuable, but much of its historical data has already been repeatedly analyzed. Treat it as training and hypothesis-generation data, not as fresh evidence that a strategy works.

## How to use this folder

Read the PDFs in numerical order. Do not wait until all reading is complete before coding: each reading has a corresponding project output. At roughly 10–15 focused hours per week, the core sequence should take about 20 weeks.

The files in this folder are either:

- copied from material already supplied in this repository; or
- downloaded from an author, university, arXiv, or other openly accessible research host.

Commercial books that are not openly distributable are listed later but have not been copied into this folder.

## Where the work lives

Task and status tracking is deliberately kept out of this curriculum file:
[TASKS.md](TASKS.md) is the single authoritative task → reading → outcome →
status table, and [PROGRESS.md](PROGRESS.md) is the working log.

## What the repository can support

Read [`../DATA_MAP.md`](../DATA_MAP.md) before doing any analysis. Treat it as the canonical data contract.

### Strong existing assets

- `../data/overlap_data_complete/event_tape_full.csv.gz`: a cohesive historical tape with 2,078,931 rows across 1,798 windows—478 `m15` and 1,320 `m5`.
- The tape contains 1,631,536 `BOOK`, 249,617 `BUY`, 195,980 `SELL`, and 1,798 `WINDOW` rows.
- Authoritative state-machine ledgers and reconstructions in `../v10` have passed the existing audit checks. Re-audited reconstruction rates were about 0.964 for `m15` and 0.995 for `m5`.
- `../v10/data/stage0d_book_capture_2026-05-21`: true-tick book captures for ten complete windows plus one partial/validation window, totaling roughly 1.69 million events across the complete set.
- Useful production components already exist:
  - `../v10/phase3/state_machine_ledger.py`
  - `../v10/live_test/faithful_replay.py`
  - `../v10/live_test/risk.py`
  - `../v10/recorder_v2/recorder.py`
  - `../v10/analysis/simcal/README.md`
  - `../v10/analysis/specs/CAND_A_V1_DESIGN_LOCK_V4_2026-07-25.md`

### Limits that must shape the research

- Historical book updates reduce to an effective cadence of roughly one second after same-timestamp deduplication. They are not a complete event-level order-book history.
- The `BUY` and `SELL` records represent the target wallet’s fills, not venue-wide signed trade flow. They support wallet-behavior and post-fill markout studies, but not a clean estimate of population-wide Kyle lambda or VPIN.
- The Stage 0d true-tick capture contains book/price changes but no trade events. It supports book-state, intensity, and depletion work, but not exact trade-sign or execution analysis.
- Exact FIFO queue position is unavailable. Fill models must report bounds or calibrated probabilities, not claim exact historical queue placement.
- Ten `m15` windows have no book data and should be excluded from book-dependent analyses.
- Use transfers plus redemptions for economic outcomes, fills for behavior, and CTF/redemption data for the winner. Do not infer final economics from fills alone.
- `../v10/fill_behavior_enriched.csv` is quarantined and must not be used.

## Core reading and implementation schedule

| Weeks | Reading | Main question | Repository deliverable |
|---|---|---|---|
| 1–3 | Harris | How do orders, spreads, liquidity, and dealers work? | Market factsheet |
| 4 | Glosten–Milgrom | How does adverse selection create a spread? | Post-fill markout study |
| 5 | Kyle | How does signed flow relate to price impact? | Reading only — the impact-study deliverable was retired 2026-09-04 (see the retired-tasks note in [TASKS.md](TASKS.md)) |
| 6–7 | Ho–Stoll | How should inventory change quotes? | Inventory-skew simulator |
| 8–9 | Avellaneda–Stoikov | How do risk, volatility, horizon, and fills determine quotes? | Baseline market maker |
| 10 | Guéant et al. | How can inventory-constrained quoting be improved? | Model comparison and sensitivity study |
| 11–12 | Cont et al. | Does order-flow imbalance explain short-horizon price changes? | Snapshot-OFI research note |
| 13–14 | Huang et al. | How should queue dynamics affect fill estimates? | Queue-depletion and fill-probability model |
| 15–16 | Prediction-market papers | What changes for binary settlement and time-to-resolution risk? | Binary-contract quoting extension |
| 17–20 | Integration | Does the complete system survive realistic costs and untouched data? | Queue-aware backtester and preregistered forward test |

## Phase 1 — Market mechanics and a factsheet

### Reading

Start with [`01_Foundation/01_Harris_Trading_and_Exchanges.pdf`](01_Foundation/01_Harris_Trading_and_Exchanges.pdf).

First pass:

- Chapters 1, 2, 4, 5, 6
- Chapters 8, 9, 10
- Chapters 13, 14
- Chapters 19, 21, 27

Second pass:

- Chapters 11–12, 15–18, 20, and 22

Skim exchange-history, clearing, and institutional-plumbing chapters initially. Return to them when they become relevant.

### Deliverable: market factsheet

Produce a versioned report for `m15`:

- spread and depth distributions;
- tick-size binding frequency;
- book imbalance;
- update intensity and stale-book intervals;
- time-to-resolution buckets;
- probability buckets;
- BTC volatility regimes;
- missingness and coverage;
- target-wallet fill sizes, sides, and timing;
- settlement-aware wallet economics from the authoritative ledgers.

This report becomes the reference against which every simulator assumption is calibrated.

## Phase 2 — Adverse selection and price impact

### Reading

1. [`02_Microstructure/02_Glosten_Milgrom_1985_Bid_Ask_and_Transaction_Prices.pdf`](02_Microstructure/02_Glosten_Milgrom_1985_Bid_Ask_and_Transaction_Prices.pdf)
   — [section-by-section reading guide](notes/02_Glosten_Milgrom_1985_Reading_Guide.md)
2. [`02_Microstructure/03_Kyle_1985_Continuous_Auctions_and_Insider_Trading.pdf`](02_Microstructure/03_Kyle_1985_Continuous_Auctions_and_Insider_Trading.pdf)

### Deliverable A: post-fill markouts

For every target-wallet fill, calculate signed markouts at several event-time and clock-time horizons. Segment results by:

- side and size;
- probability;
- spread and displayed depth;
- time to resolution;
- BTC return and volatility;
- whether the fill occurred near a sharp book move.

Report mean, median, confidence intervals, sample counts, and distributions. Use clustered or block-bootstrap uncertainty where observations share a market/window.

Call this a **target-wallet post-fill markout study**, not a market-wide toxicity estimate.

### Deliverable B: impact study — retired 2026-09-04

This deliverable was retired from the task table on 2026-09-04 (operator
decision; see the retired-tasks note in [TASKS.md](TASKS.md)): the
authoritative data holds the target wallet's own fills, not venue-wide
signed flow, so a population price-impact estimate is not supportable, and
the parts that are supportable belong to the markout study above and the
snapshot-OFI note of Phase 4. Kyle remains curriculum reading. The original
scoping is kept below as the record of what was and was not supportable.

Start with variables that the current data can honestly support:

- target-wallet signed fill flow;
- book imbalance;
- snapshot order-flow imbalance;
- depth and spread;
- BTC returns.

Do not interpret target-wallet flow as total informed flow. A proper Kyle-lambda or VPIN project requires a new venue-wide trade sidecar with timestamps, price, size, aggressor side, market ID, and sequence/deduplication fields.

## Phase 3 — Inventory-based market making

### Reading

1. [`03_Market_Making/04_Ho_Stoll_1981_Optimal_Dealer_Pricing.pdf`](03_Market_Making/04_Ho_Stoll_1981_Optimal_Dealer_Pricing.pdf)
2. [`03_Market_Making/05_Avellaneda_Stoikov_2008_High_Frequency_Trading_in_a_LOB.pdf`](03_Market_Making/05_Avellaneda_Stoikov_2008_High_Frequency_Trading_in_a_LOB.pdf)
3. [`03_Market_Making/06_Gueant_Lehalle_Fernandez_Tapia_2011_Dealing_with_Inventory_Risk.pdf`](03_Market_Making/06_Gueant_Lehalle_Fernandez_Tapia_2011_Dealing_with_Inventory_Risk.pdf)

### Deliverable: strategy ladder

Implement each level separately so its contribution can be measured:

1. Symmetric fixed-spread quoting.
2. Hard inventory and loss limits.
3. Inventory-dependent reservation-price skew.
4. Volatility- and time-to-resolution-dependent spread.
5. Toxicity/imbalance-aware spread and size.
6. BTC-linked fair-value adjustment.
7. Binary-settlement-aware terminal-risk adjustment.

Calibrate arrival and fill parameters empirically. Do not assume the Brownian-price and independent-Poisson-arrival assumptions are true merely because they make the model tractable.

Attribute P&L separately to:

- spread capture;
- adverse selection;
- inventory revaluation;
- fees;
- hedging;
- settlement;
- missed fills and opportunity cost.

## Phase 4 — Book events, OFI, and queue realism

### Reading

1. [`04_Empirical_LOB/07_Cont_Kukanov_Stoikov_2014_Price_Impact_of_Order_Book_Events.pdf`](04_Empirical_LOB/07_Cont_Kukanov_Stoikov_2014_Price_Impact_of_Order_Book_Events.pdf)
2. [`04_Empirical_LOB/08_Huang_Lehalle_Rosenbaum_2015_Queue_Reactive_Model.pdf`](04_Empirical_LOB/08_Huang_Lehalle_Rosenbaum_2015_Queue_Reactive_Model.pdf)

### Deliverable A: OFI study

Reproduce an OFI-style relationship separately by:

- time-to-resolution bucket;
- probability bucket;
- spread/depth regime;
- BTC volatility regime.

Label historical results **snapshot OFI**, because one-second sampling can hide intervening orders and cancellations. Repeat the book-only portion on Stage 0d true-tick data and compare coefficient stability.

### Deliverable B: queue/fill model

Estimate:

- state-dependent book-change intensity;
- probability and time to best-queue depletion;
- spread-transition probabilities;
- fill probability conditional on distance, depth, imbalance, volatility, and time to resolution.

Backtests should show at least three fill scenarios:

- conservative lower bound;
- calibrated base case;
- optimistic upper bound.

Never use “price touched my quote, therefore I filled” as the sole fill rule.

## Phase 5 — Prediction-market extensions

### Reading

- [`05_Prediction_Markets/10_Feil_Nendel_2026_Optimal_Market_Making_in_Prediction_Markets.pdf`](05_Prediction_Markets/10_Feil_Nendel_2026_Optimal_Market_Making_in_Prediction_Markets.pdf)
- Robert Bartlett and Maureen O’Hara, *Adverse Selection in Prediction Markets: Evidence from Kalshi* — [official SSRN page](https://ssrn.com/abstract=6615739).

The SSRN host blocked automated retrieval of the Bartlett–O’Hara PDF, so it is not silently replaced with an unofficial copy. Download it manually from the official page, if available in your browser, and save it as:

`05_Prediction_Markets/09_Bartlett_OHara_2026_Adverse_Selection_in_Prediction_Markets.pdf`

For convenience, double-click `05_Prediction_Markets/09_DOWNLOAD_Bartlett_OHara_2026.url` to open that official page.

Study whether adverse selection and maker performance change with:

- contract probability;
- time to resolution;
- duration;
- trade size;
- spread and depth;
- BTC moves;
- bursty external information;
- settlement side.

Implement binary payoff boundaries and terminal inventory risk explicitly. A probability near 0 or 1 is not well represented by an unconstrained Brownian price.

## Phase 6 — Integrated backtester

Build on the existing faithful replay, risk, ledger, recorder, and simulation-calibration components instead of creating a disconnected research stack.

Minimum requirements:

- event-time state transitions;
- no look-ahead;
- quote-placement and cancellation latency;
- queue-aware probabilistic or bounded fills;
- partial fills;
- fees and minimum tick;
- inventory, notional, and drawdown limits;
- settlement and redemption;
- reconnect and missing-data behavior;
- deterministic replay from a locked configuration;
- P&L attribution;
- experiment metadata and reproducible seeds.

Run ablations so each model layer earns its complexity:

- baseline;
- plus inventory skew;
- plus volatility;
- plus imbalance/toxicity;
- plus BTC fair value;
- plus prediction-market terminal risk.

If a layer does not improve out-of-sample risk-adjusted results or operational safety, remove it.

## Phase 7 — Validation and deployment gates

Historical data in this repository is heavily mined. After locking the hypothesis, parameters, exclusion rules, metrics, and stopping rules:

1. Collect at least 7–14 days of untouched forward data.
2. Do not tune on that period.
3. Run the locked replay once.
4. Require robustness across market type and regime, not just aggregate P&L.
5. Shadow live with real order acknowledgements and no capital.
6. Compare predicted versus observed fill and cancellation behavior.
7. Start tiny only if calibration and risk controls remain valid.

Predefine:

- primary metric;
- confidence interval method;
- maximum drawdown and inventory;
- latency budget;
- minimum fill count;
- maximum missingness;
- failure and kill-switch conditions.

Use the existing design-lock template in `../v10/analysis/specs/` as the starting point.

## Mathematics track

Use the prerequisite plan in
[`00_Math_Fundamentals/README.md`](00_Math_Fundamentals/README.md) before and
alongside the university stochastic-processes lecture. It covers probability,
Poisson processes, Markov chains, martingales, Brownian motion, SDE intuition,
and simulation through exercises and small Python labs. It supports the
research tasks but does not add a second task or status system.

Read [`06_Mathematics/11_Boyd_Vandenberghe_Convex_Optimization.pdf`](06_Mathematics/11_Boyd_Vandenberghe_Convex_Optimization.pdf) selectively alongside the projects. Prioritize:

- convex sets and functions;
- least squares;
- constrained optimization;
- duality and KKT conditions;
- numerical optimization and model diagnostics.

Progressively learn:

- conditional probability and expectations;
- regression, maximum likelihood, and hypothesis testing;
- bootstrap and time-series validation;
- Markov chains and Poisson processes;
- Brownian motion and stochastic differential equations;
- dynamic programming and HJB equations.

Do not postpone empirical work until all mathematics is complete.

## Engineering and career track

Run this in parallel with the research:

- Python: NumPy, pandas/Polars, statistics, profiling, packaging, and tests.
- SQL: joins, windows, time-series aggregation, and data-quality checks.
- C++: implement one event-driven order-book or simulator component with tests and benchmarks.
- Linux/networking: processes, sockets, clocks, logging, and deployment basics.
- Probability/interviews: estimation, conditioning, combinatorics, statistics, and coding practice.

The final portfolio should contain:

1. A market-factsheet report.
2. A markout/adverse-selection report.
3. An OFI and queue-model report.
4. A reproducible queue-aware market-making simulator.
5. A preregistered untouched-forward evaluation.
6. A short technical write-up explaining failures and limitations as clearly as successes.

## Commercial books to obtain legally

These are useful after or alongside the core papers, but no unofficial copies have been added:

- Álvaro Cartea, Sebastian Jaimungal, and José Penalva — *Algorithmic and High-Frequency Trading*.
- Larry Wasserman — *All of Statistics*.
- Joel Hasbrouck — *Empirical Market Microstructure*.
- Maureen O’Hara — *Market Microstructure Theory*.
- Jean-Philippe Bouchaud, Julius Bonart, Jonathan Donier, and Martin Gould — *Trades, Quotes and Prices*.
- Olivier Guéant — *The Financial Mathematics of Market Liquidity*.
- Steven Shreve — *Stochastic Calculus for Finance II*.

## PDF inventory and sources

| File | Pages | Source |
|---|---:|---|
| `01_Harris_Trading_and_Exchanges.pdf` | 656 | Existing user-supplied PDF in `v10/Papers` |
| `02_Glosten_Milgrom_1985_Bid_Ask_and_Transaction_Prices.pdf` | 30 | [Paul Milgrom’s Stanford page](https://web.stanford.edu/~milgrom/publishedarticles/Bid%20Ask%20and%20Transaction%20Prices.pdf) |
| `03_Kyle_1985_Continuous_Auctions_and_Insider_Trading.pdf` | 23 | [University of Texas at Dallas course page](https://personal.utdallas.edu/~nina.baranchuk/Fin7310/papers/Kyle1985.pdf) |
| `04_Ho_Stoll_1981_Optimal_Dealer_Pricing.pdf` | 27 | [University of Eastern Piedmont](https://www.dir.uniupo.it/pluginfile.php/1460498/mod_folder/content/0/Optimal%20dealer%20pricing%20under%20transactions%20and%20return%20uncertainty%20Ho%20and%20Stoll.pdf?forcedownload=1) |
| `05_Avellaneda_Stoikov_2008_High_Frequency_Trading_in_a_LOB.pdf` | 14 | [Cornell author page](https://people.orie.cornell.edu/sfs33/LimitOrderBook.pdf) |
| `06_Gueant_Lehalle_Fernandez_Tapia_2011_Dealing_with_Inventory_Risk.pdf` | 36 | [arXiv:1105.3115](https://arxiv.org/abs/1105.3115) |
| `07_Cont_Kukanov_Stoikov_2014_Price_Impact_of_Order_Book_Events.pdf` | 26 | [arXiv:1011.6402](https://arxiv.org/abs/1011.6402) |
| `08_Huang_Lehalle_Rosenbaum_2015_Queue_Reactive_Model.pdf` | 29 | [arXiv:1312.0563](https://arxiv.org/abs/1312.0563) |
| `10_Feil_Nendel_2026_Optimal_Market_Making_in_Prediction_Markets.pdf` | 42 | [arXiv:2607.17991](https://arxiv.org/abs/2607.17991) |
| `11_Boyd_Vandenberghe_Convex_Optimization.pdf` | 714 | [Stanford author page](https://www.stanford.edu/~boyd/cvxbook/bv_cvxbook.pdf) |

All ten local files were checked for a valid PDF signature and successfully parsed for page count on 2026-07-26.
