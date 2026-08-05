# The BTC up/down markets as an institution — a Harris-style characterisation

*2026-08-05 · surface-level structural characterisation of the Polymarket
5-minute and 15-minute BTC up/down markets, in the taxonomy of Harris,
"Trading and Exchanges" (chs. 3–7). Every claim carries one of three tags:*

- **[measured]** — computed from our data by
  [`characterise_market_structure.py`](characterise_market_structure.py) or
  [`participants_check.py`](participants_check.py) (outputs in `outputs/`);
- **[documented]** — stated by an official Polymarket source, URL given,
  retrieved 2026-08-05;
- **[open]** — neither measured nor found in official sources.

*Data window: 2026-03-02 → 03-22. Venue documentation reflects its
2026-08-05 state; changes since the data window are flagged where found.*

## 1. The instrument

A binary contingent claim: "will BTC end this window at or above its starting
price?" Each market has an UP and a DOWN token (ERC-1155 conditional tokens,
CTF). Every UP+DOWN pair is **fully collateralized by exactly $1**; pairs can
be *split* (mint $1 → UP+DOWN), *merged* (pair → $1), and winning tokens
*redeem* for $1.00 **[documented:**
docs.polymarket.com/trading/positions/how-positions-work,
concepts/resolution**]**. Collateral in our data window was USDC.e; pUSD
replaced it on 2026-04-17 — after our window **[documented: changelog]**.

