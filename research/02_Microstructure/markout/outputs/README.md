# Task 7 outputs — what is here and how to read it

This folder holds everything task 7 computed from the frozen Task 7 capture (19 UTC dates,
2026-09-16 to 2026-10-04). Apart from this README, nothing in it is edited by hand: the result and
quality files are written by the scripts in `../code/`, and the approval record by `../code/admission/make_admission.py`.

## Read in this order

0. **The paper** — `../summary/TASK7_PAPER.md`, also as Word: `../summary/TASK7_PAPER.docx` (about 8 pages, two figures). Glosten–Milgrom applied
   to these data: what the model predicts, what the data show, and the shortcomings. Start here.
1. **The report, §5 and §6** — `../summary/TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md`.
   §5 gives the results and §6 says what they do and do not show. Start here; about 10 minutes.
2. **The condensed tables** — `../summary/E1_SUMMARY.md`. The same results as short tables, per
   rule, horizon, side and leg. Read it when §5 points you to a pattern you want to see in more detail.
3. **The full result tables** — `measurement/csv/e1_*.csv`. Every number the study computed. Only
   needed when you want one specific cell; the next section explains how to read a row.
4. **Why trades were left out** — `measurement/csv/excl_*.csv` and `measurement/csv/ledger_windows.csv`.
5. **The data quality check** — `quality_check/`. Read it to judge how far the data can be trusted.
   The on-chain check of the BUY/SELL labels is in `quality_check/side_chain_check/README.md`
   (PASS: 2,050 of 2,050 sampled labels agree with the blockchain). Whether the recording missed trades
   is in `quality_check/completeness_check/README.md` (0.91% of settled trades in 60 random windows).
6. **The approval record** — `admission/`. Bookkeeping that ties the run to the approved data; you
   do not need to read it.

## The words used everywhere

| Word | Meaning |
|---|---|
| notification | one recorded trade message from Polymarket's live feed (not a certified fill) |
| revision | the midpoint after the trade minus the midpoint before it, signed so that **positive = toward the trade** (up after a BUY, down after a SELL). Units are price units: `0.01` = 1 cent |
| rule `R` / `V` | which clock picks the "before" and "after" quotes: `R` = when our recorder received them, `V` = the exchange's own timestamps |
| horizon `clock 1/10/60/300` | seconds after the trade |
| horizon `event 1/5/20` | the 1st, 5th or 20th recorded book update after the trade |
| side `BUY` / `SELL` | the taker's side of the trade |
| leg `UP` / `DN` | which of the two tokens of the 15-minute market was traded |
| price_band | where the midpoint stood just before the trade, e.g. `[0.40,0.60)` = between 40 and 60 cents |
| tte_band | seconds left in the 15-minute window: `[480,900]` early, `[180,480)` middle, `[0,180)` last three minutes |
| era | `pre_0920` = Sep 16–19, `from_0920` = Sep 20 on; kept apart because timestamp quality changed on Sep 20 |
| eligibility_basis | which trades a cell uses: `own` = every trade measurable at that horizon; `rule_common` = measurable under both R and V; `horizon_common` = measurable at all seven horizons. **Compare horizons only within `horizon_common`.** |
| weighting | `window_equal` = every 15-minute window counts equally (main view); `pooled` = every trade counts equally |
| cell_status | `ok` = enough data (at least 20 trades from at least 5 windows); `counts_only` = too few, only the counts are filled; `empty` = no trades |

## Reading one row of the result tables

The six result tables are `e1_<rule>_<basis>.csv`, for example `e1_R_own.csv`. Each has 28,672 rows,
one per combination of the words above. Each row holds ONE statistic of ONE cell. Here are the eight
rows of a single cell from `e1_R_own.csv`:

```
rule,horizon_type,horizon,side,leg,price_band,tte_band,era,eligibility_basis,weighting,statistic,value,cell_status
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,n_notifications,89829,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,n_windows,1384,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,mean,0.0100806,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,q25,-0.02,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,median,0.01,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,q75,0.04,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,share_positive,0.524747,ok
R,clock,10,BUY,UP,[0.40,0.60),[480,900],from_0920,own,window_equal,mean_rev_over_spread,0.907592,ok
```

In words: for BUY trades on the UP token, with the midpoint between 40 and 60 cents and more than
eight minutes left, from September 20 on — 89,829 trades in 1,384 windows. Ten seconds later the
midpoint had moved **+1.01 cents** toward the trade on average. The median move was +1 cent, and the
middle half of the (window-weighted) moves lay between −2 and +4 cents (q25 to q75). 52.5 % of the weight
moved strictly toward the trade (`share_positive`; no change counts as not positive). On average the
move was 0.91 of the quoted spread at the time of the trade (`mean_rev_over_spread`).

