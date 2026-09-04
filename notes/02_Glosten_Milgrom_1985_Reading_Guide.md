# Reading Guide: Glosten–Milgrom (1985)

**Paper:** Lawrence R. Glosten and Paul R. Milgrom, “Bid, Ask and
Transaction Prices in a Specialist Market with Heterogeneously Informed
Traders,” *Journal of Financial Economics* 14 (1985), 71–100.

**Local PDF:**
[`02_Microstructure/02_Glosten_Milgrom_1985_Bid_Ask_and_Transaction_Prices.pdf`](../02_Microstructure/02_Glosten_Milgrom_1985_Bid_Ask_and_Transaction_Prices.pdf)

**Portfolio connection:** [Task 7 — target-wallet post-fill markout
study](../TASKS.md)

## First orientation

This is a journal paper, not a textbook. It has **five numbered sections**, an
appendix, and references—not chapters.

The central claim is:

> A competitive, risk-neutral market maker can quote a positive bid–ask
> spread even with no inventory cost, operating cost, or expected profit,
> because a trader willing to transact may know something the market maker
> does not.

The market maker loses on average when trading with informed traders. The
spread lets those expected losses be offset by gains from uninformed liquidity
traders. A trade is therefore both a transaction and an information signal.

## Section map

PDF page numbers below refer to the local 30-page file.

| Part | PDF pages | Purpose | What you should retain |
|---|---:|---|---|
| 1. Introduction | 1–6 | Motivation and preview of the results | Adverse selection alone can create a spread; trades reveal information; sufficiently severe adverse selection can stop trade. |
| 2. The basic model | 6–21 | Sequential-trade model and Propositions 1–5 | Quotes are conditional expectations after a hypothetical buy or sell. The spread is an information-protection mechanism. |
| 3. An example | 21–24 | Binary-value numerical model | More informed trading initially widens spreads but can also accelerate price discovery; extreme adverse selection can close one or both sides of the market. |
| 4. A model with discounting | 24–27 | Observed versus realizable returns | Transaction-price returns can exceed returns actually available to an uninformed trader who must buy at the ask and sell at the bid. |
| 5. Conclusion | 27–28 | Results and qualifications | The authors do not claim that adverse selection is the only source of spreads. |
| Appendix | 28–29 | Proof of Proposition 6 | Optional on the first pass. |
| References | 29–30 | Earlier microstructure literature | Useful for seeing how this paper differs from inventory-cost models and Roll (1984). |

## Suggested reading path

### First pass

1. Read the Introduction completely (PDF pages 1–6).
2. In Section 2, read the market sequence and assumptions (pages 6–10).
3. Read the statements and interpretations of Propositions 1–5. Skim the
   longer proofs on the first pass.
4. Read all of Section 3 (pages 21–24). The example makes the abstract model
   much easier to understand.
5. Read the intuition and result in Section 4 (pages 24–27), then the
   Conclusion.
6. Skip the Appendix until you specifically want to reconstruct Proposition
   6.

### Second pass

Return to:

- the zero-profit quote equations on PDF pages 9–10;
- the martingale argument on pages 11–13;
- the serial-correlation decomposition on pages 13–14;
- the volume/spread bound on pages 15–17; and
- the comparative statics on pages 19–21.

## The model in plain language

Trading proceeds sequentially:

1. The specialist posts a bid and an ask for one unit.
2. One anonymous trader arrives.
3. That trader buys, sells, or does nothing.
4. If a trade occurs, its side and price become public information.
5. The specialist updates beliefs and posts new quotes before the next trader.

There are two broad trader types:

- **Informed traders** possess information about the future consensus value
  of the asset.
- **Uninformed liquidity traders** trade because of heterogeneous preferences
  or liquidity needs, not private information.

The specialist cannot identify the arriving trader's type beforehand. A buy
is therefore evidence that the asset may be worth more than previously
thought; a sell is evidence that it may be worth less.

## Key notation

| Symbol | Meaning |
|---|---|
| $V$ | Future consensus value of one share after the informational asymmetry is resolved |
| $H_t$ | Public information available by clock time $t$ |
| $S_t$ | Information available to the specialist |
| $F_t$ | Information available to the arriving trader, including private information when the trader is informed |
| $Z_t$ | Arriving trader's reservation value |
| $A_t$ | Ask: price at which the specialist sells |
| $B_t$ | Bid: price at which the specialist buys |
| $P_k$ | Price of the $k$th transaction |
| $T_0$ | Time at which the informational difference is resolved |
| $\alpha$ | Fraction of informed traders in the Section 3 example |

The equilibrium quotes can be understood as:

$$
A_t = E[V \mid \text{information available to the specialist and a buy}],
$$

$$
B_t = E[V \mid \text{information available to the specialist and a sell}].
$$

