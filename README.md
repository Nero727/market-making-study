# Quant Market Making Study

A structured reading, research, and engineering programme for learning market microstructure and building a defensible prediction-market market-making portfolio.

The project connects foundational theory to empirical work on order books, adverse selection, inventory risk, order-flow imbalance, queue dynamics, and binary settlement. It is a learning and research repository, not financial advice or a claim of profitability.

## Current milestone

- Larry Harris, *Trading and Exchanges*: Chapters 1–10 read; next: 13–14
  (Dealers; Bid/Ask Spreads).
- Phase 1 (market mechanics): two audited analyses published — [market
  categorisation](research/01_Foundation/market_categorisation/MARKET_CATEGORISATION_2026-08-04.md)
  and [market structure](research/01_Foundation/market_structure/MARKET_STRUCTURE_2026-08-05.md) —
  and the factsheet measurement contract is approved at v0.7. The factsheet
  implementation is next, starting with the spread & depth study.

See [FINDINGS.md](FINDINGS.md) for the one-page answers index,
[PROGRESS.md](PROGRESS.md) for the working log, and
[READING_AND_PROJECT_PLAN.md](READING_AND_PROJECT_PLAN.md) for the full
curriculum with the deliverables index.

## Repository contents

- `READING_AND_PROJECT_PLAN.md` — 20-week reading and implementation plan.
- `PAPERS.md` — bibliography, official sources, and local filenames.
- `PROGRESS.md` — reading and project milestones.
- `notes/` — concise reading-note templates and future notes.
- `research/` — specifications for the empirical portfolio projects.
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
