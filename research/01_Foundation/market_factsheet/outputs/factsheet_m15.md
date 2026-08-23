# Market Factsheet — Polymarket BTC Up/Down 15-minute (m15)

**Provenance.** Deterministic output of `build_factsheet.py --root <POLYBOT_ROOT> --market m15` under measurement contract v0.8: every input is pinned by sha256 in `input_identity_manifest.json` and verified before parsing; every run-time gate refuses on mismatch; two independent statistics passes must serialize byte-identically before anything is written. The data is the March 2026 overlap dataset (478-window roster) — a single month of one venue's one market, describing the study wallet's era; nothing here is a forecast.

**Scope of quotation.** Every statistic quoted below is fetched verbatim, by primary key, from `outputs/csv/f{NN}_m15.csv` at report generation; the surrounding prose (procedure names, thresholds, section descriptions) is structural description, not certified measurement. Statistics follow the frozen D8 procedure: `primary` = equal-weight mixture of window distributions (weighted Hazen quantiles; window-level bootstrap CIs, B=2,000); `pooled` = unweighted, labeled.

## F1 — Spread

- Primary median quoted spread: UP 0.01, DN 0.01 (means 0.01111803908324826 / 0.010815392816593388).

## F2 — Tick and grid

- Share of two-sided-valid UP quotes with spread = $0.010: 0.8490611525153494 (pooled 0.849125553166542); spread <= $0.010: 0.8975212809614829.
- Share of both-legs-valid snapshots with all four quotes on the $0.01 grid: 0.9498472118404153 (pooled 0.9507655332545784).

## F3/F4 — Depth and imbalance

- Primary median size at best: UP bid 194.28, UP ask 190.03, DN bid 190.31, DN ask 194.0 shares.
- Primary median cumulative depth within $0.03 of best (UP bid): 2509.9051436001646 shares.
- Primary mean book imbalance at best (UP): 0.007945372435422557.

## F5 — Update intensity and coverage

- Primary mean updates/min: 55.55036434111111 (median 58.56736365540298).
- Primary mean inter-snapshot gap: 1.1323097031344749 s (p99 2.0 s).
- Stale-time share at the 5 s threshold: 0.005589053700358334.

## F6 — Time in state

- Probability-state time share at cap 5 s, p40_60: 0.23731514828167966; p95_100: 0.060782870069462556.
- Unobserved-stale share at cap 5 s: 0.005589053700358334; unobserved-invalid (UP): 0.07467704948066532.

## F7 — BTC volatility regimes

- Primary mean 1 s realized volatility: 8.709540921945293e-05 (tercile cuts 6.386032535947308e-05 / 9.367021308773824e-05; window counts 155/155/155).

## F8 — Run-time gates (all enforced at build)

- Analytical snapshots 372996 of 379050 deduped (tape rows 976481).
- Per-leg invalid (UP/DN): 29293 / 29285 — every invalid analytical leg is class `missing` (29293 / 29285).
- Depth: zero invalid ladders (e.g. UP bid 0), best-mismatches UP bid 1 / UP ask 109 / DN bid 299 / DN ask 289; roster windows without book rows: 10.
- F9: domain refusals 0; effective-price mismatches 0; unmapped (beyond the overlap roster) 419250.

## F9 — Target-wallet fill behavior

- Maker share of behavioral buys: 0.9336967270650249 (pooled 0.9402534926905869).
- Behavioral side shares (buy/sell): 0.8548887160528026 / 0.14511128394719738.
- Unfiltered SELL diagnostics: maker share 0.2041795340748958, phantom-taker share 0.7958204659251041.
- Location at the 2 s age cap (UP buys): at-bid share 0.15161534366331364, inside-spread 0.07206702345260445.

## F10 — Settlement-aware wallet economics

- Total PnL 79163.09 USD (gated exact); positive-PnL window rate 0.600418410041841.
- Primary mean per-window PnL 165.6131589958159 USD; pair cost median 0.9580999999999998.
- Fill-USD reconciliation (one labeled pooled scalar): 2665832.852721 USD.

## Scope and interpretation boundaries (binding)

- **Snapshot basis.** All F1–F6 book measurements are computed from throttled book SNAPSHOTS at roughly one-second effective cadence — not from an order-by-order book reconstruction. Sub-second dynamics, queue positions, and intra-second events are outside what this data can support.
- **Historical, not evidence.** Every result here is a historical description of March 2026 — a hypothesis source and calibration input, never confirmatory economic evidence for any strategy, and never a forecast.
- **What F10 is and is not.** F10 is target-wallet, ledger-authoritative settlement and cash-flow accounting. It does not attribute PnL between spread capture and directional exposure, and it is neither market-making expected value nor evidence of strategy profitability.
- All F9/F10 results are target-wallet behavior and economics, never venue-wide flow; no sub-second timing is claimed; no fee metric exists (contract v0.7 struck them).