The conditioning is the entire mechanism. The ask is not simply the current
estimate of value plus an arbitrary fee. It incorporates what the market maker
would infer from seeing someone accept the ask. The bid incorporates what
would be inferred from someone accepting the bid.

## Section 1 — Introduction

The authors separate their mechanism from the earlier inventory literature.
They deliberately assume away:

- inventory-holding costs;
- fixed and variable transaction costs;
- specialist risk aversion; and
- positive expected specialist profit.

If a spread still emerges, it must come from informational asymmetry inside
the model.

The Introduction previews six important ideas:

1. Bid and ask straddle the public-information estimate of value.
2. Transaction prices form a martingale in the adverse-selection-only model.
3. Spread, trading volume, and underlying value uncertainty are related.
4. Trading tends to transfer insiders' information into public prices.
5. Better information or a greater informed-trader presence worsens the
   specialist's adverse-selection problem.
6. If no break-even quote attracts enough uninformed trading, the market can
   shut down and stop producing the information that might have narrowed the
   spread.

The section also previews the difference between a return calculated from two
observed transaction prices and a return an investor could actually realize by
crossing the spread.

## Section 2 — The basic model

### Assumptions to keep visible

- The specialist and all traders are risk-neutral.
- Quotes are competitive and produce zero expected profit separately on
  specialist purchases and sales.
- The specialist has unlimited cash and inventory at zero holding cost.
- Traders arrive one at a time, anonymously.
- Every trade is for one unit.
- Traders use market orders; strategic limit-order choice is excluded.
- The specialist knows the probabilistic arrival structure but not the next
  trader's type.
- Trades and transaction prices are publicly observed.
- Informational differences disappear at the future time $T_0$.

These assumptions isolate adverse selection. They are not a literal
description of a modern electronic limit-order book.

### Proposition 1 — quotes surround expected value

The ask is at least the current common-information expectation of $V$, and the
bid is at most that expectation. If adverse selection is genuinely possible,
the inequalities are strict.

Intuition: someone who buys at the ask is disproportionately likely to have
favourable information; someone who sells at the bid is disproportionately
likely to have unfavourable information.

### Proposition 2 — transaction prices form a martingale

Immediately after a trade, its transaction price equals the specialist's
updated conditional expectation of $V$. Consequently, the next transaction
price has no predictable change given the specialist's or public information.

This does **not** mean prices are constant. It means the next price innovation
has conditional mean zero.

An important distinction follows:

- A spread caused solely by adverse selection need not generate negative
  serial correlation in transaction-price changes, because the trade changes
  the estimate of fundamental value.
- A cost or profit component added mechanically around value produces
  bid–ask bounce and negative serial correlation.

The paper therefore proposes transaction-price serial correlation as a clue
about the composition of the spread. It does not claim that serial correlation
alone cleanly identifies adverse selection in real data.

### Proposition 3 — spread, volume, and information

Under a balance condition that keeps the probability of buys and sells away
from zero, expected trading volume multiplied by the squared average spread is
bounded by underlying value uncertainty, with the paper's balance factors.

Interpretation:

- repeated trades reveal information;
- there is only a finite amount of uncertainty to learn about; and
- with enough continued trading, adverse-selection spreads tend to shrink.

The result is a bound, not a ready-made empirical regression and not a claim
that every observed market obeys an exact inverse-square-root law.

### Proposition 4 — beliefs converge

As balanced trading continues, the specialist's and traders' conditional
expectations converge in probability. Private information becomes embedded in
public prices.

The associated inventory result is asymptotic: specialist inventory becomes
driftless as beliefs converge. Before convergence, asymmetric information can
still cause inventory to accumulate in one direction. A risk-averse specialist
would react to that inventory, but inventory control is intentionally absent
from this model.

### Proposition 5 — comparative statics

Holding the same trading history fixed, the model's ask rises and bid falls
when:

1. insiders receive finer information;
2. the informed-to-uninformed arrival ratio increases; or
3. uninformed supply and demand become more elastic in the paper's formal
   sense.

The fixed-history qualification matters. More insider activity widens the
spread immediately, but the resulting informed trades may reveal information
more quickly and narrow later spreads. An immediate comparative-static result
must not be presented as an unconditional long-run relationship.

## Section 3 — The binary-value example

The example reduces the future value to either $1$ or $11$. Insiders know
which value is correct. The specialist starts from a prior probability and
updates it with Bayes' rule after every buy or sell.

Two liquidity-trader cases are compared:

- perfectly inelastic supply and demand; and
- a uniform distribution of liquidity preferences, producing elastic demand.

The specialist's posterior probability is both a Markov process and a
martingale. In the inelastic case, log posterior odds behave like a random walk
driven by the cumulative excess of buys over sells.

For a small informed fraction $\alpha$, the example finds approximately:

