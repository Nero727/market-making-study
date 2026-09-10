# AGENTS.md — durable research rules for this repository

These rules apply to every agent session (Fable lead session, subagents, reviewers)
working in this repository or its worktrees. They are durable: do not weaken them
inside a task without explicit operator approval recorded in Git.

## Roles

- **Fable** — the research lead session. Works in this repository
  (`Quant_Market_Making_Study` is the single checkout, on `main`).
- **Astra** — adversarial reviewer (dedicated Codex session on `gpt-6-astra`;
  succeeded Sol, the `gpt-5.6-sol` instance that audited QMS #1–#76, on
  2026-09-10 by operator decision; the QMS dispatch numbering continues).
  Findings and deliverables go to Astra for audit before they are pushed or
  treated as locked. Historical references to Sol in reports, tests, and the
  log are unchanged.
- **Operator** — approves pushes, merges, scope changes, and anything live.

Only one write-capable agent session works in this checkout at a time.

## Scope (operator directive, 2026-08-08)

Effective 2026-08-08, all new analysis, implementation, synthesis, and
controlling navigation are **m15-only** unless the operator explicitly
reopens scope. Historical certified artifacts, outputs, and regression
tests may retain m5 content and are not rewritten merely to erase it.

## Working mode (operator reframe, 2026-08-04)

This study is a **ground-up analysis the operator can understand and follow**.
v10 data files are acceptable as inputs; v10 results, labels, and conclusions
are never imported — re-derive everything, and use prior labels only as
cross-checks. Deliverables are readable, well-commented scripts plus
plain-language reports tied to the operator's reading progress.

## Hard data rules (from `DATA_MAP.md` in the PolyBot root — the canonical contract)

1. Read `<POLYBOT_ROOT>/DATA_MAP.md` before touching any data. If a file is not
   listed there as AUTHORITATIVE, do not derive conclusions from it.
2. **Economics come from transfers + redemptions, never from fills.** Read PnL from
   `WINDOW` rows / per-window ledgers. Never sum `BUY`/`SELL` `usd` (order-priced,
   ~4% basis; 4% of gross ≈ 30× the real PnL).
3. **Behavior comes from fills, never from the ledger.** For sells, use the
   `role=MAKER` subset only; `role=TAKER` SELL rows are a ~3× tape phantom.
4. Confirm winners from redemption/CTF data, never from a last-fill mid or a report.
5. Target-wallet fills are wallet behavior, **not** venue-wide signed order flow.
   Never present them as population-wide toxicity, Kyle lambda, or VPIN inputs.
6. Historical book updates have ~1-second effective cadence. Label all such
   calculations **snapshot-based**. Stage 0d true-tick data has book events but no
   trades.
7. Exact FIFO queue position is unavailable. Fill models report bounds or
   calibrated probabilities, never exact historical queue placement.
8. Quarantined — never read: `data/_QUARANTINE_clipped_do_not_use/` and
   `v10/fill_behavior_enriched.csv`.
9. Source datasets and `v10` production code are read-only. This repository never
   modifies anything outside itself.

## Research standards

- Re-derive every number in a document from the artifact it describes, at write
  time — never from a report, including reports you commissioned.
- State what was verified; never claim completeness beyond what was checked.
- Separate exploratory, calibration, and untouched-forward data. Never tune on
  untouched-forward data.
- Document missingness and unsupported conclusions explicitly. Report negative
  results alongside positive ones.
- Reproducibility: deterministic scripts, pinned inputs, versioned outputs, tests.
- Read data locations from `POLYBOT_ROOT` (see `.env.example`); no machine-specific
  absolute paths in committed code.
- Large artifacts stay out of Git (see `.gitignore`); commit compact derived
  results only.

## Git discipline

- Fable commits locally on `main` (single checkout). **No push, no merge, no
  history rewrite without operator approval.**
- No live trading, no shadow trading, no order placement of any kind from this
  repository without an explicit operator-approved design lock.
- Update `PROGRESS.md` with each meaningful step.
