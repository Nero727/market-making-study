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
- 2026-08-04 — Sol dispatch #167 (header-verified): **REVISE** — counts
  reproduce, 18 findings, all 5 open questions ruled. No push, no
  implementation under that verdict.
- 2026-08-04 — Revision package built: corrected audit instrument + regenerated
  JSON, audit note Revision 2, spec v0.2 (all findings + rulings applied;
  Sol's supplied numbers independently re-derived before pinning: duplicate
  book-second keys m5 172,913 / m15 177,667; PnL gates $3,060.13 with 668/1320
  and $79,163.09 with 287/478). Submitted together as dispatch #168 per #167
  sequencing.

## Current checkpoint

Reported milestone (2026-08-04): everything up to Chapter 11 of Larry Harris's
*Trading and Exchanges* read — i.e. Chapters 1–10 complete, including the
non-plan Chapters 3 and 7. Next first-pass reading: Chapters 13 and 14.

## Harris first pass

- [x] Chapter 1 — Introduction
- [x] Chapter 2 — Trading Stories
- [x] Chapter 4 — Orders and Order Properties
- [x] Chapter 5 — Market Structures
- [x] Chapter 6 — Order-Driven Markets
- [x] Chapter 8 — Why People Trade
- [x] Chapter 9 — Good Markets
- [x] Chapter 10 — Informed Traders and Market Efficiency
- [ ] Chapter 13 — Dealers
- [ ] Chapter 14 — Bid/Ask Spreads
- [ ] Chapter 19 — Liquidity
- [ ] Chapter 21 — Liquidity and Transaction Cost Measurement
- [ ] Chapter 27 — Floor versus Automated Trading Systems

(Chapters 11–12 belong to the second pass; no need to read them yet.)

## Immediate next actions

1. Read Chapters 13 and 14 (Dealers; Bid/Ask Spreads) — they map directly onto
   factsheet families F1/F2 (spread, tick binding) and F9 (maker behavior).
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
