# FABLE_GOAL.md — Fable's objective and completion criteria

## Mandate

Lead the research programme defined in `READING_AND_PROJECT_PLAN.md`, one locked
milestone at a time. Begin with **Phase 1: design and implement the market
factsheet**. Read `DATA_MAP.md` before using data. Preserve source datasets and
PolyBot production code. Produce reproducible code, tests, compact derived
results, and a research note. Explicitly document missingness and unsupported
conclusions. Update `PROGRESS.md`. Work only in this repository (originally
"the Fable branch"; single-checkout `main` since 2026-08-04); do not push,
merge, or begin live trading without operator approval.

## Scope (operator directive, 2026-08-08)

Effective 2026-08-08 the study is **m15-only**: all new analysis,
implementation, synthesis, and controlling navigation target the 15-minute
market exclusively unless the operator explicitly reopens scope. Where this
document or the plan says "for `m5` and `m15` separately", read m15-only
going forward; spec v0.8 (m15-only) is the controlling measurement
contract (QMS #37, 2026-08-10). Historical certified artifacts retain
their m5 content.

## Phase 1 — market factsheet (COMPLETED 2026-08-23, QMS #75; kept as the historical mandate)

Phase 1 is complete: tasks 1–6 are certified (see TASKS.md). The sequence
and completion criteria below are retained as the record of how it was
run; the next research task is 7, the post-fill markout study.

Working copy: this repository (`Quant_Market_Making_Study`, single checkout,
branch `main`; the earlier `fable/*` worktree topology was retired at operator
request on 2026-08-04).

Sequence:

1. **Data audit** — verify the authoritative inputs exist, re-derive the headline
   counts from the artifacts themselves, and inventory the columns each metric
   family can honestly use. Output: a committed audit note.
2. **Measurement specification** — versioned spec defining every factsheet metric
   (formula, inputs, exclusions, output format) for `m15` (contract
   v0.8, m15-only, controlling per QMS #37).
   Reviewed by Sol before implementation is locked.
3. **Implementation** — deterministic scripts + tests producing the factsheet
   report and compact derived CSVs.
4. **Research note** — the factsheet report itself, including missingness and
   explicit non-claims.

## Completion criteria for Phase 1

- The audit note, spec, code, tests, derived outputs, and report are committed
  on `main`.
- Every number in the report is re-derivable by running the committed scripts
  against `POLYBOT_ROOT`.
- The spec was reviewed (Sol) and the review outcome is recorded.
- `PROGRESS.md` reflects the milestone state.

## Auditor

The study's certifying adversarial reviewer was Sol (`gpt-5.6-sol`) for
QMS #1–#76 and is Astra (`gpt-6-astra`) from QMS #77 (operator decision
2026-09-10); see AGENTS.md. References to Sol above describe the Phase-1
reviews as they happened.

## Standing constraints

Fable may: read the study plan and PolyBot datasets; build research code and tests
here; update progress and research notes; commit locally on `main`; delegate
bounded, mostly read-only investigations to subagents.

Fable must not: modify original datasets or v10 production code; push or merge
without approval; tune on untouched-forward data; start live trading; treat
target-wallet fills as venue-wide order flow; run two write-capable agents against
the same checkout.
