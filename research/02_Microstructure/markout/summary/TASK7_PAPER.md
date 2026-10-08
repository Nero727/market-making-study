# Do Quotes Follow Trades? Glosten–Milgrom on Polymarket's 15-Minute Bitcoin Markets

*Quant Market Making Study, task 7. Drafted by Claude (Opus 5.5) from the study's task-7 results and reviewed by Astra (an independent GPT-6-based reviewer). Data: recorded order books and trade notifications spanning 19 UTC dates, 2026-09-16 to 2026-10-04. The full technical record — measurement contract, data audit and review history — is `TASK7_GM_APPLICATION_AND_DATA_2026-09-17.md` in this folder.*

## Abstract

Glosten and Milgrom (1985) explain how information conveyed by trades can sustain a bid–ask spread. We apply that idea to recorded quotes and trade notifications in Polymarket's 15-minute Bitcoin markets. The capture contains 1,535,441 trade notifications and 27,625,500 recorded book updates across 1,752 windows, of which 1,737 pass the window-level exclusions. At the next recorded book update, mean signed midpoint revisions are positive in 103 of 106 reportable cells. In the central-price, early-window groups from September 20 onward, the mean revision-to-spread ratio is 0.30–0.50, and ten-second mean revisions exceed next-update means. This resembles the directional implication of information-based trading, but does not establish permanent impact. The model's belief revision is not identical to a quoted-midpoint revision. Mechanical liquidity removal, public news and inventory changes remain competing explanations, and neither informed trading nor maker profitability is identified.

## 1. Introduction

A market maker who posts both a bid and an ask faces a basic risk: the traders who accept its quotes may know something it does not. Glosten and Milgrom (1985, hereafter GM) turned this into a model in which a spread exists even with no inventory risk and no costs, purely because some traders are informed. The model's sharpest observable implication is about what happens *after* a trade: the market's best estimate of value moves in the direction of the trade, because the trade itself is evidence. Measuring how quotes respond to trades is a standard way to look for this effect (Hasbrouck, 1991); Harris (2003, chapters 13–14) gives a practitioner's account of dealers and spreads.

Binary prediction markets give the model a useful application: the token ultimately pays $1 or $0 under the market's resolution rules. Each 15-minute window lists two tokens, UP and DN, with complementary payoffs: exactly one pays $1, according to the market's resolution rule on whether Bitcoin's reference price rose over the window. Its quoted price can serve as a probability-like indicator, but need not equal a common belief. The distinction matters here: the technical record identifies a sample market using a Chainlink TWAP resolution rule, whereas the recorded exchange spot prices are different signals. Faster observation or better interpretation of those signals could confer an information advantage without advance knowledge of the final outcome. This study does not verify settlement outcomes.

This paper applies GM to a capture spanning 19 UTC dates. Section 2 derives four model benchmarks; Section 3 explains their imperfect mapping to the order book. Sections 4–6 describe the data, measurement and results, followed by limitations and conclusions.

## 2. The model and its predictions for a binary market

GM models sequential arrivals with heterogeneous information and competitive, risk-neutral quote setting. Its zero-profit ask and bid are conditional expectations of value given a purchase or sale. Perfect knowledge of the payoff and compulsory, equally likely uninformed buys and sells are assumptions of the binary illustration below, not requirements of GM's general model.

To put numbers on this, take a stylized binary version with `0 < p < 1` and `0 < θ < 1`. The token pays `V = 1` or `V = 0`; the dealer's current belief is `p = P(V = 1)`. A share `θ` of arriving traders are informed and trade in the direction of `V`; the rest buy or sell with equal probability. Bayes' rule gives

    A = E[V | buy]  = p (1 + θ) / (1 − θ + 2θp)
    B = E[V | sell] = p (1 − θ) / (1 + θ − 2θp)

| belief `p` | informed share `θ` | ask `A` | bid `B` | spread | move after a buy, `A − p` | as a share of the spread |
|---:|---:|---:|---:|---:|---:|---:|
| 0.1 | 0.20 | 0.1429 | 0.0690 | 0.0739 | 0.0429 | 0.58 |
| 0.5 | 0.20 | 0.6000 | 0.4000 | 0.2000 | 0.1000 | 0.50 |
| 0.9 | 0.20 | 0.9310 | 0.8571 | 0.0739 | 0.0310 | 0.42 |