- spread size proportional to $\alpha$; and
- time required to assimilate the information proportional to
  $1/\alpha^2$.

Thus, doubling a small informed fraction roughly doubles the initial spread
but quarters the information-assimilation time in this specific example.

With elastic liquidity demand, sufficiently high informed participation can
eliminate any ask at which the specialist both breaks even and attracts a
buyer. In the paper's numerical parameterization, this happens at
$\alpha=0.3$. That number is an example result—not a universal shutdown
threshold.

The feedback loop is the deeper lesson:

```text
more adverse selection → wider quotes → less trade → less information revealed
                      → informational disagreement persists
```

## Section 4 — A model with discounting

The paper introduces a positive required return while preserving the same
information mechanism.

Its key distinction is between:

- **observed return:** calculated from a sequence of transaction prices; and
- **realizable return:** obtained by an uninformed trader who buys at an ask
  and later sells at a bid.

The observed short-horizon return can be higher because the investor cannot
generally buy at the first observed transaction price and sell at the later
one. The uninformed trader must cross the spread. In the model, the discount
rate embedded in observed prices can be interpreted as the normal required
return plus what uninformed traders expect to lose to informed traders.

The distortion becomes less important per period over a longer holding
horizon because the one-time spread cost is amortized across more periods.

The small-firm and neglected-firm discussion is an application proposed by
the authors, not a result that the model empirically proves.

## Section 5 — Conclusion

The conclusion restates the mechanism and adds an important limitation:
adverse selection is not asserted to be the only source of the spread.
Inventory costs, risk aversion, operating costs, and market power can coexist
with it.

The paper's contribution is to show that the informational component has
different dynamic implications:

- trades update value estimates;
- spreads can decline as information is assimilated;
- a severe lemons problem can stop trade; and
- transaction-price returns can differ from realizable returns.

## Translation to our market-making project

The model's “specialist” should not be mapped literally onto the prediction
market. A modern CLOB has competing liquidity providers and limit orders, not
one designated, unconstrained dealer. The portable mechanism is:

> An execution against a passive quote may be selected by someone with better
> short-horizon information, so the execution itself changes the conditional
> value of the position.

That mechanism leads naturally to Task 7's post-fill markout question:

- After a target-wallet maker fill, does the reference price move in the
  aggressor's favour and therefore against the maker?
- Does that movement vary with spread, depth, probability, time to resolution,
  BTC volatility, fill size, or proximity to sharp book moves?
- At which horizons does any adverse movement appear or decay?

The direction convention must be written explicitly before calculation. A
maker sell corresponds to an aggressor buy; a maker buy corresponds to an
aggressor sell. A positive “aggressor-signed” markout and a positive
“maker-adverse” markout can describe the same price movement, while a
maker-signed markout would have the opposite sign.

Repository boundaries still govern the study:

- target-wallet fills describe that wallet's behaviour, not venue-wide signed
  order flow;
- seller records require the contract-valid maker filter;
- historical books support snapshot-based, approximately one-second markouts,
  not exact event-level reconstruction; and
- a post-fill association is not proof that the counterparty possessed private
  information.

Accordingly, the deliverable remains a **target-wallet post-fill markout
study**, not a market-wide toxicity estimate and not a direct empirical test
of every Glosten–Milgrom assumption.

## What not to conclude from the paper

- It does not say every spread is entirely adverse selection.
- It does not model queue position, order cancellation, or exact fill
  probability.
- It does not model inventory-sensitive quoting.
- It does not imply that every buy predicts a price rise with certainty.
- Its martingale result does not mean transaction prices cannot move.
- The $\alpha=0.3$ shutdown point belongs only to the paper's numerical
  example.
- Its comparative statics hold with trading history fixed; learning changes
  the later state of the market.
- It does not establish that a particular real-world market-making strategy is
  profitable or unprofitable.

## Comprehension questions

You understand the paper's core mechanism if you can answer these in your own
words:

1. Why is the ask $E[V\mid\text{buy}]$ rather than simply $E[V]$?
2. Why do the bid and ask straddle the current common-information value?
3. Why can an adverse-selection spread coexist with martingale transaction
   prices?
4. Why does adding a non-informational transaction-cost component create
   bid–ask bounce?
5. How can more informed trading both widen the current spread and accelerate
   later price discovery?
6. Why can a wide spread create a self-reinforcing market shutdown?
7. What is the difference between a transaction-price return and a realizable
   ask-to-bid return?
8. Which model assumptions fail when translating from a specialist market to
   our prediction-market CLOB?

## One-sentence portfolio takeaway

Glosten–Milgrom supplies the theoretical reason for measuring post-fill
markouts: a passive fill may be costly not merely because a spread was too
narrow, but because the decision to trade against the quote is itself
information about the asset's conditional value.
