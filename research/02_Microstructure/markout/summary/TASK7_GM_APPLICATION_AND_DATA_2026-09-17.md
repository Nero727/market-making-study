# Task 7 — Glosten–Milgrom on Polymarket m15

*Theoretical application and empirical feasibility; working design and data
chapter, 2026-09-17, QMS #80 revisions 15–16. Authored and self-reviewed by Astra
at the operator's request; the implementation was independently certified at QMS #90. Authorization state is
tracked in the §1 status note: the quality-report code and the E1 implementation
with synthetic fixtures are authorized. The operator authorized the frozen source on
2026-10-05 (§3.8); the full-archive QA ran on 2026-10-06 and the population binding is
generated mechanically from it under the #90 certificate. Dune execution and trading are not authorized.*

## 1. The question and the sequence

*Status 2026-10-06 (after QMS #90): the E1-first contract (§4) was approved for implementation at
QMS #84 and clarified at #85. Astra built stage 2 at #86; the fresh independent Astra review #87
returned REVISE with nine reproduced findings; Astra repaired them at #88; the same independent
reviewer CERTIFIED the repaired implementation at **QMS #90** (QA script for the full-archive run; E1 for
the bound archive run once the population binding is generated mechanically). Under the operator's
review rules, only findings demonstrated on the real archive could block. The full-archive QA ran on
2026-10-06 (§3.8 records its evidence). The operator's source decision is recorded in DATA_MAP (§3.8);
no second operator approval is required (Astra #89, #90). The results review **QMS #91 BLOCKED** the first
results: floating-point midpoints turned exactly-zero revisions positive (B1), and four report statements
were wrong or unsupported (B2–B4). Under the operator's rule — a blocking real-data problem is fixed
minimally, proven by a test plus a real-data check, and re-issued without another full review round — E1 now
computes revisions in exact decimal arithmetic, all 96 cells the reviewer reconstructed independently match
its exact values, and §5/§6 were rewritten from the repaired outputs. These are the re-issued results.*

Authorship: §1's question, §2, §3.1–3.6 and §3.7 originate in Astra's QMS #80 work;
§2.1, §2.2, §3.6a, §3.8 and §4–§7 were developed by Fable through #84 and Opus from
#85. Astra's #86/#88 builder amendments are recorded in §7. Independent review is
kept separate from authorship and self-testing.

Can Glosten–Milgrom's account of information and quote acceptance help us
understand Polymarket m15, and which parts could our observations describe?
The object is the market, not the 0x8dxd wallet. The goals are an intelligible
research project and foundations for our own market-making system, not an
inference about another wallet's profitability or private information.

This is the single task-7 report file, currently a working scope and data
chapter. It supersedes the wallet markout design by the operator's QMS #79
scope decision, implemented at QMS #80 r15 and consolidated at r16.
The superseded file is removed from the working tree, not from Git history.
Its approved QMS #78 body remains recoverable at commit
`2a38edef1a233b472dd9b111b7b329eb273becf6`, path
`research/02_Microstructure/markout/TASK7_MARKOUT_DESIGN_V0_1_2026-09-10.md`:
394 LF lines, canonical LF/git-blob SHA-256
`c120cd911df93259c25fcd926a8fa53eac5f161e40697a4d9d0be7582b4a1b0e`.
That is a historical citation, not a live file link or implementation authority.
The directory name `markout/` is retained for stable links; it does not define
the new scope. This file will evolve into the completed task-7 report.

The sequence is:

1. **Theoretical deliverable first:** explain the model through Proposition 1
   (the operator's current reading, through local PDF page 11), its assumptions,
   the CLOB mapping and its limits. Section 2 is the foundation, not a claim
   that the complete theoretical application has been delivered.
2. **Bounded source-feasibility audit:** establish what is recorded, when, with
   what omissions and event semantics. Section 3 records a provisional first
   inspection and the questions the audit must close. Forward collection runs
   alongside theory because it needs lead time; collection does not select an
   estimand or bypass the theoretical deliverable.
3. **Empirical design and data-contract amendment:** after feasibility is known,
   specify populations, references, horizons, exclusions, weights, comparisons,
   uncertainty and outputs; obtain the required review and authorization before
   implementation or market-level empirical claims.

Still unwritten: the full assumption-by-assumption theoretical application and
the reproducible completed source audit. The market-level empirical measurement
contract is approved for implementation in §4 (E1 only); implementation and full QA await certification.
The superseded wallet contract's formulas, thresholds,
population gates and output schema do not silently become that contract.

## 2. The paper's frame, through page 11

The trader's reservation value is `Z_t = rho_t E[V | F_t]` (equation (1),
page 8). The trader buys above the dealer's ask threshold, sells below the
bid threshold, or does not trade: buy when `Z_t > A_t`, sell when `Z_t < B_t`.
The dealer's competitive quotes satisfy
`A_t = E[V | S_t, Z_t > A_t]` and
`B_t = E[V | S_t, Z_t < B_t]` (equation (4), page 9).
Zero expected profit is conditional on each trade direction separately.

Proposition 1 places the dealer's expectation between the quotes;
strict inequalities require its stated positive-probability conditions,
not merely the possibility of an informed trader. The statement is at the
bottom of page 10, proof and interpretation on page 11. In the model,
the dealer's value expectation rises after a sale to an arriving buyer and
falls after a purchase from an arriving seller. The page-10 restrictions
separate patience from value information; page 8 permits different patience
distributions for informed and uninformed traders. Type and patience are not
assumed independent. These are the theoretical statements retained from the
QMS #78 reading review; no later proposition is invoked here.

| Paper object | Proposed Polymarket counterpart and limitation |
|---|---|
| Competitive dealer's bid and ask | CLOB touch supplied by multiple resting participants; no single specialist or observed common information set |
| Arrival accepting a quote | A reported WS trade notification, pending event/side/constituent reconciliation; not yet a certified execution event |
| Random asset value `V` | A leg's binary settlement payoff is our specialization; authoritative settlement mapping would be needed if used |
| Dealer's conditional expectation | Unobserved; midpoint is an observable reference proxy, not an identified market expectation |
| Private information and patience | Unobserved; side-conditioned price movements do not identify trader type or cause |

The market-level framing is more relevant to our objective than one wallet's
fills, but it does not fix the model-to-data gap. Equation (4) does not predict
the future midpoint of this CLOB at a chosen horizon. A reference drift is not
the information a quote "covered", and a markout need not be zero. Inventory,
public news, cancellations and other trades remain alternative explanations
for observed movement. Neither price movements nor fill prices establish
execution economics, fees, rebates or profitable market making.

The future empirical question is descriptive: how do observable quotes change
around reported trade notifications, conditional on side and leg? Exact
execution-by-execution reconstruction of the model is not claimed. Snapshot
references remain snapshot-based even when their cadence improves.
Later propositions are outside this document's scope.

### 2.1 A stylized binary illustration of the conditional-expectation mechanism

*Added 2026-10-04 by Fable; revised 2026-10-04 after Astra's QMS #81 review; status: under review,
not audited. This is an illustration, not the paper: besides the paper's setting it assumes a binary
value, perfectly informed arrivals, a fixed informed-arrival probability `theta` drawn independently
of the value, unit trades and compulsory 50/50 uninformed trading. Domain: `0 < p < 1`,
`0 <= theta < 1`. It has no clock, no inventory and no costs. Its only purpose is to show the
mechanism in numbers.*

Let the leg pay `V = 1` if it wins and `V = 0` otherwise, and let the dealer's current belief be
`p = P(V = 1)`. A fraction `theta` of arriving traders know `V` (they buy if `V = 1`, sell if
`V = 0`); the rest trade for reasons unrelated to `V`, buying or selling with equal probability. The
dealer cannot tell the two kinds apart, so — provided `theta > 0` — a buy order is *evidence*: it is
more likely to come from someone who knows `V = 1` (at `theta = 0` trade direction carries no value
information and `A = B = p`). Bayes' rule gives the competitive quotes of equation (4):

    A = E[V | buy]  = p (1 + theta) / (1 - theta + 2 theta p)
    B = E[V | sell] = p (1 - theta) / (1 + theta - 2 theta p)

| belief `p` | informed share `theta` | ask `A` | bid `B` | spread `A - B` |
|---:|---:|---:|---:|---:|
| 0.50 | 0.20 | 0.6000 | 0.4000 | 0.2000 |
| 0.90 | 0.20 | 0.9310 | 0.8571 | 0.0739 |
| 0.50 | 0.05 | 0.5250 | 0.4750 | 0.0500 |
| 0.50 | 0.01 | 0.5050 | 0.4950 | 0.0100 |

Two things to read off the table:

1. **The spread exists with zero inventory and zero costs.** At `p = 0.5` the spread equals `theta`
   exactly: the dealer's protection against being picked off *is* the spread. This is Proposition 1
   in numbers — `A > p > B` whenever some arriving trader may be informed.
2. **At a fixed `theta`, the spread narrows as the belief approaches certainty** (`p -> 1` or `0`),
   because an informed buy at `p = 0.9` is only weakly informative. The toy has no clock: this says
   nothing about how beliefs move as the window's expiry approaches, whether the CLOB midpoint
   reaches an endpoint before expiry, or whether observed spreads shrink with time-to-expiry. Those
   are empirical questions, not predictions of the toy.

The last row (`theta = 0.01`, spread 0.0100) is an illustration of scale only. It is not a comparison
with any observed Polymarket spread and not an estimate of `theta`: the unobserved parameter was chosen
to produce the number. Fees, tick size and competition among resting participants are all outside the
toy.

The toy explains why accepting a quote can convey information. Our empirical measurement instead
describes movements of an observed midpoint around trade notifications. It does not directly observe
the dealer's belief revision, and `A - p` or `p - B` in the toy are revisions of a model dealer's
conditional expectation, not observed CLOB quantities. The paper itself contains a future revelation
time `T_0` (pages 6–11); the m15 settlement time is therefore a specialization of the paper's setting,
not a feature the paper lacks.

### 2.2 Where Glosten–Milgrom falls short for this analysis

*Added 2026-10-04 by Fable at the operator's request; corrected the same day after Astra's QMS #82
review (my first draft attributed to the paper several omissions that pages 7–9 do not have); under
review, not audited. The point is not to discard the paper — it is the right lens for the question
"do recorded quotes move in the direction of recorded trades?" — but to be exact about what the model, and separately our observation of it, cannot
do for Polymarket m15, so §4's result is read as a descriptive proxy and not as a test of the model.*

Two kinds of limitation are kept apart below: **model limitations** (things the paper does not
specify for this venue) and **observation limitations** (things our tape cannot show whatever the
model says).

**Model limitations — what the paper leaves unspecified for m15**

1. **One competitive dealer versus a limit-order book.** The paper motivates its zero-profit quotes
   by competition (page 9), but the quoted prices are still one dealer's conditional expectations.
   Polymarket's touch is set by whichever of many resting limit orders is most aggressive, each with
   its own information and inventory; there is no single `E[V | buy]` being quoted and the
   participant at the best price may be the least informed. "The dealer's belief" is therefore not an
   observable object here.
2. **Omitted inventory costs and risk constraints.** The paper's dealer prices only information.
   Real resting participants also skew quotes to manage inventory and risk (Ho–Stoll, task 8;
   Avellaneda–Stoikov, task 9). A quote that moves after a trade may reflect inventory management
   rather than belief revision; the paper does not separate the two and neither does §4.
3. **No specified time-to-expiry calibration.** The paper does have clock time: public information
   `H_t` is defined up to time `t` (page 8) and the value is revealed at `T_0`. What it does not
   give is any calibration of how informed share, arrival rates or quotes should depend on the
   minutes remaining in a 15-minute window. §4 stratifies by time-to-expiry because that dependence
   is an empirical question the model leaves open — not because the model has no clock.
4. **A public signal whose relation to the payoff is unspecified.** The paper permits public
   announcements and history-dependent arrivals (page 8). It does not specify how a continuously
   observed public price — BTC spot as we record it from BIN/CB, which is related to but is not the
   market's specified resolution source (an in-sample market resolves on a Chainlink TWAP, §4.6) — maps into the dealer's
   update. How much of an observed quote change follows the trade rather than spot is therefore
   unidentified in this application; the deferred E3 (§4.6) is the first attempt to describe it.
5. **Settlement by mint and merge.** The paper's trade has a counterparty on the other side of the
   same asset. On Polymarket a buy of UP may be matched against a buy of DN through the exchange
   minting a complete set. That complicates the mapping of counterparties and exposures — who bears
   the adverse selection of a given match — but it does not mean adverse selection cannot apply to
   such matches. §3 cannot yet see the settlement route at all.
6. **Discreteness, fees and rebates.** The paper's spread is continuous and costless. Here prices
   move on a tick grid and takers pay a price-dependent fee while makers may receive rebates, so an
   observed spread may be affected by them in ways that are not information; no identified, additive
   cost component of the observed spread is asserted here. The applicable tick
   size and fee regime for the sample period are not pinned in this report and require
   sample-specific support before any spread is interpreted; §2.1's `theta = 0.01` row is a scale
   illustration, not a comparison.
7. **No calibrated model of strategic order sizing and scheduling.** The paper explicitly allows an
   informed investor to submit several orders of arbitrary total amount and to be informed through
   superior analysis of public information (page 7). What this application lacks is any calibrated
   account of how informed flow splits and times orders on this venue (the Kyle tradition). Trade
   size is not stratified in §4; it is reported only in the composition tables (§3.7).

**Observation limitations — what our tape cannot show**

8. **The model's event sequence has no counterpart in a sampled tape.** Our book is a throttled
   100 ms snapshot stream and our trades are notifications whose venue timestamps can precede the
   book rows received before them (§3.3). The paper's quote-then-trade-then-revision sequence is
   replaced by two explicitly different clocks (§4.1); the unit of analysis is a notification, not a
   fill; and E1 measures movement between selected pre- and post-notification references, not the
   movement that occurred after a particular execution.
9. **Venue completeness and execution identity are not established** (§3.4): the tape is a
   candidate source pending audit, and a transaction hash does not identify a fill.

What the paper still gives us, and why it stays task 7's anchor: the single clean idea that a spread
can exist for informational reasons alone, and that accepting a quote is itself evidence about
value. Everything the model leaves unspecified for this venue — inventory and risk, the
time-to-expiry profile, the spot-to-payoff link, settlement routes, ticks and fees — is either the
subject of a later task or a reason §6 states the result as "observed midpoint movement in the
reported trade direction" and nothing more. Movement in the trade direction is movement potentially
adverse to the passive counterparty; it is not movement "against" the trade.

## 3. Data: what we have and what is unresolved

### 3.1 Status, provenance and deployment

**CANDIDATE, not an authoritative study source.** This chapter is the
operator-requested inspection of candidate-source quality, not a strategy
result or source certification. DATA_MAP.md remains the canonical contract;
neither it nor AGENTS.md is amended here. The September sources require an
explicit contract amendment and source audit before market-level empirical
claims. Historical observations are descriptions, hypotheses and calibrations,
not confirmatory economic evidence. This inspected sample is exploratory;
it cannot later be called untouched-forward evaluation data.

The deployed recorder build is
`7ecf436beab48094ae7fc2087daca9e641101a7598afb324b118be4bf64418e6`,
schema 3, direct systemd supervision. The reported cutover started v3 at
2026-09-16 10:40:27Z, session `1789555227`; its session header independently
records that session, schema and profile. The build/install and supervisor
claims come from the operator-relayed QMS #80 r13 deployment record, not a
new live-box inspection. The reported 43 s stop-to-start deployment interval
is **not** a measured per-stream missing-data duration.

Streams: PM_BOOK, PM_TRADE, BIN and CB. Scope: m15 only; PM throttle 100 ms,
spot throttle 50 ms, depth limit 999, book keepalive 1 s, staleness setting
30 s, no duration or drop-test flags. Depth 999 is a configuration cap,
not proof of complete venue depth at every instant.

| Source | Role | Limitation |
|---|---|---|
| S1: recorder WS tape | Book observations and WS trade notifications with shared receive clock, source timestamps and raw trade payloads | Elementary observation is a notification, not a certified constituent fill; missing notifications are not counted by logger counters |
| S2: Data API sidecar v6 | Independent retrieval route with transaction hash, token, side, size, price and API trade timestamp | Delayed retrieval, pagination and differing field semantics; not proven complete or execution-time authoritative |
| S3: chain / Dune | Prospective event identity and constituent/settlement reconciliation | Task-7 pipeline and reconciliation harness unbuilt; Dune execution/spending on hold |

These S1/S2/S3 labels are local to this chapter, not the task-4 source index.
A transaction hash identifies a transaction, not a unique constituent fill.
MINT/MERGE/other routing and side semantics require reconciliation; do not
call minting "no order-book counterparty" or transfer the wallet tape's
phantom-SELL exclusion to this new source without an audit.

### 3.2 Frozen first upload and reproduction basis

The operator's upload is dated 2026-09-16T12:07:50Z. Input locator on the
inspection PC: `G:\Meine Ablage\Task 7 GM Data`; future code must use an
explicit configured input root, not embed this machine-specific location.
The following are **raw compressed-byte SHA-256**, not text-normalized pins:

| Input | Bytes | SHA-256 |
|---|---:|---|
| `recorder_1789555227_20260916.jsonl.gz` | 9,795,358 | `7ccf7c63e55fecc65985257d859d5c890b4163e6abf7df4ed80300f2af4b34ca` |
| `venue_trades_20260916.jsonl.gz` | 1,997,707 | `30d05aec6eed9ac136fd3bc1ac618c797f528d3cee97ccae66b681adab0e7149` |

**Provenance correction at write time:** on 2026-09-17 these names contain
larger files, not the frozen upload bytes above. The original compressed
hashes are historical r14 identities, not freshly verified current pins.
Current raw-byte pins are:

| Current input (same basename as above) | Bytes | SHA-256 |
|---|---:|---|
| Recorder | 83,661,889 | `9f5d2e228961a6e7db05da700afe706cd3363d617589b8342e2f1e853ce836f0` |
| Sidecar | 3,883,628 | `ae7abe40788b2e85816fa3453d9704cb91afcbd0412e9e84daf9e00b810ed9fc` |

The first-pass numbers below are re-derived at write time from the current
files' tape-order prefixes: stop inclusively at the recorder row whose `t`
is `1789560464.968512` and sidecar row whose `ts_recorded` is
`1789560450.7088819` (the r14 recorded endpoints), respectively the first
157,929 and 30,012 JSON lines. These prefixes reproduce
the listed diagnostics; that is not proof of byte identity to the original
compressed upload. Obtain the original version if available and retain
immutable, separately named uploads henceforth. No full-day update is inferred
from this prefix inspection, and the source-admission audit remains open.

Method: decompress and parse every JSON line; classify by `src` / `event`;
retain tape order; for each PM_TRADE select the preceding PM_BOOK with the
same `(cid, leg)`; compute receive-age without filtering book validity;
compute cadence within each `(cid, leg)`; use unweighted linear-interpolation
quantiles (NumPy default). Join sources by exact transaction hash for the
diagnostic below, after checking hashes are unique within each supplied
trade tape. This is a first-pass calculation, not a delivered audit pipeline.

Recorder receive span: 10:40:27.392Z to 12:07:44.969Z, approximately 87.3 min.
Both files parse without malformed JSON lines. Recorder rows: PM_BOOK 97,622;
PM_TRADE 4,349; BIN 40,937; CB 14,793. Seven windows are discovered; the first
is startup-partial and the last upload-partial. Six reaped windows have exact
trade-row/counter agreement (173, 318, 1,010, 652, 741, 1,010); all their
reject, invalid-field and missing-hash counters are zero. A reap does not
make the first window fully observed from its nominal start.

All 4,349/4,349 PM_TRADE rows have a transaction hash (100%; no exclusions),
and all hashes are distinct in this file; zero PM_TRADE_REJECT rows and
zero `inv`-flagged trade rows. This establishes internal logging consistency,
not venue-wide completeness or one-to-one constituent-fill identity.

| Timing diagnostic | Population / exclusions | Median | p90 | p99 | Maximum |
|---|---|---:|---:|---:|---:|
| Same-leg book inter-row gap | 97,608 adjacent pairs across 14 window-leg streams; first row of each excluded | 104.5 ms | 124.7 ms | 885.4 ms | 1,379.3 ms |
| **Preceding book age in receive order** | All 4,349 notifications, seven windows; no book-validity exclusions | 50.14 ms | 92.90 ms | 108.50 ms | 514.28 ms |
| Trade receive minus venue timestamp | All 4,349 notifications; no exclusions | 15.73 ms | 92.92 ms | 370.21 ms | 4.753 s |

### 3.3 Ordering is the central limitation

Every notification has a preceding same-leg recorded book. It is false to
infer that every execution therefore has a valid observed pre-execution quote.
Among the 4,349 selected books (no exclusions):

- 398/4,349 (9.15%) carry a venue timestamp **later** than the trade's;
  inversions occur in all seven windows, maximum 4.712 s.
- 31 have equal venue timestamps; two have no book venue timestamp;
  3,918 have strictly earlier venue timestamps.
- 47 are unsuitable under a strictly uncrossed, two-sided midpoint rule:
  34 lack a side and 13 are locked. These cases can overlap the timing cases.

Keep two analyses conceptually separate:

1. **Receive-time:** what book had been observed when the trade notification
   arrived? Use receive order/clock, disclose source-time inversions, and do
   not call the starting reference a pre-execution quote.
2. **Venue-timestamp:** what eligible book bears a strictly earlier source
   timestamp than the trade? Define ties, conflicting same-time observations,
   missing timestamps and ordering conflicts explicitly; unresolved references
   are undefined and counted. A retrospectively source-time-sorted reference
   must also disclose whether it was available at notification receipt.

Neither clock establishes a total execution order merely because fields share
units. Keepalives must be distinguished from genuine observed updates; a recent
re-emission does not prove a recently refreshed book. The roughly 100 ms cadence
is promising for descriptive changes over seconds, not proof of immediate
execution-price impact. Test freshness and ordering sensitivities, and report
eligible/common populations per horizon. Longer horizons do not automatically
repair a contaminated starting reference. Final caps, horizons and tie rules
belong to the future empirical contract, not an inherited wallet contract.

### 3.4 Cross-source reconciliation remains open

These are distinct transaction-hash counts on the seven overlapping cids,
without nominal-time or subscription-coverage exclusions:

| UTC window start, 2026-09-16 | WS | Sidecar | Shared | WS-only | Sidecar-only |
|---|---:|---:|---:|---:|---:|
| 10:30 (startup partial) | 173 | 329 | 0 | 173 | 329 |
| 10:45 | 318 | 280 | 272 | 46 | 8 |
| 11:00 | 1,010 | 592 | 560 | 450 | 32 |
| 11:15 | 652 | 496 | 478 | 174 | 18 |
| 11:30 | 741 | 782 | 741 | 0 | 41 |
| 11:45 | 1,010 | 1,023 | 946 | 64 | 77 |
| 12:00 (upload partial) | 445 | 242 | 220 | 225 | 22 |
| Total | 4,349 | 3,744 | 3,217 | 1,132 | 527 |

All 329 first-window sidecar-only records have API trade timestamps before
recorder start; they are not evidence of WS loss during capture. The first
six sidecar windows already have `window_complete` markers. Thus pending
window-end backfill cannot alone explain the 11:00 window's 450 WS-only hashes.
The marker establishes completion of the sidecar procedure, not venue coverage.
Other residuals need event-level investigation, not automatic classification
as lost WS fills. Sidecar records can predate nominal window starts.

For the 3,217 shared hashes, token and side agree; size agrees within `1e-6`.
On that same population, 205 have absolute price differences greater than
0.001, with maximum absolute difference 0.005. Sidecar trade timestamps are
1.102–4.975 s later than WS venue timestamps, median 2.929 s. Sidecar recording
delay relative to its own trade timestamp has median 276.9 s on the matched
population. Do not silently substitute sidecar prices or timestamps. Rounding,
aggregation and timestamp semantics remain hypotheses to test.

The whole supplied sidecar day-to-upload file contains 26,362 trade rows and
1,663 `page_full_possible_hole` markers; the latter are warnings, not a count
of missing trades. They are not restricted to the seven overlapping markets.

**Next test:** preserve this upload unchanged and obtain a later settled
re-extraction of these exact markets under separately authorized retrieval.
Compare hash sets and complete field tuples before/after; separate observations
before subscription, inside common coverage and after the upload cutoff;
measure whether results stabilize. Reconcile remaining cases with receipts,
ordered chain logs and constituent amounts, including multiple events per
transaction, without reusing a constituent to satisfy multiple matches.
Neither source is the completeness oracle. This document authorizes no query.

### 3.5 Composition is not an explanation

BUY is 3,783/4,349 WS notifications (86.99%); SELL is 566/4,349. UP/DN counts
are 2,349/2,000. Whole sidecar day-to-upload BUY is 23,259/26,362 (88.23%).
These percentages exclude nothing within their respective trade-row sets;
the sources cover different time/market populations and are not a matched
comparison. Side and leg stay separate: buying DN is not an upward BTC signal.
The cause of BUY dominance is unestablished. Check semantics, settlement
routes, price bands and matched/unmatched subsets; do not force balancing.

### 3.5a On-chain validation of the side label (added 2026-10-08; plan QMS #93, decoder B QMS #94)

**Why.** Every E1 result is signed by the WS `side` field, read as the taker's side. Until this check
it had been compared only with Polymarket's trade API (agreement in all 1,225,111 unambiguous 1:1
pairs), and both feeds are Polymarket's. On 2026-09-15 Opus judged chain data unnecessary for a
market-level GM test and Dune went on hold (QMS #80); that left the sign of every result validated
only within Polymarket. The operator challenged this on 2026-10-08, and Astra agreed the plan with
changes at QMS #93.

**Method** (`code/quality_check/task7_side_chain_check.py`; outputs in
`outputs/quality_check/side_chain_check/`, which has a README).

- **Frame.** All PM_TRADE rows of the 22 pinned v3 recorder files, after verifying the archive
  self-pin, the input manifest and all 42 selected files' raw sha256. The frame reproduces exactly:
  N 1,535,441; BUY 1,376,101; SELL 159,340; BUY UP/DN 713,829/662,272; SELL UP/DN 91,856/67,484;
  every day's N, BUY and side-by-leg count; 0 normalisation differences; 0 reject rows. Applying
  the QA's trade-API status definition to every frame row reproduces its aggregate counts exactly:
  shared_1to1 1,225,111, ws_only 309,888,
  ambiguous 442 (410 BUY / 32 SELL), null_tx 0. Every notification carries a transaction hash, and
  no hash occurs twice in the frame.
- **Samples.** Hash-rank simple random sampling: the k identities with the smallest
  sha256('20261008|stream|basename|line'). The three samples were sealed before any receipt was
  requested.
  - **R:** 1,000 from the whole frame.
  - **S:** 1,000 SELL-labelled notifications outside R.
  - **D:** 25 BUY and 25 SELL from the ambiguous trade-API status outside R and S. D is a
    diagnostic only.
- **Chain data.** eth_getTransactionReceipt and the block header for each of the 2,050
  transactions, from a public Polygon RPC: chain id 137, all 2,038 blocks at or below the finalized
  head, and no failures. Returned hash, log membership and block hash/number were checked on every
  receipt. The exchange code at the first and last sampled blocks is 21,037 bytes with keccak
  `0xa08da89b…fd58401`, equal to the July audit; the second provider served the historical code
  that the first refused.
- **Decoders.**
  - Decoder A decodes every V2 exchange OrderFilled and OrdersMatched event. It pairs each
    OrdersMatched with the OrderFilled immediately before it: same emitter, order hash, owner, side,
    token and both amounts, with the exchange as taker. That is the order in which the pinned source
    emits them.
  - Decoder B was written by Astra from the pinned ABI and source without importing decoder A. It
    was run on a label-blind packet: opaque case ID, transaction and token only.
  - The two agree on all nine compared fields in all 2,050 cases.
- **Matching rule**, frozen before unblinding:
  - candidates are the paired terminal groups of the recorded token;
  - one candidate must match the raw WS size exactly in integer base units;
  - several candidates may be separated only by an exact share amount;
  - the recorded side is never used to choose.

**Results.**

| Sample | Selected | Agree | Disagree | Unresolved |
|---|---:|---:|---:|---:|
| R | 1,000 | 1,000 | 0 | 0 |
| S | 1,000 | 1,000 | 0 | 0 |
| D | 50 | 50 | 0 | 0 |

- **Linkage.** Every transaction has exactly one terminal group of the recorded token. Its share
  amount equals the WS size exactly in all 2,050 cases.
- **Breakdowns.** R covers all 19 dates. Agreement is complete in both eras (166 pre_0920, 834
  from_0920), both legs, and both trade-API statuses (783 shared_1to1, 217 ws_only).
- **Bounds.** One-sided 95% Clopper–Pearson upper bounds on the mislabelled notification share:
  - 0.30% overall (R);
  - 0.33% for BUY labels (R's 904 buys);
  - 0.27% for SELL labels (R's 96 sells plus S).

  These use the binomial approximation to sampling without replacement. They bound notification
  labels, not window-weighted E1 means or individual cells.
- **Buy share.** The chain BUY share in R is 90.4% (Wilson 95% interval 88.4–92.1%); the frame's
  89.6% lies inside.
- **Routes in R** (descriptive): 801 groups contain a mint, 174 are direct only, 25 contain a merge;
  decoder B's independently derived, CTF-linked route labels agree case by case in all 2,050 (96 of the 801 also contain direct fills). These counts are consistent with the BUY dominance
  but do not establish its cause.
- **Timing and price.** Block time minus the WS venue timestamp is 0.66–4.51 s (median 2.26 s). The
  terminal gross amount ratio differs from the WS price by at most 0.005.

**Verdict: PASS** under the rule fixed at QMS #93.

**Limits.**
- The check found no side-label disagreements in the sampled notifications; the reported bounds
  concern the captured notification frame. It cannot detect trades the capture missed or establish
  off-chain order-arrival priority. Coverage needs a chain-originated enumeration matched back to WS
  in both directions; §3.5b does this for a random sample of windows.
- It does not explain the BUY share.
- RPC responses are cached and hash-pinned, with internal-consistency checks. Receipt-trie proofs
  were not verified.

### 3.5b Chain-originated completeness check (added 2026-10-08; design QMS #96, decoder B QMS #97)

**Why.** §3.5a starts from recorded notifications and so cannot see trades the capture never delivered.
The operator asked for a completeness check approved by Astra. Astra agreed the design with changes at
QMS #96 (replacements A–H) and wrote the independent decoder blind at QMS #97.

**Method** (`code/quality_check/task7_completeness_check.py`; outputs and README in
`outputs/quality_check/completeness_check/`).

- **Frame.** All 1,750 nominal windows wholly inside the schema-3 span (2026-09-16T10:40:27.392214Z to
  2026-10-04T16:15:01.366316Z, from the session ledger and equal to the raw row-time extrema). E1
  exclusions are not applied: 1,737 retained plus 13 excluded windows; the two partial boundary windows
  lie outside. The ledger has one cid per 900-s slot with no gaps. Every cid's UP/DN pair is stable across
  all feed_start and pm_subscribe rows.
- **Samples.** R: 60 windows by hash rank of sha256('20261009|R|wts|cid'), 59 retained and 1 excluded,
  17 dates. T: the 5 retained windows outside R with the most QA within-coverage sidecar-only rows. T is a
  diagnostic only. The frame, samples and rules were sealed before enumeration; the earlier volume and
  topic probes are disclosed in the seal.
- **Token identity.** For all 65 windows the CTF contract's position IDs (USDC.e collateral, index sets 1
  and 2) equal the recorder's pair, in order, at two providers.
- **Enumeration.**
  - Address-free eth_getLogs for V2 OrdersMatched, V1 OrdersMatched and V1 OrderFilled over the blocks
    bracketing [wts − 120, wts + 1020] by header time.
  - Provider A (Tenderly, at most 250 blocks per request) and provider B (drpc, at most 100). Errors and
    caps are split, never treated as empty.
  - The full normalized event sets are identical at both providers in all 65 windows: 1,192,294 events
    at A, contiguous coverage, 0 failed blocks, 0 removed logs, all blocks finalized, chain id 137.
  - Selected-token events come only from the main V2 exchange. Two other V2 emitters and five V1
    emitters appear, none with a selected token.
- **Decoders.** Decoder A and Astra's blind decoder B find the same 60,279 positive-share terminal groups,
  identical in all 15 fields. Every event block hash matches its checked header.
- **Linkage.** By (tx hash, token) only, never side, size or price.
  - The primary cohort is groups whose header time lies in C_w = [wts + 10, wts + 890).
  - A group with no notification anywhere in the 22 pinned files is a miss once its receipt is
    confirmed at both providers.
  - Reverse: notifications with venue time in C_w are looked up in the pull, else by receipt.

**Results (R).**
- **Misses.** 47,428 settled groups in the cores; 46,996 linked, 432 confirmed missing (0.91%), 0
  ambiguous or unresolved. Window-bootstrap 95% interval 0.57–1.32% (10,000 replicates, seed 20261010).
- **Variation across windows.** 41 of 60 windows have at least one miss; the worst has 65 of 1,221 (5.3%).
- **Breakdowns.**
  - Era: 2.89% before September 20 (319 of 11,021, 17 windows) and 0.31% from September 20 (113 of
    36,407, 43 windows).
  - Side: BUY 0.92% (387 of 41,994) and SELL 0.83% (45 of 5,434); the paired-window 95% interval for SELL
    minus BUY is −0.45 to +0.27 percentage points.
  - Leg: UP 0.99% and DN 0.82%.
  - Settlement-price bands: 0.31–1.14%.
  - Settlement-clock time left: 1.19% under 3 minutes, 0.88% for 3–8 minutes, 0.82% for 8–15 minutes.
- **BUY share** in one chain-defined cohort: 88.54% of all settled groups, 88.53% of the linked subset
  by chain side and 88.53% by recorded side. The linked pairs show 0 side and 0 size disagreements in
  46,996.
- **Timing association.** 64 of the 432 misses (15%) lie within ±30 s of a recorded ws_reconnect,
  force_reconnect, ws_error or ws_close, or a QA genuine-book silence over 60 s. That holds for 314 of
  47,428 settled groups (0.7%). The comparison is across clocks and shows association only.
- **Trade API.** 350 of the 432 misses have exactly one API row with the same token; all 350 rows
  fall within QA's WS coverage envelope, and these are exactly the API-only identities that settle in
  the R cores. The remaining 82 misses have no API row. Of 37 further API-only identities settling in
  the pull outside the cores, 8 settle in the nominal edge strips and 29 in the outer padding. The
  receipts of the remaining 872 confirm settlement before the pull; their API trade times also precede
  it. In T, 841 of 1,040 core misses have one same-token API row within QA coverage and 199 have none;
  9 further API-only identities settle outside the core but inside the pull (8 edge, 1 outer padding),
  and 62 settle before the pull. QA coverage is a cross-clock envelope, not continuous reception.
- **Reverse.** Of 46,819 notifications in the cores, 46,812 settle in the pull and 7 belong to
  transactions that failed on-chain. Both providers agree on all 7.
- **Wider intervals.** Over the full nominal windows: 440 of 48,570. The edge strips: 8 of 1,142.

**Targeted windows (T, diagnostic).** 1,040 of 10,291 settled groups were missed (10.1%), 6.4–31.1%
per window. Reverse: 6 failed transactions and 4 notifications with no receipt at either provider.

**Conclusion (QMS #96 G): OMISSIONS OBSERVED.** About 0.9% of settled trades in the sampled cores have
no recorded notification (0.3% from September 20). The paired-window interval includes zero side
difference; it does not establish equal capture rates. Including the missing groups raises the
sampled BUY share by 0.0096 percentage points, leaving BUY dominance intact. Omission rates vary by
window and era.

**Relevance to E1.** In the 59 retained R windows, 430 of 46,882 settled groups are missing, spread
over 40 windows: 319 before September 20 and 111 from that date, 386 BUY and 44 SELL, 243 UP and 187 DN.
The BUY shares are 41,517/46,882 (88.5564%) for all groups and 41,131/46,452 (88.5452%) for the matched
subset, identical by chain and WS side within that subset. Thus the QA exclusions do not remove
these omissions. These are candidate affected populations, not reconstructed E1-eligible observations:
settlement-price bands cannot assign a missing notification to its E1 baseline-midpoint band. A
settlement-weighted omission rate does not bound changes to E1's pooled or equal-window revisions.
All seven failed-transaction notifications in R occur in retained windows; their per-cell E1
eligibility and influence were not measured.

**Limits.**
- This is a sample of windows, not a certificate for the archive. The rates are settlement-weighted
  ratios on the block clock.
- E1 was not re-estimated. Missing notifications lack their paired WS venue and receipt timestamps;
  recorded quotes or API timestamps may still exist. Inserting events using chain or API time would
  require a separately specified measurement. The effect of omissions and failed-transaction
  notifications on E1 revisions was not assessed. A failed transaction does not prove that an order
  never executed through a later transaction.
- Bootstrap intervals are approximate and based on the sampled windows. The targeted T sample and
  the single excluded R window support descriptive counts, not population confidence intervals.
- Two-provider equality is not a receipt-trie proof, and shared upstream infrastructure remains possible.

### 3.6 Capture boundaries and operational qualifications

Prior operational inventory reports a sidecar absence for Jul 31–Aug 11
(12 distinct daily labels) and a recorder break from Jul 30 to Aug 12.
These are attributed QMS #80 operational-history reports, not newly measured
continuous outage intervals or study-certified sample coverage. The retained
July 30 journal shows an orderly stop; it does not establish who stopped the
service or that the instance was down throughout the absence. Exact historical
stream endpoints need a pinned inventory before any use of those periods.

The September deployment interval is described in section 3.1. Measure actual
last-before/first-after timestamps per stream, preserve interrupted files, and
flag partial windows. Do not stitch these periods into continuous exposure.
Automatic-restart test T4 remains incomplete; SIGKILL-escalation test T5 was
not run; neither is a PASS. Automatic healthy recovery has not yet been
observed in the supplied record. The r13 operational acceptance remains
bounded by those disclosures, not a research completeness certificate.

### 3.6a Frozen archive and session-boundary ledger (added 2026-10-04, Fable; under review)

A frozen, hash-verified copy of `G:\Meine Ablage\Task 7 GM Data` was taken on 2026-10-04 at
`C:\polybot_recorder\task7_archive\snapshot_2026-10-04\` (49 `.jsonl.gz` + README; `SHA256SUMS`
with 50 entries, all verified against the live source at copy time; its own `MANIFEST.md` records
cutoffs, builds and sessions). **It is the only admissible input for task-7 code.** The live Drive
folder rewrites basenames in place and is never read by the measurement.

Archive integrity scan (added 2026-10-06, Opus): a read-only pass over all 49 `.jsonl.gz` files in the
snapshot found every gzip stream complete, **zero** lines that fail to parse as JSON, and every file's last
line newline-terminated — including the files of the session still recording at snapshot time. The
malformed-byte protections in the code (QMS #87 F2) are therefore safeguards that this archive does not
exercise. The scan output is preserved outside the repository with the QMS #88 build package.

The v3 recorder population in that snapshot is **22 files spanning 19 UTC dates** (2026-09-16 to
2026-10-04), with boundary partials at the first and last dates and at each session rotation (three
dates carry two files); it is not "22 days". The sidecar population is 20 daily files. Eight listed
files are excluded from scanning: six schema-2 files, `README.md`, and `recorder_1789194873_20260915`,
whose `session_start` header is not in the archive and which therefore cannot be classified.

The v3 capture in that snapshot is four sessions, not one. Boundaries measured from the files:

| session | first row (UTC) | last row (UTC) | `session_stop` logged | gap to next |
|---|---|---|---|---|
| 1789555227 | 2026-09-16 10:40:27 | 2026-09-23 06:30:07 | yes | 1.2 s |
| 1790145009 | 2026-09-23 06:30:09 | 2026-09-25 06:18:20 | yes | 1.1 s |
| 1790317101 | 2026-09-25 06:18:21 | 2026-10-01 06:27:58 | yes | 1.3 s |
| 1790836080 | 2026-10-01 06:28:00 | running at snapshot | — | — |

These are session TRANSITIONS as the capture shows them. They do not establish clean process exit,
automatic recovery or per-stream outage duration: the recorder writes `session_stop` before it stops
its feeds and closes the log, and no box journal has been read for these events (Astra QMS #81).
Their cause is not established; all three fall between 06:18 and 06:30 UTC. Windows affected at each
boundary, measured from the files:

| boundary (UTC) | window start | rows / trades in the OLD session | rows / trades in the NEW session | reap counter | status |
|---|---|---:|---:|---|---|
| 2026-09-23 06:30:07 → 06:30:09 | 06:15 | 15,614 / 365 (to 06:30:05, i.e. to its end) | — | **none** (stop came before `end_ts + linger`) | observations extend through the nominal window end, but no reap counter exists — excluded as an unreconciled lifecycle case; execution completeness is not established |
| 〃 | 06:30 | 615 / 27 (06:30:00–06:30:07) | 15,213 / 403 | in NEW only (403) | split across sessions → excluded |
| 2026-09-25 06:18:20 → 06:18:21 | 06:15 | 4,409 / 171 (to 06:18:19) | 12,541 / 421 | in NEW only (421) | split → excluded |
| 2026-10-01 06:27:58 → 06:28:00 | 06:15 | 15,229 / 543 (to 06:27:58) | 1,409 / 17 | in NEW only (17) | split → excluded |

Windows ending before each boundary (06:00 on all three days, 05:45 where checked) were reaped
normally in the old session. The ledger lists four affected windows, not the three pairs I assumed
before measuring; each new session's first `window_reap` counter covers only that session's rows, so
those counters must not be reconciled against whole-window row counts.

Sidecar daily files and midnight windows (added 2026-10-05): the sidecar's live per-market writer
keeps the dated output path chosen when that market's recorder object was created, while its marker
and backfill writes choose their path from `ts_recorded` (`v10/recorder_v2/trades_sidecar.py`, writer
creation near line 348, marker/backfill writer near line 79). A window spanning midnight therefore
has its trade rows in the earlier day's file and its `window_end`/`window_complete` markers in the
later one. Per-day single-file reconciliation of such windows is structurally impossible; the quality
report processes consecutive days in one invocation and reconciles across the complete selected
sidecar population. The sidecar deduplicates by transaction id, so its rows cannot certify
constituent-fill completeness. A later dated sidecar file does not prove that an earlier market's
records are final (Ruling, QMS #85): the quality report reads every pinned sidecar file for the
selected markets, or explicitly retains unread-context uncertainty in its machine-readable flags.

Maturation and stability check (§3.7 item 4) — status: **not available on this archive.** The
archive is one snapshot taken on 2026-10-04; no second snapshot of the same source days at a later
maturation date exists, so the "repeat after a declared maturation interval and test stability"
step cannot be executed. What this prevents claiming: that the sidecar (Data-API) population of any
window is final; that WS-only counts are not inflated by API records arriving after the snapshot; and
that any cross-source agreement rate is stable. Every cross-source figure in this report is therefore
"as of snapshot 2026-10-04" and the quality report labels it so. The check becomes available only if
a second, later frozen snapshot of the same source days is taken and compared against this one.

### 3.7 Daily quality report and admission gates

Keep collecting toward **at least 14 days**. This is a collection target,
not a completeness, independence or statistical-sufficiency guarantee.
Audit alongside collection, retaining immutable uploads and dated report
versions. Every percentage needs its numerator, denominator and exclusions;
distribution summaries need contributing windows and observations.

Run these checks in priority order:

1. **Integrity and coverage:** hashes, compression/JSON integrity, build/schema/
   arguments, expected/observed m15 windows, partials, disconnects and per-stream
   gaps; distinguish live snapshots from finalized exports.
2. **Identity and accounting:** discovery/subscription/token-leg agreement,
   normalized versus raw trade fields, rejects/invalids/missing hashes, duplicate
   hashes/payloads and all eligible reap counters against rows.
3. **Timing and book eligibility:** wall/monotonic stability, source-to-receive
   distributions, book ages on both clocks, inversions/ties/missingness,
   keepalives versus updates and missing/locked/crossed books.
4. **Cross-source reconciliation:** per-window shared/exclusive hashes on equal
   observation periods, backfill status, API lag, pagination warnings and field
   agreement; repeat after a declared maturation interval and test stability.
5. **Research availability:** eligible counts per proposed horizon, post-reference
   freshness, truncation, intervening notifications and common comparison sets.
6. **Composition:** side × leg × window, price bands, sizes and matched/unmatched
   subsets; flag shifts without assigning an economic explanation.

Before empirical claims: complete the source audit and contract amendment,
freeze source/clock/price/side semantics and missingness rules, define outcome
authority if settlement is used, and review the empirical contract. Preserve
exploration/calibration versus untouched-forward separation. No private-
information identification, causal attribution, execution-by-execution GM
reconstruction or profitability claim follows from this first inspection.

### 3.8 Source authority and the certified population binding

On **2026-10-05**, the operator directed that the data recorded for task 7 be added to
`DATA_MAP.md` under AUTHORITATIVE FILES. Its listing, "Task 7 market capture — recorder v3
with WS trade notifications", names the frozen archive in §3.6a and the task-7-only scope.
The listing's canonical-LF SHA-256 is
`97fab34b2a9bd8db3360a07557ed604839ba46e73b724a8e32213db14dd64549` (187 LF lines).
This is compliance with AGENTS.md hard-data rule 1, **not an exception** to it. The
operator authorized this source for notification-level reference-midpoint descriptions
under §4, with populations and window exclusions from the independently certified full QA.
The live Drive sync target remains non-authoritative.

The operator does **not** sign a second approval of the measured window population.
After full QA and its independent certification, generating `outputs/admission/admission.json` is a
mechanical binding of that decision to the reviewed bytes and population: DATA_MAP pin,
operator-directive date, certifying QMS number, report pin, input-manifest pin, explicit
recorder file names/raw hashes, and explicit `(cid, window_ts)` identities (§7). The
certified §4 exclusions determine which notifications are retained; listing a context or
excluded window never overrides an exclusion. Classification alone and an arbitrary
`granted` field do not establish that certification occurred.

**Record (2026-10-06).** Certifying review: **QMS #90** (independent Astra session; implementation
pins `task7_eligibility.py` 8b85aaac…, `task7_gm_measurement.py` aa30cc50…, `task7_quality_report.py`
a72c89e8…). Full-archive QA: all 22 v3 recorder files over 19 UTC dates, no `--days` restriction,
exit 0 in 8,188.5 s; 47,488,864 lines, **0 malformed**, 1,535,441 WS trade notifications, 0 without a
window identity. Output pins: `input_manifest.json` c9ccf710…, `qa_summary.csv` 78bc629f…,
`session_ledger.csv` 0809a6cd…, `silence_windows.csv` d59c284a…. All 51 closing identities of the
run-level population ledger hold. Archive re-verified afterwards (self-pin c9f78461…, 50/50 files).

Population: **1,752** windows, **15 excluded** (overlapping flags: observation silence 10, session
boundary 7, cutover 1; session-boundary reasons: observations split across sessions 3, reap missing 3,
interval outside the session span 2), **1,737 retained**; 3,417 notifications sit in excluded windows.
The excluded windows are the cutover window (2026-09-16 10:30), eight 2026-09-19 windows (17:00, 17:15,
17:45, 18:00, 18:15, 18:30, 18:45, 19:45), the four §3.6a session-transition windows (09-23 06:15 and
06:30, 09-25 06:15, 10-01 06:15) and the two windows at the snapshot's end (10-04 16:00, 16:15).
Eligible notifications after notification-level exclusions: R 1,505,339, V 1,505,336.

**Recall check on the eleven named 2026-09-19 windows (§4.3): 8 of 11** fall under the general
observation-silence rule. The other three — 17:30, 19:30 and 20:00 — have longest genuine-book gaps of
39.1 s, 56.8 s and 40.6 s on both legs, below the declared 60 s threshold, so the rule retains them. The
threshold is not changed after the fact; these three windows are retained and identified here.

Binding: `outputs/admission/admission.json` is generated mechanically from this run (qms 90; the 2026-10-05
directive and the DATA_MAP pin; this report's pin as it stands after this record; the full-run manifest
pin; all 22 recorder files with their verified hashes; and all 1,752 encountered windows, including the
excluded ones, whose exclusions the shared path applies again). Its own pin is recorded in PROGRESS.md
and with the results in §5.

S1 (`PM_TRADE`/`PM_BOOK`) supports notification-level reference-midpoint descriptions;
S2 (sidecar) supports qualified reconciliation diagnostics. Observation identity remains
file hash plus line number. Retrospective venue-clock references, transaction multiplicity,
missingness, ordering conflicts and cross-source disagreements retain their qualifications.
This source decision does not certify constituent executions, venue completeness, informed
trader identification, settlement economics or profitability. E2, E3 and Dune execution remain
outside its scope; a single snapshot establishes no maturation/finality claim.

## 4. Measurement contract — E1 first (approved for implementation, Astra QMS #84; nothing computed)

*Drafted 2026-10-04 by Fable; revised to Astra's QMS #81, #82 and #83 reviews; APPROVED for
implementation at QMS #84 with four binding clarifications (marked "Binding (QMS #84)" below), which
Astra ruled need no further design round; the QMS #85 rulings on the first implementation's readings are
marked "Ruling (QMS #85)". Written before any result is produced; the configurable
choices are fixed here so that no result can be shaped afterwards. Declared constants live in one named
`CONTRACT` block in `task7_eligibility.py` (§7) that mirrors this section. Approval to implement is not
source admission (§3.8) and authorizes no empirical result.*

### 4.1 Elementary observation, references and eligibility

- **Elementary observation:** one `PM_TRADE` row — a WS trade notification: taker side, price,
  size, venue timestamp `exch`, receipt time `t`, transaction hash, leg. Per §3 it is a
  notification, not a certified constituent fill; a transaction hash does not identify a fill.
- **Two reference rules, each a separate observable question, always both reported:**
  - **R (receipt clock):** event origin = the notification's receipt time `t`; horizons are
    measured in receipt time. Reference = the latest genuine `PM_BOOK` row of the same `(cid, leg)`
    received before `t`.
  - **V (venue clock):** event origin = the notification's venue timestamp `exch`; horizons are
    measured in venue time. Reference = the latest genuine `PM_BOOK` row of the same `(cid, leg)`
    whose venue timestamp is strictly earlier than `exch`. A book row *received after* the
    notification may qualify; such references are **retrospective** and are counted separately —
    they are not information that was available at receipt.
- **Book eligibility — Binding (QMS #84).** A book row is eligible iff both `bid` and `ask` are
  finite, numeric and non-boolean (a JSON `true`/`false` is never a price) and satisfy
  `0 <= bid < ask <= 1`. Any other row — a side missing or null, a non-numeric or boolean value, a
  NaN or infinity, a price outside `[0, 1]`, or `bid >= ask` (locked or crossed) — is ineligible.
- **Selection before eligibility.** Under either rule the latest genuine observation stamped
  **strictly before** the origin is selected first and then validated against that eligibility
  definition. If it is ineligible, the notification is *rejected for that rule* — the search does not
  step back to an older valid book. **Ruling (QMS #85, A1):** a book stamped exactly at the origin is
  outside the candidate set: it is counted (`ts_tie`) but never hides an older strictly-earlier book.
  Keepalive rows (`k = 1`) are never genuine: they neither refresh a reference nor hide an invalid one.
  **Ruling (QMS #85, A14):** a keepalive marker that is present but is not exactly the integer `1` (for
  example a JSON boolean) conservatively keeps the row out of the genuine observations and is counted
  as a schema anomaly; it is not certified as a valid keepalive.
- **Freshness cap, both rules: 2 s** between the reference's own clock stamp and the event origin
  on the same clock. Older references are not comparators.
- **Row flags are preserved even when a reference is found:** under V, a book row received before
  the notification but stamped later (an inversion) is skipped by construction, and the notification
  carries an `inversion_present` flag regardless of its final reference.
- **Mid:** `m = (bid + ask) / 2` of an eligible reference. `spread = ask - bid`.

### 4.2 Clocks, ordering and horizons

- **Clocks.** Polymarket venue timestamps (`exch` on books and trades) are **milliseconds**;
  recorder receipt timestamps (`t`) are **seconds** (float, wall clock) with a monotonic companion
  `m` in nanoseconds. Rule R works entirely in receipt seconds; rule V entirely in venue
  milliseconds.
- **Unorderable stamps — Binding (QMS #84).** A book row whose stamp on a rule's clock is missing,
  null, non-numeric, boolean or non-finite is *unorderable* on that clock: it is counted
  (`ts_unorderable`, per clock) and excluded from that clock's ordered sequence — it takes no rank, is
  never a reference, and is not a row for the path rule on that clock (it may still be ordered on the
  other clock). A notification whose origin stamp is missing or unorderable on a rule's clock is
  excluded under that rule (`ts_missing`) and still reported under the other.
- **Strictness — Ruling (QMS #85, A1).** A baseline reference must be stamped **strictly before** the
  event origin on the rule's clock; a post-notification reference must be stamped **strictly after**
  it. Strictness is part of the *position constraint*, not of validation: a row whose stamp equals the
  origin is outside the candidate set for both roles, is counted (`ts_tie`) as a diagnostic, and never
  hides, replaces or invalidates a candidate.
- **Source-row identity and sequence.** Every archived row has a stable identity
  `(file sha256, line number)`. Identity is not chronology: files are ordered chronologically by
  session id and then by the date in the file name (never by hash), and within a file by line order;
  this file-then-line order is the tie-break sequence. Book-to-book ties on either clock are ordered
  by it, and the same ordering is used for baseline selection, as-of selection and event counting.
- **Clock order, not file order — Binding (QMS #84).** Every ordering, elapsed-time and silence
  calculation under a rule uses that rule's timestamp first and the source sequence only to break
  ties. File order is never a proxy for time: a receipt-stamp backstep in the tape (a later line with an
  earlier `t`, §3.3) is a separate diagnostic count and must not manufacture an elapsed-time gap, a
  silence breach or a horizon path gap that the ordered stamps do not contain.
- **`inversion_present`** is defined against the latest genuine *receipt-preceding* book of the same
  `(cid, leg)`: it is set when that book's venue stamp is later than the notification's venue stamp.
  It is preserved on the notification under both rules whatever reference is finally used.
- **Selection before eligibility, at every endpoint.** For the baseline and for every horizon the
  procedure is: select the latest genuine row (by the rule's clock, ties by sequence) that satisfies
  the position constraint — baseline `stamp < origin`; clock horizon `origin < stamp <= target`; event
  horizon the k-th row with `stamp > origin` — then validate that single row: book-eligible per §4.1
  and, where a cap applies, within the freshness cap. If it fails, that endpoint is undefined for that
  notification under that rule; the procedure never steps back to an older valid row.
- **Clock horizons** `h` in {1, 10, 60, 300} s after the origin on the rule's clock. Target =
  `origin + h`. `m_h` = mid of the latest genuine row of the same `(cid, leg)` stamped in
  **`(origin, target]`** — strictly after the origin and at or before the target — then validated (eligible book; freshness:
  `target - stamp <= 2 s`). No row ⇒ undefined (`h_undefined`), never filled, never clamped. A
  pre-origin row is never a post reference.
- **Event horizons** `k` in {1, 5, 20}: the k-th genuine row of the same `(cid, leg)` strictly after
  the origin in the rule's clock (ties by sequence), then validated for book eligibility and
  strictness only — no freshness cap applies to an event horizon, whose endpoint is `stamp_k`;
  intervening silence is governed by the path rule. These are recorded
  observations under the recorder's 100 ms throttle, not the exchange's k-th update, and are named
  "recorded-observation horizons". Rows whose quotes equal the previous row's still count. The first
  genuine recorded book after a `ws_reconnect` or `pm_subscribe` for the cid counts as an observation;
  its underlying message type is not certified. Rank all genuine rows strictly after the origin,
  including invalid books; the k-th row is selected and validated. An invalid k-th row makes that
  horizon undefined; it retains its rank and does not alter the ranks of later rows.
- **Horizon path rule.** On the rule's clock, if the half-open interval `(origin, target]` (clock
  horizons) or `(origin, stamp_k]` (event horizons) contains a session boundary, or any gap
  of more than 2 s anywhere along it — from the origin to the first genuine row after it, between
  consecutive genuine rows, and, for clock horizons, from the last genuine row at or before the target
  to the target itself; invalid-but-genuine rows count as rows for this purpose — the horizon is
  undefined (`path_gap`). Arithmetic is explicit per clock: under V, `target_ms = origin_ms + 1000·h`
  and window boundaries are compared as `1000·window_ts`, `1000·end_ts`; under R, `target_s =
  origin_s + h` against `window_ts`, `end_ts` in seconds. If the target or `stamp_k`
  is `>= end_ts` of the nominal window, the horizon is undefined (`beyond_window`). Nothing is
  clamped.
- **Session boundary — Ruling (QMS #85, A6).** A session boundary is a recorded session transition
  established by lifecycle evidence: the `session_stop` of one recorder session and the `session_start`
  of the next (§3.6a), with session membership taken from the recorded session id of each row. The
  last observation of a session, the end of the selected input files, and daily file rotation are
  never boundaries; exhausting the selected input is not session termination. Because every horizon
  ends before `end_ts`, a horizon path can only cross a boundary inside a window that §4.3 already
  excludes; the path-rule clause is a guard, and the quality report and E1 apply the same rule.
- **Complete per-window input — Ruling (QMS #85, A13).** No maximum arrival delay is assumed: a
  window's endpoints and exclusions are computed only after every row of that window in the admitted
  input has been read. An implementation either processes the complete per-window input (for example
  after an index pass that locates each window's last row) or refuses the run when any later relevant
  row appears. Silently dropping or merely counting late rows is not permitted.

### 4.3 Populations and exclusions

Each table reports, per stratum, the number of notifications in the archive, the number carrying
each exclusion flag (flags overlap and are reported separately), the size of the excluded union,
and the number eligible, so that denominators reconcile. Exclusion is at the NOTIFICATION level;
endpoint rejection (§4.2) is reported separately as `baseline_undefined` / `h_undefined`.

- **Nominal interval.** A notification is in window `w` iff its origin on the rule's clock lies in
  `[window_ts, end_ts)` of that window (venue ms for V, receipt s for R). Notifications whose cid is
  discovered but whose origin falls outside the nominal interval (prefetch or linger observations)
  are excluded (`outside_nominal`). Reference rows stamped before `window_ts` may serve as a
  baseline only if they pass the 2 s freshness cap; they are flagged `pre_window_reference`.
- **Session boundaries.** The windows in the §3.6a ledger are excluded (`session_boundary`): a
  window is boundary-affected iff any of its nominal interval, on receipt time, lies outside a
  single session's `[first_row_t, last_row_t]`, or its observations are split across sessions, or its
  required reap is missing, duplicated or unreconciled (the 2026-09-23 06:15 case — observations to the
  nominal end, no reap — is excluded under this clause). **Ruling (QMS #85, A4/A5):**
  `[first_row_t, last_row_t]` are the receipt-time extrema over the whole session, with their
  provenance (full session versus selected context) recorded; extrema do not prove continuous
  coverage, which the observation-silence rule tests. The required reap is exactly one `window_reap`
  from the single session that contributed the window's rows, whose five counters (`logged`,
  `rej_token`, `rej_field`, `no_txhash`, `inv_field`) are non-negative integers — booleans, strings,
  negatives and missing counters are invalid, not reconciled — equal to that session's row counts.
  Prefetched windows and daily file rotation do not define this; the measured ledger does.
- **Window identity — Ruling (QMS #85, A12).** A window's identity (cid, `window_ts`, `end_ts`,
  slug, span, token pair) comes from validated discovery (`feed_start`). Conflicting repeated
  discovery metadata or an invalid identity excludes the window (`identity_conflict`); it is never
  resolved by choosing one record. `end_ts` may fall back to `window_ts + 60·span` from the rows only
  when the identity is validated and unambiguously m15; otherwise the window is excluded.
- **Cutover window.** The window containing 2026-09-16 10:40:27Z is excluded (`cutover`).
- **Observation-silence exclusion (general, every day).** For each window and each leg, coverage is
  evaluated over the whole nominal interval `[window_ts, end_ts)` on receipt time, edges included:
  if the first genuine book row of the leg is later than `window_ts + 60 s`, or the last is earlier
  than `end_ts - 60 s`, or any two rows consecutive in receipt-time order (ties by source sequence,
  never file order — §4.2 binding) are more than 60 s apart, or the leg has no genuine row at all, the window is excluded (`observation_silence`) and listed with the leg and
  the longest gap. This is an observation-coverage gate, not a finding of disconnection. The 60 s is
  a declared constant. The eleven 2026-09-19 windows found at inspection (starts 17:00, 17:15, 17:30,
  17:45, 18:00, 18:15, 18:30, 18:45, 19:30, 19:45, 20:00 UTC) are expected to fall under this rule;
  they are additionally listed by ID so that the rule's recall can be checked against them.
- **Quality-era split — Binding (QMS #84).** The split instant is `2026-09-20T00:00:00Z`, i.e.
  `1789862400` s on the receipt clock and `1789862400000` ms on the venue clock. A notification is
  `era = pre_0920` iff its origin on the rule's clock is `< ` that instant and `era = from_0920` iff
  `>=` it (origin `t` under R, origin `exch` under V); there is no fractional-second ambiguity and no
  calendar-day rounding. The split was discovered
  during inspection (the fall in timestamp inversions, §3.3), not posited as an economic hypothesis,
  and is never pooled away.
- **Strata.** Taker side (BUY/SELL) × leg (UP/DN) × price band × TTE band, always separate. Price
  bands and TTE bands are both taken from the BANDING rule — the reported rule under `own`, rule R for
  both rules under `rule_common` (§4.5). Price bands on the banding rule's baseline mid: `[0.00,0.05)`, `[0.05,0.20)`, `[0.20,0.40)`, `[0.40,0.60)`, `[0.60,0.80)`,
  `[0.80,0.95)`, `[0.95,1.00]` — the two outer bands reported but not interpreted. TTE bands by
  `end_ts - origin` on the banding rule's clock: `[0,180)`, `[180,480)`, `[480,900]` s — the last band
  is closed at 900 so that a notification exactly at `window_ts` (TTE = 900 s) is banded. A notification whose
  baseline is undefined has BOTH price and TTE bands `undefined` (builder reading, QMS #86, R10). No band uses
  the outcome or any post-origin information.

### 4.4 E1 — trade-direction signed reference-midpoint change

For notification `i` with sign `s_i = +1` (BUY) or `-1` (SELL), eligible reference mid `m_0` and
a defined `m_h`:

    rev_i(h) = s_i * (m_h - m_0)

This is a descriptive statistic: the movement of an observed midpoint between the selected
pre-notification and post-notification references, signed by the reported taker side. It does not
establish that all of that movement occurred after the notification, still less after execution. It is not a model quantity and no prediction about its sign is
asserted here; §6 states what it can and cannot show.

### 4.5 Statistics, bases, weights and what counts as a finding

- **Eligibility bases** (`eligibility_basis`, frozen vocabulary):
  - `own` — each rule's and horizon's own eligible population, banded on that rule's baseline;
  - `rule_common` — the intersection of R- and V-eligibility at the same horizon, banded on the
    **R baseline** for both rules;
  - `horizon_common` — within one rule, the intersection of eligibility across all seven declared
    horizons, banded on that rule's baseline.
  Weights are recomputed within each resulting cell. Cells from different bases are never equated
  or compared with each other.
- **Weights** (`weighting`): `window_equal` — each notification weighted `1 / (W · n_w)` where `W`
  is the number of contributing windows in the cell and `n_w` the number of eligible notifications
  of its window in the cell; `pooled` — `1 / N` with `N` the cell's eligible notifications. Primary
  = `window_equal`; `pooled` shown as secondary. The definition is unchanged by how it is computed;
  implementations must not overflow on unequal window sizes (QMS #85 found an overflow at 750 windows
  of 1–750 notifications): means use normalized weights, and the quantile comparison stays exact.
- **Statistics** (`statistic`, frozen vocabulary): `n_notifications`, `n_windows`, `mean`,
  `q25`, `median`, `q75`, `share_positive`, `mean_rev_over_spread`. Quantiles use the weighted
  inverse empirical CDF: `Q(q)` = the smallest observed value whose cumulative normalized weight is
  `>= q`. `share_positive` = weighted share of `rev > 0` (zeros count as not positive).
  `mean_rev_over_spread` = weighted mean of `rev_i / spread_i` (a mean of ratios; `spread_i` is the
  baseline spread of the MEASUREMENT rule — the rule whose revision is reported — and is never replaced
  by R's spread under `rule_common`, where only the band labels come from R).
- **Cells.** A cell with `n_notifications < 20` or `n_windows < 5` is `counts_only`: the two counts
  are reported and the other statistics are blank. An empty cell is reported with zeros for the
  counts and blanks elsewhere. Uncertainty intervals are omitted in this first implementation (the
  within-window dependence makes naive intervals wrong) and deferred to a later revision.
- **Serialization.** Counts (`n_notifications`, `n_windows`, every exclusion count) are written as
  exact integers; derived statistics as decimal strings with 6 significant digits (Python
  `format(x, '.6g')`, `-0` normalized to `0`); blanks as the empty string; a `cell_status` column
  takes `ok` / `counts_only` / `empty`; rows are sorted by the output key components in their DECLARED
  vocabulary order, not lexicographically (Ruling, QMS #85, A10): rule R, V; horizon type clock, event;
  horizons numeric ascending; side BUY, SELL; leg UP, DN; price and TTE bands ascending with
  `undefined` last; era pre_0920, from_0920; basis own, rule_common, horizon_common; weighting
  window_equal, pooled; statistic in the order listed above; files are UTF-8, LF, no BOM. The output key
  for every number is `(rule, horizon_type, horizon, side, leg, price_band, tte_band, era,
  eligibility_basis, weighting, statistic)` and is unique per table.
- **Endpoint-rejection census — Ruling (QMS #85, A3).** Each undefined endpoint is reported under one
  primary reason by a frozen precedence — baseline: `no_row`, `ineligible_book`, `freshness`; clock
  horizon: `beyond_window`, `no_row`, `ineligible_book`, `freshness`, `path_gap`; event horizon:
  `no_row`, `beyond_window`, `ineligible_book`, `path_gap`. It is a primary-reason census: secondary
  failing checks are not all retained in the ledgers. `ts_tie` is a diagnostic count, not a rejection
  reason (A1).
- **Disagreement between R and V is a reportable result** ("sensitivity to reference timing"),
  never a reason to drop a cell; agreement is not certification. Comparisons across rules use
  `rule_common`; across horizons use `horizon_common`.
- A finding is a cell's statistic with its counts, exclusion flags and basis shown. Nothing in E1
  identifies who was informed, attributes causation, reconstructs the model's mechanism, or
  supports a profitability, fee, rebate or strategy claim.

### 4.6 Deferred — E2 and E3 (not in the first implementation)

- **E2, terminal comparison `s_i (V_w - price_i)`.** Deferred until: the settlement authority
  required by AGENTS.md (redemption / CTF confirmation, with the token-to-condition mapping) is
  available per market; each market's resolution rule is pinned (an in-sample 2026-09-20 market
  specifies a Chainlink TWAP source); unresolved, disputed and non-binary outcomes have handling; a
  resolution cutoff is declared; and the WS price's relation to execution price is established. A
  confirmed outcome is never excluded because BIN/CB disagree. No sign of the mean is interpreted as
  "under-priced" or "over-charged" adverse selection.
- **E3, spot-adjusted revision.** The regression as first drafted cannot estimate the proposed
  coefficient (within a side stratum the sign is constant), its orientations were inconsistent, and
  a same-horizon spot return contains information arriving after the notification. A later
  descriptive companion may report co-movement of `rev` with a spot return under a declared source,
  price field, endpoint clocks, freshness and orientation; it cannot claim to separate public from
  private information or order flow.

## 5. Results

*Computed 2026-10-06 by `task7_gm_measurement.py` on the bound population of §3.8, with revisions in exact decimal
arithmetic (QMS #91 B1 repair): 47,488,864 recorder lines in 4,600 s. The run is
bound by `outputs/admission/admission.json` `840d6f9408ab4ec3…`, which binds report version `e56ebdfa…`; that
exact document is preserved as `outputs/admission/admission_bound_report_r6.md`. The first run (certified code, float
midpoints) is superseded and preserved outside the repository (`C:\polybot_recorder\task7_runs\e1_run1_superseded_2026-10-06`).
Results are DESCRIPTIVE statistics of the E1 estimand (§4.4) on a single frozen snapshot; §6 states what they do and
do not show.*

### 5.1 Population and lost endpoints

The measurement's population ledger is identical to the quality report's run-level ledger; all 51
closing identities hold. Basis `own` = each rule's and horizon's own eligible population (§4.5).

| | R (receipt clock) | V (venue clock) |
|---|---:|---:|
| notifications in the archive | 1,535,441 | 1,535,441 |
| excluded (union of notification-level flags) | 30,102 | 30,105 |
| eligible | 1,505,339 | 1,505,336 |
| baseline (reference quote) defined | 1,483,026 | 1,483,061 |
| endpoint defined at 1 s (`own`) | 1,474,299 | 1,474,242 |
| endpoint defined at 10 s (`own`) | 1,439,739 | 1,438,942 |
| endpoint defined at 60 s (`own`) | 1,268,065 | 1,263,534 |
| endpoint defined at 300 s (`own`) | 747,518 | 732,961 |
| endpoint defined at 1 recorded book update (`own`) | 1,479,007 | 1,478,985 |
| endpoint defined at 5 recorded book updates (`own`) | 1,475,736 | 1,475,545 |
| endpoint defined at 20 recorded book updates (`own`) | 1,468,301 | 1,467,934 |
| defined at all seven horizons (`horizon_common`) | 744,737 | 730,222 |

Windows: 1,752 encountered, 15 excluded, 1,737 retained (§3.8).
Endpoints lost after a defined baseline, by primary reason (rule R):

| horizon | ineligible book | beyond window end | path gap | freshness | no row | largest cause |
|---|---:|---:|---:|---:|---:|---|
| 1 s | 8,410 | 49 | 0 | 0 | 268 | ineligible book |
| 10 s | 39,582 | 1,972 | 1,565 | 168 | 0 | ineligible book |
| 60 s | 125,444 | 81,704 | 7,642 | 171 | 0 | ineligible book |
| 300 s | 121,108 | 589,995 | 24,277 | 128 | 0 | beyond window |
| 1 recorded book update | 3,987 | 3 | 29 | 0 | 0 | ineligible book |
| 5 recorded book updates | 7,094 | 28 | 168 | 0 | 0 | ineligible book |
| 20 recorded book updates | 13,913 | 202 | 608 | 0 | 2 | ineligible book |

Under rule V every reason's count is within 89 of rule R's except path gaps, which V has more of at longer
clock horizons (+740 at 10 s, +4,582 at 60 s, +14,571 at 300 s).
An ineligible book is an endpoint quote with a side missing or locked/crossed (§4.1); `beyond window end` means the
horizon reaches the window's end, which a 300 s horizon does for every notification in the window's last five minutes.

### 5.2 Direction of the signed reference-midpoint difference

Each cell is one side × leg × price band × time-to-expiry band × era stratum (§4.3). The tables count the cells with
status `ok` whose window-equal MEAN revision is positive — the selected post-notification reference midpoint lies
in the direction of the reported trade relative to the selected pre-notification reference. They count cells and
are not pooled statistics.

**Per horizon, own populations (horizon-specific descriptions; not comparable across rows).**

| horizon | R: positive / ok cells | V: positive / ok cells |
|---|---:|---:|
| 1 s | 154 / 163 | 155 / 163 |
| 10 s | 115 / 163 | 116 / 163 |
| 60 s | 92 / 163 | 97 / 163 |
| 300 s | 55 / 106 | 54 / 106 |
| 1 recorded book update | 161 / 163 | 161 / 163 |
| 5 recorded book updates | 158 / 163 | 159 / 163 |
| 20 recorded book updates | 139 / 163 | 140 / 163 |

**Across horizons, the common population (`horizon_common`: notifications defined at all seven horizons; §4.5
requires this basis for comparisons across horizons).**

| horizon | R: positive / ok cells | V: positive / ok cells |
|---|---:|---:|
| 1 s | 98 / 106 | 100 / 106 |
| 10 s | 71 / 106 | 72 / 106 |
| 60 s | 61 / 106 | 61 / 106 |
| 300 s | 56 / 106 | 55 / 106 |
| 1 recorded book update | 103 / 106 | 103 / 106 |
| 5 recorded book updates | 102 / 106 | 103 / 106 |
| 20 recorded book updates | 90 / 106 | 91 / 106 |

### 5.3 The central price band

Rule R, own basis, window-equal weights, price band [0.40,0.60), clock horizon 10 s. Each entry: mean signed revision
in cents (N notifications, W windows). Positive = toward the reported trade.

| era | time left in window | BUY UP | SELL UP | BUY DN | SELL DN |
|---|---|---|---|---|---|
| pre_0920 | [480,900] s | +1.02 (18,020, 327) | +1.08 (1,776, 259) | +0.57 (15,958, 325) | +1.22 (1,105, 249) |
| pre_0920 | [180,480) s | +1.30 (6,018, 164) | +1.06 (1,299, 151) | +0.68 (5,947, 165) | +0.98 (981, 141) |
| pre_0920 | [0,180) s | +3.12 (3,306, 95) | -0.72 (646, 85) | -2.51 (2,874, 95) | +5.60 (381, 81) |
| from_0920 | [480,900] s | +1.01 (89,829, 1,384) | +0.90 (6,027, 1,062) | +0.69 (86,928, 1,385) | +0.65 (4,055, 987) |
| from_0920 | [180,480) s | +0.89 (39,542, 682) | +1.02 (4,766, 592) | +0.88 (36,826, 675) | +0.34 (3,854, 587) |
| from_0920 | [0,180) s | +1.63 (20,431, 356) | +1.91 (2,222, 310) | +0.37 (21,010, 355) | +1.78 (1,759, 294) |

The full grid for every horizon, both rules and all three bases is in `outputs/measurement/csv/` and, condensed, in
`summary/E1_SUMMARY.md` (generated by `task7_e1_summary.py`).

### 5.4 Signed medians and spread at 10 s

Of 163 `ok` cells (rule R, own, 10 s), 127 have a SIGNED median within one cent of zero (|median| ≤ 1 cent,
inclusive). A small signed median does not mean small individual moves: in 57 of those 127 cells the
interquartile range runs from below −1 cent to above +1 cent, i.e. sizeable moves in both directions. Quotes are not
restricted to whole cents in this capture (e.g. bid 0.991 / ask 0.999 on 2026-09-16), so no tick size is assumed.
The weighted share of notifications with a strictly positive revision ranges from 0.14 to 0.72
across these cells (zeros count as not positive, §4.5); the eight lowest shares (0.14 to 0.25) all lie in the two outer price bands, which §4.3 reports without interpretation.

### 5.5 Sensitivity to the reference clock (R versus V)

On the common population of the two rules (`rule_common`: notifications defined under both, banded by R), the largest
absolute difference between the R and V window-equal means, over cells `ok` under both rules:

| horizon | pre_0920 (max \|R−V\|, ¢; cells) | from_0920 (max \|R−V\|, ¢; cells) |
|---|---:|---:|
| 1 s | 0.22; 79 | 0.05; 84 |
| 10 s | 0.22; 79 | 0.08; 84 |
| 60 s | 0.26; 79 | 0.09; 84 |
| 300 s | 0.21; 50 | 0.07; 56 |
| 1 recorded book update | 0.14; 79 | 0.02; 84 |
| 5 recorded book updates | 0.15; 79 | 0.03; 84 |
| 20 recorded book updates | 0.18; 79 | 0.01; 84 |

Disagreement between R and V is itself a result (§4.5); it is reported, not used to drop cells.

### 5.6 Effect of the exact-arithmetic repair (QMS #91 B1)

The first run computed midpoints in binary floating point, so two quotes with the same midpoint (e.g. bid 0.39 /
ask 0.44 and bid 0.41 / ask 0.42, both 0.415) could yield a revision of ±5.6e-17 instead of 0, and a strict `> 0`
counted such zeros as positive. Comparing every row of the twelve E1 tables of the superseded and the repaired run
(172,032 rows): no count changed; values changed in 5 `mean`, 4 `mean_rev_over_spread`, 9 `median`, 10 `q25`, 3,774 `share_positive` rows. The independent reviewer's focal cell (R, own, 10 s, SELL UP, [0.40,0.60), [480,900], pre_0920, window-equal) now has share_positive 0.499991 (was 0.500206) and median 0 (was 5.55112e-17).

## 6. What this does and does not show

**What it shows.** E1 compares the selected reference midpoint before a recorded taker trade notification with the
selected reference midpoint at each horizon, signed by the reported side (§4.4). Over the 19 recorded dates that
signed difference is positive on average — the later reference lies in the direction of the reported trade — in
103 of 106 cells at the first recorded book update on the common population of all seven horizons (rule R;
161 of 163 on that horizon's own population). On the same common population the sign is less consistent at
longer clock horizons: 71 of 106 cells at 10 s, 61 of 106 at 60 s and 56 of 106 at 300 s. In the central price band
([0.40,0.60), §5.3) the 10-second mean is +0.34 to +1.91 cents in all 12 cells from 2026-09-20
(own basis); in the earlier era it is positive in 8 of 8 cells with more than three minutes left and ranges
from -2.51 to +5.60 cents in the final three minutes, on fewer notifications. Signed medians near zero
coexist with sizeable moves in both directions (§5.4). The receipt-clock and venue-clock answers differ by at most
0.09 cents in any common cell from 2026-09-20 and by up to 0.26 cents before, when timestamp inversions
were frequent (§3.3). E1 does not establish that all of the measured difference arose after the notification, still
less after the execution (§4.4).

**How this relates to Glosten–Milgrom.** In the model, quotes revise in the direction of a trade because the trade
carries information about the asset's value. A revision in the trade's direction is what the model predicts, so the
sign is CONSISTENT with an adverse-selection component. It does not establish one. The measurement cannot separate
(i) mechanical consumption of the quoted level by the trade itself — the first book update after a trade can record
the liquidity the trade removed; (ii) public information, such as BTC spot moves, arriving around the notification;
and (iii) revision caused by the trade's information. That the sign is less consistent at 60–300 s on the common
population is consistent with part of the early difference not persisting, but longer horizons also accumulate
unrelated price changes, so the table cannot distinguish reversal from noise.

**What it does not show.** It does not observe the dealer's belief, identify informed traders, reconstruct the
Glosten–Milgrom mechanism, measure a spread decomposition, or support any profitability, fee, rebate or strategy
claim. The unit is a WS trade notification, not a certified execution. The source is one frozen snapshot: venue
completeness and the finality of the API (sidecar) records are not established. Historical results are not
confirmatory economic evidence; confirmatory evidence requires the preregistered forward evaluation (task 16).

**Known limitations (independent reviews QMS #90 and #91).** Partial-date QA runs flag every unread recorder file as
possible context — a conservative possibility, not a confirmed missing record (the full run read every file). Finite
timestamps outside the representable calendar range are counted separately and left out of calendar displays; the
clock rules are unchanged by this. The admission record's hashes guard against mixing up documents or inputs; they
are not a signature or proof that a review took place, and not a security barrier. Agreement between the quality
report and the measurement is conditional on the measurement's documented refusal conditions (none triggered). The
results review (#91) independently reconstructed a sample of 96 cell/weighting combinations; it did not rebuild every
cell. No byte-identical rerun of E1 on the real archive was made; synthetic determinism tests pass.

## 7. Reproducibility and code layout (layout approved, Astra QMS #81)

One task folder, sorted into subfolders by what each file does (operator request, 2026-10-06); the
`markout/` name is historical and stays:

    research/02_Microstructure/markout/
      summary/
        TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md   this report: the full technical record of task 7
        TASK7_PAPER.md                                 the task-7 paper (≈8 pages): GM applied to these data, results,
                                                       shortcomings; reviewed at QMS #92
        TASK7_PAPER.docx                               the same paper as a Word document
        figures/                                       the paper's two figures
        E1_SUMMARY.md                                  readable condensation of the E1 tables (§5)
      code/
        shared/task7_eligibility.py                    the shared, revision-free §4 eligibility path and the one named
                                                       CONTRACT block (Ruling, QMS #85)
        quality_check/task7_quality_report.py          the §3.7 quality report (full-archive QA)
        quality_check/task7_side_chain_check.py        the §3.5a on-chain side-label check (frame, fetch, decode,
                                                       packet, compare, match)
        quality_check/task7_completeness_check.py      the §3.5b chain-originated completeness check (frame, fetch,
                                                       decode, packet, compare, match, stats)
        measurement/task7_gm_measurement.py            E1 revisions and statistics exactly as §4 defines them
        presentation/task7_e1_summary.py               presentation only: condenses outputs/measurement/csv into
                                                       summary/E1_SUMMARY.md
        presentation/task7_paper_figures.py            draws the paper's figures from outputs/measurement/csv
                                                       (presentation only; needs matplotlib)
        presentation/task7_paper_docx.py               writes summary/TASK7_PAPER.docx from the Markdown paper
                                                       (presentation only; needs python-docx)
        admission/make_admission.py                    writes outputs/admission/admission.json mechanically from a
                                                       certified full-QA run (§3.8)
      tests/                                           collected by the root pytest (conftest.py puts code/ on the path)
        test_task7_eligibility.py                      fixtures for the shared eligibility path
        test_task7_gm.py                               E1 fixtures (below)
        test_task7_qa.py                               QA counterexamples
        test_task7_stage2.py                           integration, admission and hand-counted parity fixtures
        test_task7_review_repairs.py                   independent-review counterexamples and literal expectations
        test_task7_side_chain_check.py                 §3.5a decoder, matching-rule and interval tests
        test_task7_completeness_check.py               §3.5b enumeration, linkage and bootstrap tests
      outputs/
        README.md                                      what is in outputs/ and how to read it
        quality_check/input_manifest.json              frozen (see below); in the byte-identity gate
        quality_check/run_log.json                     QA execution log (time, versions) — not part of the byte-identity gate
        quality_check/side_chain_check/                §3.5a on-chain side-label check: census, sealed sample, both
                                                       decodings, comparison, result (README inside)
        quality_check/completeness_check/              §3.5b completeness check: frame seal, samples, linkage,
                                                       misses, per-window counts, result (README inside)
        quality_check/qa/                              full-archive QA: qa_YYYYMMDD.json ×19, qa_summary.csv,
                                                       session_ledger.csv, silence_windows.csv
        measurement/csv/                               deterministic E1 tables, named e1_*, excl_*, ledger_*
        measurement/e1_population_counts.json          E1 population ledger (identical to the QA run-level ledger)
        measurement/e1_ledger_windows.json, e1_ledger_sessions.json, e1_run_log.json   E1 ledgers and execution log
        admission/admission.json                       population binding generated 2026-10-06 under the QMS #90
                                                       certificate (§3.8)
        admission/admission_bound_report_r6.md         the exact report version admission.json binds

The two scripts that use the shared module each carry one commented line that puts `code/shared/` on the
import path; nothing else in them changed for the reorganisation.

The versioned input specification (`outputs/quality_check/input_manifest.json`, written by `task7_quality_report.py`
and read by the measurement) must: bind the verified `SHA256SUMS` self-pin of the frozen archive
(c9f78461f92891a3f646a1945b623ff63b82faa281797106ee1ef2d7327df970) — checking files against an
otherwise replaceable checksum file is insufficient; enumerate the classified v3 recorder files, the
sidecar files used for reconciliation, and the excluded pre-cutover material by name and hash; derive
observation cutoffs from the records themselves (first and last stamped row per file), not from sync
times or calendar dates; record schema and launch arguments per session from each `session_start`
header, distinguishing the reported deployment build pin from what a header independently
establishes; give every source observation the identity `(file sha256, line number)` and never
deduplicate notifications by transaction hash; take the archive location from configuration, and
accept an identical pinned copy wherever it resides. QA uses `--archive`; E1 accepts an
optional `--archive` location override and re-verifies the same checksum self-pin and raw
file hashes without changing the approved manifest bytes.

**Shared eligibility path — Ruling (QMS #85).** `task7_eligibility.py` holds everything in §4 that
does not compute a revision: book eligibility, stamps and ordering, the endpoint selectors, the path
rule, session membership and boundaries, strict lifecycle (reap counter and window identity)
validation, the §4.3 window-exclusion ledger with overlapping flags and the excluded union, the
contract `inversion_present`, era and bands, and the final R / V / horizon / common-set populations.
It also holds the one named `CONTRACT` block of declared §4 constants, which both scripts import. It
contains no revision, weighting or statistic code. Both `task7_quality_report.py` and
`task7_gm_measurement.py` use it, so the population the quality report presents for admission is
the population E1 would measure when its refusal gates pass; the quality report imports
nothing from the E1 side. QA diagnoses malformed rows and unassigned notifications; E1
refuses those inputs, and also refuses invalid side/leg in an otherwise retained window.
Population parity is conditional on resolving those refusals, not a promise that every QA
input produces E1 tables.

**Admission binding and Engine guard (QMS #85 design; #88 repair).** The revision-computing
Engine requires a validator-issued `AdmissionContext`. The separate record is generated only
after independent full-QA certification, mechanically recording the operator's source directive
in §3.8. It contains `status: "granted"`, positive integer `qms` (the certifying review), actual
ISO date `operator_directive_date`, `data_map_sha256`, `report_sha256`,
`input_manifest_sha256`, `recorder_files: [{name, sha256}, ...]`, and
`windows: [{cid, window_ts}, ...]`. DATA_MAP, report and manifest pins use canonical LF;
recorder pins use raw bytes. This is a binding mechanism, not a cryptographic signature of
operator authority or certification, and does not prevent deliberate Python modification.

The validator checks the supplied DATA_MAP listing, report, manifest, checksum self-pin and
all archive hashes. Every admitted recorder name must occur in the verified SHA256SUMS set;
its manifest and admission hashes must each be valid 64-hex strings equal to the verified hash.
Null/missing hashes, unlisted names, duplicates and requests outside the explicit file/window
population are refused. Every encountered context window is listed as well; exclusions still
apply. Classification `v3_recorder` is never sufficient admission.

The context retains the validated manifest **bytes**, copied verbatim to the output. Each
index and measurement pass hashes the compressed bytes actually read and refuses a mismatch
before any E1 output is published. The context does not imply the files cannot change. An
Engine is one-shot: a second `run()` refuses, including after a failed first attempt. A new run
requires a new Engine, whose input passes again enforce the bound raw-file hashes.

CLI: `--manifest`, `--archive-pin`, `--out-dir`, optional `--days` within admitted file dates,
`--admission`, `--report`, `--data-map`, and optional archive-location override `--archive`.
The three document paths default to `admission.json`, `report.md`, `DATA_MAP.md` beside the
manifest; pass explicit paths to the pinned documents where stored. The QA manifest remains
`not_granted` and supplies no admission record. Certification binds that manifest separately,
without a circular hash and without a second operator sign-off.

**Builder readings and shared reporting (QMS #86; interpretations accepted at #87).**

- R1: historical compatibility keys remain in CONTRACT; active flags and precedence use QMS #85 keys.
- R2: any present `k` other than strict integer 1 is an anomaly, separate from valid keepalives.
- R3: boundaries require an observed session_stop followed by the next session_start. R tests the
  stop/start interval and session membership; V uses membership because lifecycle rows have no venue
  stamp. No last quote or end of selected files is reinterpreted as shutdown.
- R4–R5: observation sessions contribute PM_BOOK (including keepalives/anomalies), PM_TRADE or
  PM_TRADE_REJECT. Lifecycle alone does not contribute. Foreign reaps are diagnostic and cannot
  satisfy the contributing session's required reap; they do not independently exclude the window.
- R6–R7: m15 requires span 15, `btc-updown-15m-<window_ts>`, end at `window_ts + 900`, a valid
  discovered token pair, and agreement of row metadata. Fallback needs one unambiguous m15 row tuple; its provenance is `rows_fallback_m15`
   and the token pair is unknown, not independently established by discovery.
  Identity conflict excludes; undetermined lifecycle/cutover/silence flags are null and counted;
  endpoints are not evaluated for that invalid identity.
- R8: only valid parsed records with finite receipt stamps contribute session extrema. Malformed
   bytes never extend coverage. Extrema retain `full_session` or `selected_context` provenance. They establish
  containment, not continuous coverage, and are not supplemented with unprocessed-row extrema.
- R9: retain all late books and notifications. Count receipt after end+302 seconds, rows after the
  first reap, and arrivals after the old two-clock cutoff separately; none is a discard rule.
- R10–R11: undefined baseline means both bands undefined; both consumers order files by session id,
  then filename date, then line. Timestamps remain primary within each rule.
- R12: invalid side/leg is visible in QA. E1 refuses otherwise retained windows containing it rather
  than inventing a sign or losing population parity. `no_observations` remains a lifecycle reason.
  Receipt-preceding means strictly earlier. Equality at the two-second cap is eligible.

QA section 7 applies all shared window exclusions and reports overlapping flags, excluded union,
final R/V/horizon/own/rule_common/horizon_common counts, contract inversions and late rows.
Its reference-age census also includes excluded notifications and is labelled separately.
Daily notifications belong to their source-file date; daily window counts may overlap.
`run_population_counts` counts windows once and must equal E1's `population_counts.json` for
the same inputs when E1's refusal conditions above are absent. E1 also writes full `ledger_windows.json` and `ledger_sessions.json`, and checks
stratum-ledger sums against shared counts. QA reads all pinned sidecar files for selected markets;
every unread pinned recorder file is conservatively listed as possible context for every
window, without a nominal-prefetch/linger bound on late arrivals. These flags indicate possible
missing context, not proof of missing rows. Lack of a later maturation snapshot is separate.
The nominal reap allowance is a diagnostic: discovery/network duration is not bounded.
Item-2 reap counter comparisons are finalized over all supplied session/window rows, including
rows after the reap; duplicate reaps are never matches. Item-5 next-book availability uses
complete receipt-ordered genuine eligible books, retaining notification source-file-day attribution.
It is a next-observation diagnostic, not the as-of E1 endpoint.

Raw timestamp and window-identity fields retain exact input numeric precision in JSON and
round-trippable decimal strings in CSV; the six-significant-digit convention applies only to
statistics. Ancillary calendar QA diagnoses nonfinite/missing timestamps as unorderable and
finite stamps outside the supported UTC calendar as `*_utc_unrepresentable`, omitting both
from UTC formatting/lag distributions. The shared §4 finite-clock selectors remain unchanged.

Era remains the measurement rule's origin era under `rule_common`; only band labels come from R.

Binding code conventions: readable over clever; module docstring stating purpose, inputs, outputs and
the contract section implemented; one function per estimand/statistic whose docstring quotes the §4
definition it computes; every exclusion rule commented at the line that applies it; all reported
numbers derived by the script — declared constants (caps, bands, horizons) live only in the named
CONTRACT block that mirrors §4; inputs read only from a directory whose `SHA256SUMS` self-pin equals the configured frozen-archive
pin (§3.6a) — the location is configuration, the identity is the pin; a directory failing the pin is
refused; two runs must produce byte-identical `outputs/measurement/csv/*` and
`input_manifest.json`.

Fixtures `test_task7_gm.py` must cover, with meaningful counterexamples rather than restatements of
the implementation: R/V inversions, equal and missing timestamps, retrospective V references;
invalid newer books, keepalives, exact freshness-cap boundaries; clock and event horizons, gap
crossing, window-end refusal; session rotation versus actual restart, duplicate observations and
counter reconciliation; side/leg signs, band boundaries and undefined strata; unequal-window
weighting and common-population comparisons; empty cells, output-key uniqueness, source-pin refusal
and deterministic serialization.

Sequencing before the first archive run (status 2026-10-06: every step below is complete — implementation
certified at QMS #90, full-archive QA run, binding generated as recorded in §3.8): (1) this contract approved by Astra — DONE at QMS #84 with the
four bindings; (2) the frozen archive (§3.6a) and its input manifest; (3) bounded source QA recording
which populations and meanings are admitted — a notification-level description need not await proof that every venue execution was
captured, but it retains that limitation; (4) independent implementation/full-QA certification and the mechanical population binding
under the operator's existing source directive (§3.8); (5) E2 and E3 remain deferred.