Four benchmarks follow for beliefs in the illustration; applying them to quoted midpoints requires the qualifications in Section 3:

1. **Direction.** After a buy, the market's estimate of value rises; after a sell, it falls.
2. **Size.** After a buy the dealer's belief changes from `p` to `A`. Its revision relative to the spread is `(A − p)/(A − B) = 1/2 + θ(1/2 − p)`; the sell counterpart is `1/2 − θ(1/2 − p)`. At `p = 0.5` both equal one half, and for fixed interior `p` both tend to one half as `θ → 0`. These are belief revisions: the quote midpoint `M(p) = (A(p) + B(p))/2` generally differs from `p`. The half-spread comparison is therefore a rough benchmark for our measured midpoint changes.
3. **Permanence.** A conditional expectation of a fixed payoff has zero expected subsequent change given current information. This rules out predictable reversal of the belief update under the model; it does not forbid reversals on individual paths or establish the same property for quoted midpoints. Inventory models such as Ho and Stoll (1981) allow temporary quote shading as inventory changes, but provide no calibrated ten-second reversal threshold for these data.
4. **Price level.** For fixed `0 < θ < 1`, the absolute spread and belief revision vanish as `p` approaches 0 or 1. The revision-to-spread ratios instead vary linearly with `p`: at `θ = 0.2`, the buy ratio is 0.58 at `p = 0.1` and 0.42 at `p = 0.9`, with the reverse for sells. The normalized benchmark does not predict a hump in the middle or a collapse at both boundaries.

The binary illustration has no seconds-based calibration, inventory or costs. GM's general model does include clock time and public information. The illustration supplies qualitative benchmarks, not a fitted model of these markets.

## 3. From the model to Polymarket

The mapping from GM to a Polymarket window is imperfect, and the gaps matter for every result below.

| Model object | Polymarket counterpart | Gap |
|---|---|---|
| One competitive dealer's bid and ask | The best bid and ask of a limit-order book, set by many resting traders | No single "dealer belief" exists; the quotes mix many participants' information and inventory |
| The dealer's estimate of value | The quoted midpoint, `(bid + ask) / 2` | The midpoint is an observable proxy, not an estimate anyone states |
| A trader accepting a quote | A trade notification from Polymarket's live feed: taker side, price, size, time | A notification is not a certified execution |
| The asset value `V`, revealed at `T_0` | The token's payoff under its resolution rules | Window end, public revelation and confirmed settlement need not coincide; outcomes are not verified here |
| The informed share `θ` | Unobserved | Cannot be estimated from these data |

Two venue features complicate the illustration. About 90% of notifications are buys, unlike its assumed 50/50 uninformed flow. An on-chain sample check found no side-label disagreements (Section 4), but the cause of this imbalance is unestablished. UP and DN have complementary binary payoffs, so buying DN and selling UP have similar directional exposure but different transactions and inventory requirements. We retain all four side-and-token groups separately.

## 4. Data

The frozen capture spans 2026-09-16 to 2026-10-04 and contains sampled order-book records, trade notifications and Bitcoin prices from two exchanges, recorded on a server in Ireland. It comprises four recorder sessions, with restart boundaries and feed gaps. Observing all expected window identities does not establish that every message or execution was captured.

| | |
|---|---:|
| recorded lines | 47,488,864 |
| malformed lines | 0 |
| order-book updates (excluding keep-alive repeats) | 27,625,500 |
| trade notifications | 1,535,441 |
| 15-minute windows expected / observed | 1,752 / 1,752 |
| windows excluded / retained | 15 / 1,737 |
| trade-notification receipt timestamp minus exchange timestamp | median 12 ms; 99th percentile 356 ms |
| buy share of trade notifications | 89.6% |
| sampled labels agreeing with the on-chain taker side | 2,050 / 2,050 |
| settled trades without a recorded notification (60 random windows) | 432 / 47,428 (0.91%) |
| transaction-group reconciliation of feed and trade API | 1,225,553 shared; 309,888 feed-only; 33,207 API-only |

