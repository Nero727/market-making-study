# Quant Market Making Study

A structured reading, research, and engineering programme for learning market microstructure and building a defensible prediction-market market-making portfolio.

The project connects foundational theory to empirical work on order books, adverse selection, inventory risk, order-flow imbalance, queue dynamics, and binary settlement. It is a learning and research repository, not financial advice or a claim of profitability.

## Start here

**[TASKS.md](TASKS.md)** — the task table: every planned research or
engineering task, its reading, its outcome, and its status. Completed
analysis rows link self-contained MD reports with rerunnable scripts beside
them; the measurement-contract row links its approved specification and
manifests.

Current state: **the study is m15-only** (operator directive 2026-08-08;
historical artifacts retain their m5 content). Harris chapters 1–10 read
(next: 13–14); Glosten–Milgrom (1985) read. Phase 1 is complete: tasks
1–6 are certified — m15 market categorisation (synthesised over the March
and July 2026 certified samples), market structure, the measurement
contract at v0.8 (m15-only, controlling), the m15 market factsheet, the
spread & depth study, and the MM-feasibility checkpoint. Next task: 7,
the post-fill markout study. The price-impact task was retired on
2026-09-04 (see the retired-tasks note in TASKS.md).

Supporting files: [READING_AND_PROJECT_PLAN.md](READING_AND_PROJECT_PLAN.md)
(the market-microstructure curriculum),
[00_Math_Fundamentals/README.md](00_Math_Fundamentals/README.md) (the
stochastic-processes preparation track), and [PROGRESS.md](PROGRESS.md) (the
working log).

## Repository contents

- `TASKS.md` — the authoritative task → reading → outcome → status table.
- `00_Math_Fundamentals/` — an eight-week prerequisite plan for probability,
  stochastic processes, and simulation; it supports the tasks but does not
  track their status.
- `READING_AND_PROJECT_PLAN.md` — 20-week reading and implementation plan.
- `PAPERS.md` — bibliography, official sources, and local filenames.
- `PROGRESS.md` — reading and project milestones.
- `notes/` — concise reading-note templates and future notes.
- `research/` — the empirical portfolio projects: reports, scripts, outputs,
  and specifications, organised to mirror the reading folders.
- `scripts/download_open_papers.ps1` — downloads the author/preprint-hosted core readings that permit straightforward automated retrieval.

PDFs, raw market data, credentials, and large artifacts are deliberately excluded from Git.

## Local setup

1. Clone the repository.
2. Copy `.env.example` to `.env` and set `POLYBOT_ROOT` to the local PolyBot working tree.
3. Download the openly hosted readings:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\download_open_papers.ps1
```

4. Obtain the remaining readings through the official or institutional sources in [PAPERS.md](PAPERS.md).

The existing PolyBot datasets remain outside this repository. Analyses should read their location from configuration rather than embed machine-specific absolute paths.

## Research standards

- Separate exploratory, calibration, and untouched-forward data.
- Treat target-wallet fills as wallet behavior, not venue-wide order flow.
- Label one-second historical book calculations as snapshot-based.
- Use bounded or calibrated passive-fill models when exact FIFO position is unavailable.
- Attribute P&L to spread capture, adverse selection, inventory, fees, hedging, and settlement.
- Lock hypotheses and evaluation rules before forward testing.
- Report negative and inconclusive results alongside positive ones.

The data-specific assumptions and limitations are recorded in the full study plan.