Resolution: "Up" iff the Chainlink BTC/USD data-stream price at window end is
**≥** the price at window start (ties resolve Up) **[documented: the market
pages' own resolution text]**. Whether resolution is fully automated
(Chainlink Automation) rather than UMA-voted is asserted in a Polymarket
press release but not in docs — **[open]** in the docs' own terms. ⚠️ Regime
change: from **2026-08-07**, resolution reportedly moves from last-price to
TWAP (30 s for 5-min, 60 s for 15-min markets); the TWAP feeds and the
Aug-4 launch date are documented, the resolution-rule mapping is not yet
**[documented/partial: docs.polymarket.com/market-data/chainlink-twap]**.
Any forward data we collect will straddle a different resolution regime than
the historical window — this matters for Phase 7 planning.

The empirical face of the $1-pair structure is **parity**: on snapshots where
both legs quote a valid two-sided book, `UP mid + DOWN mid − 1` has median
exactly 0, mean absolute deviation 0.0006 (m15) / 0.0014 (m5), and lies
within 0.001 in 94% / 90% of snapshots **[measured]**. The law of one price
holds tightly; whatever mint/merge arbitrage exists, it works.

## 2. Market type (Harris ch. 5 taxonomy)

A **continuous, order-driven market with a central limit order book** —
"Polymarket uses a Central Limit Order Book (CLOB) for trading", in a
"hybrid-decentralized" design: orders are EIP-712 **signed messages**,
matched **off-chain by an operator**, settled **atomically on-chain** by the
CTF Exchange contract on Polygon **[documented:
docs.polymarket.com/concepts/prices-orderbook, concepts/order-lifecycle,
github.com/Polymarket/ctf-exchange]**. Matching can itself mint: crossing UP
and DOWN offers summing to $1.00 creates a new pair **[documented:
help.polymarket.com "how are prices calculated"]**.

- Order types: limit (GTC / GTD), market (FAK / FOK), and **post-only**
  (rejected rather than matched if marketable) **[documented:
  docs.polymarket.com/trading/place-orders]**.
- A **250 ms taker-delay window** holds marketable orders before matching on
  markets that enable it **[documented: concepts/order-lifecycle]**.
- **Priority rule: not officially documented.** Price-time priority is
  asserted only by third parties; no Polymarket page states the matching
  priority **[open]**.
- No designated dealer or specialist exists in the documentation; liquidity
  provision is voluntary (Harris's "order-driven market without designated
  dealers"), encouraged by a maker-rebates program **[documented:
  docs.polymarket.com/programs/maker-rebates]**.

Our data is consistent with all of this: every fill carries an
`order_hash` (signed order), a `tx_hash` (on-chain settlement), and a
maker/taker role **[measured]**.

## 3. Trading session

**Continuous and around the clock — measured, not documented.** The global
venue's docs nowhere state trading hours **[open]**; our data shows book
activity in **all 24 UTC hours** in both markets, with hourly shares ranging
1.7%–7.0% (uniform would be 4.2%) — continuous trading with a mild intraday
cycle **[measured]**. New windows open every 5 / 15 minutes; each market
lives exactly one window. In Harris's terms: a continuous trading session in
an endless series of very short-lived instruments.

## 4. Price increments

Tick size is a **per-market parameter** from the set {0.1, 0.01, 0.005,
0.0025, 0.001, 0.0001}; the CLOB rejects non-conforming prices; the active
value must be read from the market, not assumed **[documented:
docs.polymarket.com/market-data/market-details]**. What we measured: every
book price in the window sits on the 0.001 grid; ~84% of the wallet's fills
execute at exact 0.01-grid prices; the remainder are mostly ratios finer
than 0.001 (plausibly partial-execution arithmetic — unresolved)
**[measured]**. The tick actually configured for these two market series
during March 2026 was not determined here **[open** — checkable via the CLOB
`minimum_tick_size` endpoint going forward**]**. Median quoted spread was
$0.01 on both legs of both markets **[measured]**.

## 5. Fees

**The documented schedule governs** (operator directive 2026-08-05: the
`fee_usdc` column in our Dune fill exports is *not* the Polymarket fee and
must not be read as one — it is a query artifact whose semantics are
unresolved; its statistics are excluded from this characterisation).

Documented schedule **[documented: docs.polymarket.com/trading/fees,
changelog]**:

- **Makers are never charged fees. Only takers pay.**
- Taker fee = `C × feeRate × p × (1 − p)` (C = shares, p = price) — maximal
  at p = 0.5, vanishing toward the extremes.
- The crypto up/down series was the **first** to carry taker fees: enabled on
  15-minute markets 2026-01-05 and on 5-minute markets at their 2026-02-12
  launch, "peaking at 1.56% at 50% probability" (implying feeRate 0.0625).
  The current published crypto feeRate is **0.07** (peak 1.75%); no changelog
  entry documents the raise **[documented/partial]**.
- **Our data window (March 2026) therefore had taker fees live** at the
  launch-era curve, and makers at zero, with a maker-rebates program.

For market-making economics the sign is favourable by construction: the
venue prices *taking* liquidity and pays *making* — but the taker fee also
taxes the aggressive side of any hedging or inventory-unwind a maker does.

## 6. Who trades here (wallet-relative sample)

Our fills show only accounts that traded **against the target wallet** —
a biased but large sample (566,195 m15 fills, $9.85M) **[measured]**:

- **18,059 distinct counterparties** in m15 (21,373 in m5) over three weeks.
- **Heavily two-tiered**: the single largest counterparty carries **30.3%**
  of counterparty volume, the top 50 carry ~60% — while 13,073 accounts
  (72%) appear fewer than 10 times. A handful of heavy accounts atop a long
  occasional tail; consistent with Harris's ch. 8 population of a few
  professionals amid many small speculators (that reading is a hypothesis —
  addresses are pseudonymous **[open]**).
- **Liquidity provision by others is real and dispersed**: 7,806
  counterparties acted as *maker* against our wallet (≈$3.1M of volume), and
  the largest single maker held only **9.0%** of that maker volume. Resting
  liquidity is not one bot.

## 7. Is market making even possible here?

Three layers, kept separate:

1. **Structurally: yes.** A CLOB with resting limit orders, post-only
   support, no designated dealer, open access, and a maker role in every
   fill **[documented + measured]**.
2. **In practice: yes, it is practiced.** Thousands of counterparties rest
   orders (§6) **[measured, wallet-relative]**; the target wallet itself
   operated maker-heavy (62% of its m15 fills as maker) at scale, and its
   per-window economics — from the audited ledgers, not fills — netted
   **+$79,163 over 478 m15 windows** (287 positive) **[measured]**. Caveat:
   that is the wallet's *total* economics; nothing here attributes it to
   spread capture vs directional trading.
3. **Economically, for us: not established.** The favourable pieces: makers
   pay no fees and earn rebates **[documented]**; spreads sit at $0.01 on a
   tight-parity book **[measured]**. The unpriced risks: these are whipsaw
   markets (5–8 true side-changes per window — see the categorisation
   report), so inventory risk is structural; adverse selection against
   faster BTC-feed readers is unmeasured (Phase 2's markout study is the
   test); and the terminal-risk problem near expiry is untouched. Harris ch.
   13–14 gives the framework: the spread must pay for adverse selection +
   inventory + processing. Whether $0.01 minus zero fees covers those costs
   *for us* is exactly what the rest of this study exists to find out.

## 8. Harris mapping, in one table

| Harris dimension | These markets | Evidence |
|---|---|---|
| Instrument | Binary contingent claim, $1-collateralized pair, cash-settled | documented + measured parity |
| Market structure | Continuous order-driven CLOB, no designated dealer | documented |
| Matching | Off-chain operator matching, atomic on-chain settlement; priority rule unpublished | documented / open |
| Session | Continuous, 24/7, rolling 5/15-min instruments | measured |
| Orders | Signed limit orders; GTC/GTD; FAK/FOK; post-only; 250 ms taker delay | documented |
| Price increments | Per-market tick from a documented set; books on 0.001 grid, fills ~84% at 0.01 | documented + measured |
| Fees | Taker-only `feeRate·p(1−p)`, makers free + rebates | documented |
| Participants | ~20k counterparties/market in 3 weeks, top-1 ≈ 30% of volume, dispersed maker population | measured (wallet-relative) |
| Transparency | Public book (venue API), public on-chain settlement | documented |

## 9. Honesty box

- Participant facts are **wallet-relative**: only counterparties of one
  wallet, with unknown identities; venue-wide flow is not observed.
- The matching priority rule, the exact March-2026 tick configuration, and
  the automated-resolution claim are **not established** by official
  sources we could retrieve.
- The Dune `fee_usdc` column is excluded per operator attestation; its
  semantics remain an open data-provenance question.
- Venue documentation was read on 2026-08-05; three post-window changes are
  flagged above (pUSD collateral, crypto feeRate 0.0625→0.07, the Aug-7
  TWAP resolution change).
- All of §7's economic reasoning is framework, not evidence; profitability
  of market making here is untested by this note.