Fifteen windows were excluded before any result was computed, by rules fixed in advance: the window in which the recorder was upgraded, four windows affected by recorder restarts, two at the end of the recording, and eight in which the book went silent for more than 60 seconds. The timing diagnostic also differs by era: the notification-count-weighted daily share whose tape-preceding book has a later exchange timestamp is 8.1% before September 20 and 0.4% from that date. We report the two periods separately and treat the later one as the cleaner.

Trade direction uses the venue-provided BUY/SELL label, interpreted here as the taker's side. The recorder preserves that label, and it agrees with Polymarket's trade API in all 1,225,111 unambiguous matched pairs. Because both feeds come from Polymarket, we also checked the label against blockchain transaction receipts and settlement events. We drew a simple random sample of 1,000 of the 1,535,441 notifications, a further 1,000 SELL-labelled notifications, and 50 of the 442 whose trade-API match is ambiguous. Two independently written decoders read each transaction's settlement events and agreed on all nine compared candidate fields in all 2,050 cases; one of them was run without access to the labels. Each of the 2,050 transactions contained exactly one settlement group for the notification's token, and its share amount equalled the notification's size exactly. The side of the taker order recorded on-chain agreed with the label in all 2,050 cases, and none was unresolved. Individual one-sided 95% upper confidence bounds on the mislabelled share are 0.30% overall, 0.33% for BUY labels (904 in the random sample) and 0.27% for SELL labels (1,096), using a binomial approximation for the captured frame; they do not bound errors in window-weighted midpoint revisions or individual result cells. In the random sample, 90.4% of notifications were buys on-chain (95% interval 88.4–92.1%), and 80.1% settled at least partly by minting a new token pair, which matches a buyer of one token with buyers of the other. This is consistent with, but does not establish, an explanation of the buy share. The check found no label disagreement in the sample and supports interpreting the recorded side as the contract-designated taker's side; it does not establish off-chain order-arrival priority or reveal trades missing from the capture.

A second on-chain check started from the blockchain rather than from the recording. For a simple random sample of 60 of the 1,750 complete 15-minute windows, we enumerated settlements of the window's two tokens using the known Polymarket exchange event types, confirmed the list with a second data provider, and linked settlements to notifications by transaction hash and token. Of 47,428 trades settled between 10 seconds after a window opened and 10 seconds before it closed, 432 (0.91%; approximate window-bootstrap 95% interval 0.57–1.32%) have no recorded notification. The share was 2.89% before September 20 and 0.31% from that date, 0.92% for buys and 0.83% for sells, and between 0.3% and 1.2% across settlement-price and time bands. Omission rates vary by window: 19 of the 60 have none and one has 5.3%. About 15% of misses fall within 30 seconds of a recorded feed reconnection, error or close event, or a book silence longer than 60 seconds, against 0.7% of all settled trades; this is a cross-clock timing association. The BUY share is 88.54% among all settled trades and 88.53% among captured ones: including the missing trades raises it by 0.0096 percentage points in this sample and leaves BUY dominance intact. In the separate reverse check, 7 of 46,819 notifications whose venue time lies in the cores reference transactions that failed on-chain. E1 remains an analysis of recorded notifications and was not re-estimated; the effect of these omissions and failed-transaction notifications on its midpoint revisions was not assessed.

## 5. Measurement

For each trade notification we compare two quoted midpoints of the traded token: the last one before the trade, and one at a chosen horizon after it. The **signed revision** is

    revision = s × (later midpoint − earlier midpoint),    s = +1 for a buy, −1 for a sell,

so a positive revision means the midpoint moved toward the trade, as GM predicts. Horizons are measured either in time — 1, 10, 60 and 300 seconds — or in recorded book updates: the next update and the 5th and 20th after the trade. Endpoint rows are selected before checking eligibility: both prices must satisfy `0 ≤ bid < ask ≤ 1`, and the earlier quote must be at most two seconds old. The contract also excludes paths with disqualifying gaps or boundaries. Price arithmetic is exact, so an unchanged midpoint gives a revision of exactly zero.

