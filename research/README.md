# Research Projects

The projects are ordered so that descriptive data work precedes increasingly assumption-sensitive simulation.

## 1. Market factsheet

Measure spreads, depth, tick constraints, imbalance, update intensity, stale intervals, time to resolution, probability regimes, BTC volatility, missingness, target-wallet fills, and settlement-aware wallet economics. Report `m5` and `m15` separately.

## 2. Target-wallet markouts

Calculate signed post-fill markouts at multiple horizons. Segment by side, size, probability, spread, depth, time to resolution, BTC conditions, and nearby book moves. Do not label target-wallet results as venue-wide toxicity.

## 3. Price impact and snapshot OFI

Study target-wallet signed fill flow, book imbalance, snapshot OFI, depth, spread, and BTC returns. A clean Kyle-lambda or VPIN estimate requires new venue-wide aggressor-side trades.

## 4. Inventory-skew market maker

Implement symmetric quoting, hard risk limits, inventory skew, volatility/time-dependent spread, imbalance/toxicity adjustments, BTC fair value, and terminal settlement risk as separate ablations.

## 5. Queue and fill model

Estimate state-dependent depletion and fill probabilities. Report conservative, calibrated, and optimistic scenarios because exact historical FIFO queue position is unavailable.

## 6. Integrated evaluation

Combine faithful replay, latency, cancellations, partial fills, fees, inventory limits, settlement, deterministic configuration, and P&L attribution. Lock the design before collecting untouched forward data.

Each project should eventually receive its own directory containing a design lock, implementation, tests, compact derived outputs, and a short report.