Open the CSVs in Excel and filter the columns. To find a cell, filter `horizon`, `side`, `leg`,
`price_band`, `tte_band`, `era` and `weighting`, then read the eight `statistic` rows.

## Folder by folder

### `measurement/` — the results (written by `../code/measurement/task7_gm_measurement.py`)

| File | What it is |
|---|---|
| `csv/e1_R_own.csv`, `csv/e1_V_own.csv` | main results, per rule, each horizon on its own population |
| `csv/e1_R_horizon_common.csv`, `csv/e1_V_horizon_common.csv` | the same on trades measurable at all seven horizons — use these to compare horizons |
| `csv/e1_R_rule_common.csv`, `csv/e1_V_rule_common.csv` | the same on trades measurable under both R and V — use these to compare R with V |
| `csv/excl_*.csv` | one row per stratum (side, leg, price band, time left, era) and horizon: how many trades there were, how many were excluded and why (each reason in its own column), and how many reached the cell. The columns add up: archive = excluded + eligible, eligible = baseline undefined + baseline defined, and so on |
| `csv/ledger_windows.csv` | one row per 15-minute window (1,752): whether it was excluded and why, how many trades it had, and its longest gap without quotes on each leg |
| `csv/ledger_sessions.csv` | one row per recorder session (4): first and last timestamp |
| `e1_population_counts.json` | the totals: trades, exclusions, measurable trades per horizon, and 51 checks that the totals add up |
| `e1_ledger_windows.json`, `e1_ledger_sessions.json` | the two ledgers above with full detail |
| `e1_run_log.json` | when and how the measurement ran (not part of the reproducibility check) |

### `quality_check/` — how trustworthy the data is (written by `../code/quality_check/task7_quality_report.py`)

| File | What it is |
|---|---|
| `qa/qa_summary.csv` | **start here**: one row per day plus an `ALL` row — lines read, malformed lines, windows expected and observed, trades, reconnects, timing, cross-checks against Polymarket's trade API |
| `qa/qa_YYYYMMDD.json` | the full check for one day, in seven numbered sections: 1 integrity and coverage, 2 identity and accounting, 3 timing, 4 cross-check against the trade API, 5 data availability, 6 composition, 7 the measurement's eligibility rules applied to that day. `not_evaluated` lists what was not checked |
| `qa/silence_windows.csv` | one row per window and leg: the longest stretch without a quote update (over 60 seconds excludes the window) |
| `qa/session_ledger.csv` | the four recorder sessions and their launch settings |
| `input_manifest.json` | the list of every archive file with its fingerprint (SHA-256) and classification; the measurement reads only the files listed here |
| `run_log.json` | when and how the check ran |
| `side_chain_check/` | the on-chain check of the BUY/SELL labels (written by `../code/quality_check/task7_side_chain_check.py`, decoder B by Astra): a random sample of trades compared with their settlement on the blockchain. Its own README explains the files |
| `completeness_check/` | the chain-originated check for trades missing from the recording (written by `../code/quality_check/task7_completeness_check.py`, decoder B by Astra): 60 random windows, every settlement looked up in the recording. Its own README explains the files |

Daily window counts overlap: a window that crosses midnight appears in two days. For the whole run, use
`run_population_counts` in section 7 of any daily file (identical in all of them) or
`measurement/e1_population_counts.json`. Do not add up the daily window counts.

### `admission/` — the approval record

| File | What it is |
|---|---|
| `admission.json` | written by `../code/admission/make_admission.py`; ties the measurement to the approved data: the 22 recorder files with their fingerprints, all 1,752 windows, the report version, and your DATA_MAP listing of 2026-10-05 |
| `admission_bound_report_r6.md` | the exact report version `admission.json` refers to, kept so the run can be repeated |

DATA_MAP.md was extended on 2026-10-08 with the on-chain side-check entry, so it no longer hashes to the version
`admission.json` binds. That version (`97fab34b…`) is preserved outside git as
`C:\polybot_recorder\task7_runs\admission_bound_DATA_MAP_97fab34b.md`; pass it as `--data-map` to repeat the E1 run.

## What the outputs cannot tell you

They describe how the recorded midpoint moved around recorded trades. They do not identify informed
traders, prove the Glosten–Milgrom mechanism, separate a trade's own effect on the quote from news,
or say anything about profitability. §6 of the report explains this.