Trades are grouped into cells by side, token, the price before the trade (seven bands), the time left in the window (three bands) and the period (before or from 2026-09-20); cells are never pooled. Within a cell each 15-minute window counts equally, so a burst of trades in one window cannot dominate. We report a cell only if it holds at least 20 trades from at least 5 windows. Comparisons across horizons use only trades whose midpoint is observed at all seven horizons, so that every horizon describes the same trades. This excludes trades in the last five minutes of a window, for which the 5-minute horizon does not exist.

Timing is measured on receipt timestamps (R) and exchange timestamps (V). Among reportable cells using notifications common to both rules and equal window weights, the largest absolute mean difference is 0.09 cents from September 20 and 0.26 cents before. This agreement is conditional on matching populations: with each rule's own population the corresponding maxima are 1.26 and 1.23 cents; with each rule's population common across horizons they are 1.29 and 0.76 cents. The main tables show R, and Table 1 also reports V.

## 6. Results

### 6.1 Direction

Mean revisions have the model's predicted sign in most cells at short horizons. Table 1 counts positive cell means; it does not count the fraction of notifications with positive revisions or test the model statistically.

*Table 1. Cells whose mean revision is positive (toward the trade), out of all reportable cells; trades observed at all seven horizons.*

| horizon | receipt clock (R) | exchange clock (V) |
|---|---:|---:|
| next update | 103 / 106 | 103 / 106 |
| 5th update | 102 / 106 | 103 / 106 |
| 20th update | 90 / 106 | 91 / 106 |
| 1 s | 98 / 106 | 100 / 106 |
| 10 s | 71 / 106 | 72 / 106 |
| 60 s | 61 / 106 | 61 / 106 |
| 5 min | 56 / 106 | 55 / 106 |

By the next recorded book update, the midpoint has moved toward the trade on average in 103 of 106 cells. The consistency falls with the horizon, to 61 of 106 at 60 seconds and 56 of 106 — about half — at five minutes.

### 6.2 Size

Table 2 follows the most active price band — midpoint at least 40 but below 60 cents, at least eight minutes remaining, from September 20 — across horizons. Figure 1 shows selected columns. Its horizontal positions are categories, not elapsed-time distances; a next-update observation has no fixed delay.

*Table 2. Mean signed revision in cents (rule R; midpoint [0.40,0.60); 8–15 minutes remaining; from 2026-09-20; common population across all seven horizons; equal window weights).*

| | N | next update | 1 s | 10 s | 20th update | 60 s | 5 min |
|---|---:|---:|---:|---:|---:|---:|---:|
| BUY UP | 85,654 | +0.48 | +0.86 | +1.00 | +0.94 | +0.97 | +1.07 |
| SELL UP | 5,783 | +0.59 | +0.96 | +0.90 | +0.98 | +0.67 | +0.33 |
| BUY DN | 81,934 | +0.43 | +0.68 | +0.67 | +0.70 | +0.07 | -1.07 |
| SELL DN | 3,873 | +0.34 | +0.59 | +0.64 | +0.67 | +0.79 | +1.38 |

![Figure 1](figures/fig1_revision_by_horizon.png)

At the next recorded update, the four groups' mean revisions are 0.34–0.59 cents and their mean revision-to-spread ratios are 0.30–0.50. At one second the means are 0.59–0.96 cents; at ten seconds the mean ratios are 0.57–0.90. These magnitudes can be compared descriptively with the illustration's belief-revision benchmark, but neither the informed share nor the mapping from beliefs to quoted midpoints is estimated. All four next-update weighted signed medians are zero. A zero signed median does not establish that most notifications have zero revisions; the positive weighted shares in these cells are 21.6–31.2%.

### 6.3 Permanence

In these four groups, ten-second mean revisions exceed next-update means. This does not establish an unreversed path: BUY DN declines slightly from +0.68 cents at one second to +0.67 at ten seconds, and SELL UP from +0.96 to +0.90. Neither these averages nor the selected horizons distinguish permanent information effects from inventory adjustment, intervening trades or public news.

At five minutes, mean revisions for BUY UP and BUY DN are +1.07 and −1.07 cents. UP rising and DN falling are directionally compatible with an increase in UP's implied probability. However, the two means use different notification times, window populations and weights. Their near symmetry does not establish a shared underlying price movement, a Bitcoin-news explanation or the absence of trade-related information. That separation remains unidentified at every horizon.

### 6.4 Price level

