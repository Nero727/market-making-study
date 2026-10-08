# Did the recording miss trades? A chain-originated completeness check (QMS #96 design, QMS #97 decoder B)

**Result: OMISSIONS OBSERVED.** In a random sample of 60 fifteen-minute windows, 432 of 47,428 trades that
settled on the blockchain (0.91%) have no notification in our recording. That is 2.89% before September 20 and
0.31% from that date. The observed omission rates are 0.92% for BUY and 0.83% for SELL. Including
the missing trades raises the sampled BUY share by 0.0096 percentage points; it remains BUY-dominated.

## Why this check exists

The side check (`../side_chain_check/`) started from recorded notifications and looked them up on the chain. It
could confirm what was recorded, but not find what was missing. On 2026-10-08 the operator asked for a
completeness check approved by Astra. Astra agreed the design with changes at QMS #96 and wrote the independent
decoder blind at QMS #97.

## What was done

1. **Frame.** All 1,750 fifteen-minute windows lying wholly inside the recording span, 2026-09-16 10:40:27 to
   2026-10-04 16:15:01 UTC. They comprise the 1,737 windows the analysis retains and the 13 it excludes; the
   exclusions are not applied, so bad windows cannot be selected away. One market per 900-second slot, no gaps.
   Every market's UP/DN token pair is stable in the recording. The contract-derived pair was checked at two
   providers for all 65 sampled markets; QMS #98 independently re-derived all 1,750 pairs offline from the pinned CTF logic.
2. **Samples**, sealed before any chain enumeration:
   - **R**, the main sample: 60 windows by seeded hash ranking (seed 20261009), of which 59 are retained and 1
     excluded, covering 17 dates.
   - **T**, a targeted diagnostic: the 5 retained windows, outside R, with the most trade-API records missing
     from our feed. T is reported separately and never enters R's population estimates.
3. **Chain enumeration.** For each window, every settlement event of three types between 120 s before the window
   and 120 s after it: Polymarket V2 OrdersMatched from any contract, V1 OrdersMatched and V1 OrderFilled. The
   query carried no contract-address filter and ran at two providers with different chunk sizes: Tenderly with up
   to 250 blocks per request and drpc with up to 100.
   - The two full event sets were identical in all 65 windows: 1,192,294 events at provider A.
   - Coverage was contiguous, with no failed blocks and no reorged logs; every block was finalized.
   - Settlement events for our tokens came only from the main V2 exchange. Other V2-style and V1-style contracts
     appear, but none touches our tokens.
4. **Two decoders.** Decoder A is in `../../../code/quality_check/task7_completeness_check.py`. Decoder B was
   written by Astra independently and run without the recording. Both found the same 60,279 settlement groups
   of our tokens, identical in all 15 fields.
5. **Linkage.** Each settlement is linked to the recording by transaction hash and token only, never by side,
   size or price.
   - **Missing:** a settlement with no notification anywhere in the recording. Each one is confirmed by fetching
     its receipt from both providers.
   - **Settlement window:** the primary population is settlements whose block time lies in the core
     [window start + 10 s, window end − 10 s). The full window and its two 10-second edge strips are reported too.
6. **Reverse direction.** Every recorded notification whose venue time is in the core is looked up on the chain,
   by receipt if it falls outside the pull.

## Results (R: 60 random windows)

| | Value |
|---|---|
| Settled trades in the cores | 47,428 |
| Linked to a recorded notification | 46,996 |
| **Settled but not recorded** | **432 (0.91%)**, window-bootstrap 95% interval 0.57–1.32% |
| Unresolved or ambiguous | 0 |
| Windows with at least one miss | 41 of 60; 19 have none, the worst has 65 of 1,221 (5.3%) |
| Before Sept 20 / from Sept 20 | 2.89% (319 of 11,021, 17 windows) / 0.31% (113 of 36,407, 43 windows) |
| Buys / sells | 0.92% (387 of 41,994) / 0.83% (45 of 5,434); sell minus buy, 95% interval −0.45 to +0.27 points |
| UP / DN | 0.99% / 0.82% |
| Settlement-price bands | 0.31% to 1.14% |
| Minutes left: under 3 / 3–8 / 8–15 | 1.19% / 0.88% / 0.82% |
| Within ±30 s of a feed reconnection, error or close event, or a book silence over 60 s | 64 of 432 misses (15%), against 314 of 47,428 settled trades (0.7%) |
| Missed trades that Polymarket's trade API has | 350 of 432 |
| Buy share: all settled / recorded subset, chain side / recorded subset, recorded side | 88.54% / 88.53% / 88.53% |
| Side or size disagreements among the 46,996 linked pairs | 0 / 0 |
| Recorded notifications in the cores whose transaction failed on-chain | 7 of 46,819 |

