# Progress

Last updated: 2026-08-04

## Phase 1 research log (Fable branch)

- 2026-08-04 — Data inventory audit complete
  (`research/01_market_factsheet/DATA_AUDIT_2026-08-04.md`): all 15 checked
  authoritative files present; tape headline counts re-derived and matching the
  plan; the 10 book-less m15 windows pinned by exact `window_ts`; depth found
  to be m15-only historically (full L2 ladders in the m15 book overlap file;
  none for m5).
- 2026-08-04 — Market-factsheet measurement spec v0.1 drafted
  (`research/01_market_factsheet/FACTSHEET_SPEC_V0_1_2026-08-04.md`).
  **Status: draft, awaiting review (Sol) before implementation is locked.**

## Current checkpoint

Reported milestone: Chapter 8 of Larry Harris's *Trading and Exchanges* completed.

## Harris first pass

- [ ] Chapter 1 — Introduction
- [ ] Chapter 2 — Trading Stories
- [ ] Chapter 4 — Orders and Order Properties
- [ ] Chapter 5 — Market Structures
- [ ] Chapter 6 — Order-Driven Markets
- [x] Chapter 8 — Why People Trade
- [ ] Chapter 9 — Good Markets
- [ ] Chapter 10 — Informed Traders and Market Efficiency
- [ ] Chapter 13 — Dealers
- [ ] Chapter 14 — Bid/Ask Spreads
- [ ] Chapter 19 — Liquidity
- [ ] Chapter 21 — Liquidity and Transaction Cost Measurement
- [ ] Chapter 27 — Floor versus Automated Trading Systems

Only Chapter 8 is checked because it is the milestone explicitly recorded here. Earlier chapters can be marked complete when the reading history is reviewed.

## Immediate next actions

1. Read Chapters 9 and 10.
2. ~~Start the `market-factsheet` specification~~ — done 2026-08-04; spec v0.1
   drafted, next step is external review (Sol), then implementation.
3. For each completed chapter, write one measurable prediction and map it to available data.
4. Record any question the current dataset cannot answer without new collection.
   First entry: m5 historical depth does not exist in any authoritative source
   (audit §5) — m5 depth/imbalance work requires new collection.

## Core project milestones

- [ ] Market factsheet
- [ ] Target-wallet post-fill markout study
- [ ] Price-impact study with explicit flow limitations
- [ ] Inventory-skew simulator
- [ ] Avellaneda–Stoikov baseline
- [ ] Snapshot-OFI study
- [ ] Queue-depletion and fill-probability model
- [ ] Binary-settlement extension
- [ ] Integrated queue-aware backtester
- [ ] Preregistered untouched-forward evaluation