Figure 2 compares mean revision-to-spread ratios at the next recorded update with the illustration's belief-revision ratios at an arbitrary `θ = 0.2`. The dashed lines are an unfitted reference, not a calibrated prediction for midpoint revisions. Price-band midpoints stand in for the illustration's unobserved belief `p`.

![Figure 2](figures/fig2_revision_by_price.png)

*Table 3. Mean of revision/spread at the next recorded update, by baseline midpoint band (rule R; 8–15 minutes remaining; from 2026-09-20; own eligible population; equal window weights). Notification counts in brackets.*

| price band | BUY UP | SELL UP | BUY DN | SELL DN |
|---|---:|---:|---:|---:|
| [0.00,0.05) | 0.34 (420) | -0.01 (95) | 0.37 (722) | 0.00 (171) |
| [0.05,0.20) | 0.41 (12,392) | 0.17 (2,513) | 0.37 (12,749) | 0.06 (2,318) |
| [0.20,0.40) | 0.45 (45,573) | 0.37 (5,978) | 0.44 (46,537) | 0.16 (4,005) |
| [0.40,0.60) | 0.43 (89,959) | 0.50 (6,041) | 0.39 (86,981) | 0.30 (4,056) |
| [0.60,0.80) | 0.29 (72,602) | 0.44 (5,273) | 0.27 (59,453) | 0.20 (3,422) |
| [0.80,0.95) | 0.15 (25,474) | 0.38 (2,342) | 0.14 (19,634) | 0.11 (1,247) |
| [0.95,1.00] | 0.07 (1,852) | 0.16 (258) | 0.02 (981) | 0.05 (88) |

Observed normalized revisions are generally higher in the interior bands and lower toward the extremes. That hump is not predicted by the illustration's normalized ratios, which are linear in belief. In the interior bands, buy ratios are higher at low than high prices, with the reverse comparison for sells, qualitatively resembling the illustration's asymmetry. Their levels do not validate or reject a calibrated GM model because `θ` and the belief-to-midpoint mapping are unestimated. The two outer bands are displayed without economic interpretation, as specified in the measurement contract. Boundary constraints and quoting conventions could matter, but these tables do not identify their contribution.

## 7. Shortcomings of the approach

The results above are descriptive. They show quote movements consistent with GM; they do not show that GM is the reason. The main shortcomings fall into five groups.

**The model does not describe this market's structure.**

- *Many makers, not one dealer.* GM's quotes are one dealer's conditional expectations. Polymarket's best quotes come from whichever resting order is most aggressive, each with its own information, inventory and risk limits. There is no single belief whose revision we could observe.
- *Inventory, risk and costs.* Real quotes can reflect inventory management, fees and rebates as well as information. An inventory explanation cannot be accepted or rejected from a ten-second comparison without inventory observations and a calibrated adjustment model.
- *Size and order scheduling.* The illustration assumes unit arrivals and equally likely uninformed buys and sells. GM's general model is broader and permits multiple orders. We do not stratify notifications by size or identify parent orders.
- *Paired tokens.* A trade in UP can be matched against a trade in DN through the exchange minting or merging a token pair, so who bears the adverse selection of a given trade is not observed. In the random on-chain sample of Section 4, 80.1% of notifications involved minting and 2.5% involved merging; either route could also include direct fills.

**The measurement cannot isolate information.**

- *Mechanical impact.* Removing liquidity at the best ask can raise the midpoint without a belief change. Linked execution and book-depth data could help assess this channel, but depth controls alone would not identify information effects, and exact queue position is unavailable.
- *Public information and intervening trades.* The same Bitcoin news can prompt both a trade and a quote update. Our horizons also contain other trades, so the revision is not an isolated response to one notification. We control for neither channel. Faster processing of public signals could confer an advantage, but these data do not identify who had it.
- *The midpoint is a proxy.* Discrete quotes need not equal anyone's belief, and the applicable tick and fee regimes are not pinned for the sample. Zero signed medians do not measure the fraction of unchanged midpoints.
- *No estimate of the informed share.* `θ`, the model's central parameter, is not identified, and we did not tabulate observed spreads by price level, so GM's predictions about spreads themselves remain untested.

**The data have limits.**