The bootstrap resamples the 60 windows (10,000 replicates, seed 20261010). Its intervals are approximate;
rare or concentrated omissions limit their precision. The rates are settlement-weighted ratios. T and the
single excluded R window are descriptive only and have no population confidence interval.

- **Edges and retained windows.** The full windows add 8 misses in the 1,142 trades of the edge strips. The
  retained subset of R gives 430 of 46,882, across 40 of its 59 windows. Its BUY shares are 41,517/46,882
  (88.5564%) for all settlements and 41,131/46,452 (88.5452%) for captured settlements, with chain and WS
  sides agreeing in the captured subset.
- **Timing association.** The ±30 s comparison mixes the block clock with the recorder's receipt clock. It is
  an association, not a cause.
- **Targeted windows (T, diagnostic only).** 1,040 of 10,291 settled trades were missed (10.1%); per window,
  6.4% to 31.1%.
  - In the reverse direction, 6 recorded notifications belong to failed transactions.
  - 4 have no receipt at either provider.
- **Trade-API records missing from our feed, in the R windows.** 350 identities settled inside the core,
  exactly the 350 confirmed misses with an API row. Each has one same-token row within QA's WS coverage
  envelope; 82 core misses have no API row. Of 37 identities settling in the pull outside the core, 8
  are in the nominal edge strips and 29 in the outer padding. The remaining 872 have receipts confirming
  settlement before the pull and API trade times before it. In T, 841 core misses have one same-token
  API row within QA coverage and 199 have none; 9 further identities settle in the pull outside the
  core (8 edge, 1 outer padding), and 62 settle before the pull.

## What this does and does not show

- It measures how often the recording missed trades in a random sample of windows. It does not certify the
  whole archive.
- The SELL-minus-BUY omission-rate interval is −0.45 to +0.27 percentage points. It includes zero
  but does not establish equal capture rates. The small observed BUY-share change does not estimate
  the effect on the full archive or on E1 revisions.
- The misses concentrate in some windows and in the period before September 20, which the paper already
  reports separately as the less clean era.
- E1 describes recorded notifications and was **not** re-estimated. Missing notifications lack their
  paired WS venue and receipt timestamps, although recorded quotes and API timestamps may exist. The
  effect of omissions and failed-transaction notifications on midpoint revisions was not assessed.
  All seven failed-transaction notifications in R occur in retained windows; their per-cell E1
  eligibility and influence were not measured. A failed transaction does not establish that the order
  never executed through a later transaction. Neither the omission rate nor its side comparison bounds
  changes to E1's pooled or equal-window statistics.

## Files

| File | Content |
|---|---|
| `frame_seal.json` | Pins, span, frame census, token checks, rules, seeds, disclosure of earlier probes, sample hash |
| `frame.json`, `sample.json` | The 1,750-window frame and the sealed R and T samples |
| `decoder_comparison.json` | Decoder A against decoder B: 0 differences |
| `linkage.json.gz` | One record per settlement group in the pulls: status, side, shares, times, receipt evidence for misses |
| `absences.csv` | Every confirmed miss: R and T, core and edge strips |
| `per_window.csv` | Per-window totals and misses, by side |
| `reverse.json.gz` | Recorded notifications looked up on the chain |
| `sidecar_diagnostic.json` | Trade-API records missing from the feed, located on the chain |
| `result.json` | All figures above, including breakdowns and bootstrap intervals |
| `trade_rejects.json` | Rejected trade messages for the sampled markets (none) |

Kept outside git in `C:\polybot_recorder\task7_runs\completeness_check_2026-10-08\`:
- the raw event pulls from both providers (317 MB);
- 20,172 event-block headers, additional bracketing headers (21,605 cached headers total), and the receipts;
- `fetch_manifest.json`, which records the sha256 of every chunk and header;
- `sealed\chain_events_A.json`, decoder A's output;
- `decoder_B\`, Astra's package with its `SHA256SUMS`.

Code versions: the frame was sealed under script sha256 `b9a55b72…`, the fetch ran under `89c14e63…` and decode
under `0b972b93…`. Match and stats ran under `ef6c2fae…`. These execution pins are recorded in the
artifacts; QMS #98 independently reproduced the frame, samples, linkage and statistics from the
current source and saved inputs, but did not verify the historical source diffs because the earlier
source bytes were not available in the review packet. Preserve these version pins when applying
the QMS #98 reporting repairs, and record the new code pin separately.