- *Notifications, not executions.* The unit is a message from Polymarket's live feed. Matched by transaction against Polymarket's trade API, 309,888 transaction groups appear only in the feed and 33,207 only in the API. Neither source certifies that every execution was captured. The on-chain checks in Section 4 found no side-label disagreements in the sampled notifications and, in a random sample of windows, about 0.9% of settled trades (0.3% from September 20) without a notification; missing settlements were not added to E1, and some notifications reference failed transactions; capture completeness and the effect on midpoint revisions are not established for the full archive.
- *One snapshot, one period.* The capture spans 19 UTC dates with partial boundary dates, one asset and one market type. The trade API's finality per window is unestablished.
- *Timing.* The book stream is throttled to about one update per 100 ms, so the next recorded update need not be the exchange's next change. Receipt and venue clocks can select different references; the pre-September-20 inversion diagnostic is 8.1%, and timestamp differences are not pure network-latency measurements.

**The statistics are descriptive.**

- *No uncertainty intervals for midpoint revisions.* Notifications share quote paths, and dependence may extend across windows. The side-validation intervals in Section 4 do not quantify uncertainty in the midpoint-revision estimates. Equal window weighting describes the average contributing window, rather than the average notification across the full sample. The positive-cell census is descriptive, not a significance test.
- *Many cells and an exploratory sample.* Seven horizons, four side-and-token groups, seven price bands, three time bands and two periods produce many comparisons. The measurement contract preceded E1 computation but followed data inspection, including the timing-era split. There is no untouched validation sample.
- *Selection and normalization.* The common-horizon sample excludes the last five minutes and requires usable future quotes at every horizon. Such selection can depend on market conditions, so these averages need not represent all notifications. Revision-to-spread statistics average individual ratios and can be sensitive to narrow spreads.

**The economically central question is not answered.**

- *No measurement of maker profitability or informed-trading losses.* A signed comparison of execution price with verified terminal payoff would describe the gross payoff of holding the trade to settlement. It would not by itself isolate adverse selection or establish makers' realized profit: counterparty identity, inventory transactions, fees, rebates and hedging also matter. This study measures none of those economics.

## 8. Conclusion

Recorded midpoint revisions have positive cell means in 103 of 106 reportable cells at the next recorded update. In the central-price, early-window groups from September 20 onward, mean revision-to-spread ratios are 0.30–0.50. These findings resemble the directional implication of GM's information mechanism, but the quoted midpoint is a proxy for belief, the half-spread benchmark is illustrative, and the normalized price-level shape is not a GM prediction. Larger ten-second than next-update means do not establish permanence. Information, liquidity removal, public news and inventory management remain unresolved explanations.

Useful extensions are verified execution and settlement comparisons, controls for public signals and intervening order flow, and linked depth and inventory observations. Each would address a missing part of the application; none alone would identify informed trading or maker profitability. Inventory models offer a complementary framework, with their adjustment speed calibrated rather than assumed.

## References

- Glosten, L. R., and Milgrom, P. R. (1985). Bid, ask and transaction prices in a specialist market with heterogeneously informed traders. *Journal of Financial Economics*, 14(1), 71–100.
- Harris, L. (2003). *Trading and Exchanges: Market Microstructure for Practitioners.* Oxford University Press.
- Hasbrouck, J. (1991). Measuring the information content of stock trades. *Journal of Finance*, 46(1), 179–207.
- Ho, T., and Stoll, H. R. (1981). Optimal dealer pricing under transactions and return uncertainty. *Journal of Financial Economics*, 9(1), 47–73.

## Appendix: data and reproducibility

The analysis reads only a frozen, hash-verified copy of the recorded capture, approved for this task by the study owner. The quality check, the measurement and the figures are produced by scripts in `../code/`, and all result tables are in `../outputs/` (see `../outputs/README.md`). The implementation was independently reviewed before the results were computed, and the results were independently re-derived for a sample of cells. The trade-side labels were checked against the blockchain for a random sample (Section 4; `../outputs/quality_check/side_chain_check/`), and the capture's completeness for a random sample of windows (`../outputs/quality_check/completeness_check/`). The raw capture is not distributed with this paper; the archived inputs and their hashes are retained for reproducibility.
