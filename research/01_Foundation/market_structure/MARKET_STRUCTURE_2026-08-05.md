# The BTC up/down markets as an institution — a Harris-style characterisation

> ⚠️ **REVISION 4 UNDER AUDIT (QMS #42–#44 arc)** — the 2026-08-14 March
> fee-schedule amendment is not yet certified; revision 3 (certified
> QMS #40 at `0bd72cb`) remains the controlling text until approval.
> *(This banner comes off in the post-approval commit.)*

*2026-08-05, revision 2 — corrected after the QMS #11 audit (phantom-row
exclusion per the canonical data contract, exact-grid parity arithmetic,
segmented-session framing, fee-field purge, resolution-layer split, and
tightened claims). Revision 3, 2026-08-14: session-continuity amendment —
§3 adds the July 2026 m15 capture continuity measurement (QMS #31
census): complete book-data presence across all 2,363 full-session
windows, with the inter-session gaps and their eight unobserved calendar
slots disclosed; §9's session row and §10 updated to match. Revision 4,
2026-08-14: March fee-schedule amendment — §6 documents the pre-V2
crypto taker-fee schedule from pinned archived captures (QMS #41 design
ruling applied); §9's fees row and §10 updated to match. Structural
characterisation of the Polymarket 5-minute and 15-minute BTC up/down
markets in the taxonomy of Harris, "Trading and Exchanges" (chs. 3–7).
Every claim carries a tag:*

- **[measured]** — computed from our data by this module's scripts
  ([`characterise_market_structure.py`](characterise_market_structure.py),
  [`participants_check.py`](participants_check.py),
  [`session_continuity_from_census.py`](session_continuity_from_census.py);
  outputs in `outputs/`), or, where explicitly noted, by the audited
  measurement-contract artifacts in
  [`../measurement_contract/`](../measurement_contract/) or the certified
  July-2026 m15 categorisation-refresh census (QMS #31) in
  [`../market_categorisation/july2026_m15_refresh/outputs/`](../market_categorisation/july2026_m15_refresh/outputs/);
- **[documented]** — stated by an official Polymarket source, URL given,
  retrieved 2026-08-05; revision 4 adds pinned archived captures
  (committed under [`sources/wayback/`](sources/wayback/), digest-gated
  and parsed by
  [`parse_march_fee_docs.py`](parse_march_fee_docs.py)) as archival
  documented sources for §6;
- **[open]** — neither measured nor found in official sources.

*Data window: 2026-03-02 → 03-22, a segmented ~118 h capture (see §3).
Revision 3 additionally cites the certified July 5–30 2026 m15 capture
census for session continuity (§3 only). Venue documentation reflects its
2026-08-05 state; post-window changes are flagged.*

## 1. The instrument

A binary contingent claim: "will BTC end this window at or above its starting
price?" Each market has an UP and a DOWN token (ERC-1155 conditional tokens,
CTF). Every UP+DOWN pair is **fully collateralized by exactly $1**; pairs can
be *split* (mint $1 → UP+DOWN), *merged* (pair → $1), and winning tokens
*redeem* for $1.00 **[documented:**
docs.polymarket.com/trading/positions/how-positions-work,
concepts/resolution**]**. Collateral in our data window was USDC.e; the pUSD
cutover went to production on 2026-04-28 (announced 2026-04-17) — after our
window **[documented: changelog]**.

Resolution has **two layers, kept distinct**: the *price data source* for
these series is the Chainlink BTC/USD data stream, with "Up" iff the
end-of-window price is **≥** the start price (ties resolve Up) **[documented:
the market pages' own resolution text]**; the *resolution mechanism* in
Polymarket's general documentation is the UMA Optimistic Oracle, including
propose/dispute paths **[documented: concepts/resolution]**. How exactly the
automated price feed and the UMA mechanism interact for this series (whether
outcomes are auto-proposed, and what the dispute path is in practice) is
**[open]** — a press release describes Chainlink Automation, but the docs
carve out no exception for these markets. ⚠️ Possible regime change: the
official docs establish 30 s / 60 s Chainlink TWAP feeds and an RTDS launch
of 2026-08-04 **[documented: market-data/chainlink-twap]**; that these
series' *resolution rule* switches to TWAP, on what date, and with which
window mapping is **[open]** (asserted only in unofficial channels). **If**
such a switch applies, forward data would live under different resolution
rules than our history — a conditional flag for Phase 7, to be re-checked
against the market pages' own resolution text.

## 2. Market type (Harris ch. 5 taxonomy)

A **continuous-auction, order-driven market with a central limit order
book** — "Polymarket uses a Central Limit Order Book (CLOB)", in a
"hybrid-decentralized" design: EIP-712 **signed orders**, matched
**off-chain by an operator**, settled **atomically on-chain** by the CTF
Exchange contract on Polygon **[documented:
docs.polymarket.com/concepts/prices-orderbook, concepts/order-lifecycle,
github.com/Polymarket/ctf-exchange]**. Matching can itself mint: crossing UP
and DOWN offers summing to $1.00 creates a new pair **[documented:
help.polymarket.com "how are prices calculated"]**.

- Order types: limit (GTC / GTD), market (FAK / FOK), and **post-only**
  **[documented: trading/place-orders]**.
- A **250 ms taker-delay window** exists on markets that enable it
  **[documented: concepts/order-lifecycle]**.
- **Priority rule: not officially documented** — price-time priority is
  asserted only by third parties **[open]**.
- No designated dealer exists in the documentation; liquidity provision is
  voluntary, encouraged by a maker-rebates program **[documented:
  programs/maker-rebates]**.

Consistent with our data: every fill carries an `order_hash`, a `tx_hash`,
and a maker/taker role — non-emptiness of these fields was validated over
the full fill population by the measurement-contract audit **[measured:
measurement_contract audit, F9 domain checks]**.

## 3. Trading session

**What the March data can and cannot say.** Our March capture is
**segmented**: 12 distinct UTC dates, ~23% (m5) / ~25% (m15) of the
nominal windows in its span, with a maximum idle gap of ~133 hours
**[measured]**. Within that sample, book activity appears in **all 24 UTC
hour-of-day bins** (hourly shares 1.7%–7.0%) **[measured]** — the venue
trades at every hour of the clock face — but a segmented sample cannot
establish *continuity*. Structurally, new windows open every 5 / 15
minutes and each market lives exactly one window — a continuous-auction
design in an endless series of very short-lived instruments **[documented
structure, measured lifetimes]**.

**Measured continuity — the July 2026 capture (m15; revision 3).** The
certified July categorisation-refresh census (QMS #31;
[`capture_census.json`](../market_categorisation/july2026_m15_refresh/outputs/capture_census.json),
re-derived, reconstructed, and gated by
[`session_continuity_from_census.py`](session_continuity_from_census.py) →
[`outputs/session_continuity_summary.json`](outputs/session_continuity_summary.json))
covers 2026-07-05 21:57 → 2026-07-30 16:15 UTC — a 24.8-day wall span in
7 recorder sessions (two <16 s stubs). The observed session spans cover
**99.56%** of that wall time; the remaining 2.61 h lies in six
**inter-session gaps** (largest 2.28 h) — intervals between the last
relevant captured event of one session and the first of the next (the
census records event bounds, not recorder lifecycle, so these are
unobserved intervals, not measured downtime) **[measured]**. The wall
span contains 2,377 calendar m15 slots: **2,363 lie fully inside one
session, and every one of them had book data** (`missing_window_ts` is
empty); of the remaining 14, six straddle inter-session gaps and carried
data as session-edge diagnostics, while **eight — all inside the single
2.28 h gap — have no capture data at all** **[measured: certified census
+ slot reconstruction]**. (The census's eight session-edge windows are
those six gap-straddlers plus the two outer capture-boundary windows;
all eight carried data, and the script reconciles them element-by-element
against an independently reconstructed edge set.) **Measured continuity
is therefore established for the union of the observed session spans** —
within observed capture, no expected 15-minute slot is missing — and NOT
for the full 24.8-day wall span: the eight unobserved slots are exactly
the difference. The *institutional* half remains **[open]**: the venue's
docs still publish no trading-hours or continuity commitment, so a
scheduled-halt policy can be neither confirmed nor ruled out from
documentation.

## 4. Price increments

Tick size is a **per-market parameter** from {0.1, 0.01, 0.005, 0.0025,
0.001, 0.0001}; the CLOB rejects non-conforming prices; read the active
value from the market **[documented: market-data/market-details]**. Measured:
every book price in the window sits on the 0.001 grid **[measured:
measurement_contract audit §4]**; on the phantom-excluded analytical fill
population, **77.0% (m15) / 75.7% (m5)** of the wallet's fills execute at
exact 0.01-grid prices, the rest mostly at finer exact ratios (plausibly
partial-execution arithmetic — unresolved) **[measured]** (the raw export,
phantoms included, shows ~84% — retained in the outputs only as export
composition, not execution evidence). The tick actually
configured for these series in March 2026 was not determined **[open**;
checkable via the CLOB `minimum_tick_size` endpoint**]**. Median quoted
spread: $0.01 on both legs of both markets **[measured]**.

## 5. The two-leg pair: quote-centre complementarity

On snapshots where both legs quote a valid two-sided book:
`UP mid + DOWN mid − 1` has median exactly 0, mean absolute deviation
0.00065 (m15) / 0.00136 (m5), and lies within 0.001 in **93.9% / 89.7%** and
within 0.01 in **98.9% / 97.5%** of snapshots (exact grid arithmetic)
**[measured]**. This is **quote-centre complementarity, not arbitrage
evidence**: the *executable* pair sums straddle $1 — median cost to buy both
legs at the ask is **$1.01**, median proceeds selling both at the bid
**$0.99** (both markets) **[measured]** — so no top-of-book free lunch is
implied, and demonstrating mint/merge arbitrage would require depth, fees,
and execution analysis not attempted here.

## 6. Fees

Per the operator attestation (2026-08-05), the `fee_usdc` column in our
Dune fill exports is **not** the Polymarket fee; it is excluded from this
characterisation entirely and its semantics remain an open data-provenance
question **[open]**.

What live official sources establish **[documented: trading/fees,
changelog, read 2026-08-05]**:

- **Current** schedule: makers are never charged; takers pay
  `C × feeRate × p × (1−p)`, crypto feeRate 0.07 (peak 1.75% at p = 0.5);
  maker-rebates program live.
- **History**: taker fees were enabled on 15-minute crypto markets
  2026-01-05 and on 5-minute markets at their 2026-02-12 launch, "peaking at
  1.56% at 50% probability" — so fees **were live during our March window**.

**The March 2026 documented taker-fee schedule (revision 4; pinned
archived sources).** Archived official documentation captured on
March 5 and March 11, 2026 — inside the data window — states the pre-V2
crypto taker-fee schedule **[documented: Wayback captures of
docs.polymarket.com/trading/fees, digest-gated committed payloads in
[`sources/wayback/`](sources/wayback/), parsed by
[`parse_march_fee_docs.py`](parse_march_fee_docs.py) →
[`outputs/march_fee_schedule.json`](outputs/march_fee_schedule.json)]**:

- Fee amount (calculated in USDC):
  `fee = C × p × feeRate × (p × (1 − p))^exponent`, crypto
  `feeRate = 0.25`, `exponent = 2` — equivalently `C·p·0.25·[p(1−p)]²`
  where C = shares and p = price.
- Effective rate versus trade value `C·p`: `0.25·[p(1−p)]²` — exact peak
  **1.5625%** at p = 0.5 (the archived page displays 1.56%), symmetric,
  falling fast toward the extremes (displayed 0.20% at p = 0.10).
- Taker-only, funding the maker-rebate program; 20% is the documented
  maker-rebate *parameter*, not a verified per-trade maker receipt.
- The pages state fees are collected in shares on buy orders and in
  USDC on sell orders (the formula itself outputs USDC).
- The pages also state a precision rule — "Fees are rounded to 4 decimal
  places. The smallest fee charged is 0.0001 USDC" — so very small trades
  near the extremes may incur no fee at all.
- The pages' own 21-row crypto fee table reproduces from the formula
  under that stated 4-decimal rounding rule, at every cell's displayed
  precision (exact-Decimal script gate); the peak values are derived and
  reconciled three ways (formula, table maximum, and the page's own
  maximum statement); and the independently parsed Mar 5 and Mar 11
  schedules are exactly equal.
- Bracketing pins: the archived changelog (Mar 11 capture) carries the
  Jan 5, 2026 activation entry — taker fees "Enabled on 15-minute
  crypto markets", peaking at 1.56% at 50% probability, matching this
  schedule's displayed peak — and the Apr 14 capture carries the
  Mar 30, 2026 "Fee Structure V2" entry. The Apr 1 fee-page capture
  shows the changed post-V2 regime (`fee = C × feeRate × p × (1 − p)`,
  crypto taker feeRate 0.072, "Makers are never charged fees"),
  extracted as a normalized schedule projection in the outputs.

**Boundary of the claim.** Direct fee-page captures exist only on Mar 5
and Mar 11: the Mar 2–5 and Mar 11–22 shoulders of the window carry no
snapshot, and the documented-regime inference for the full Mar 2–22
window rests on the Jan 5 activation entry and the Mar 30 V2 entry
bracketing any change. This establishes the **documented taker-fee
schedule** only — not per-market applicability (deployment time or
`feesEnabled` state of individual March markets was not verified) and
not actual engine charges; no [measured] fee evidence exists in this
study **[open]**.

Directionally, the venue prices *taking* and pays *making* — favourable to
market making by design.

## 7. Who trades here (wallet-relative, phantom-excluded)

Population discipline first: per the canonical data contract, the wallet's
`role=TAKER` SELL rows are a ~3× tape artifact, **not** venue events —
197,258 rows (34.8%) in m15 and 94,058 (31.5%) in m5 are excluded. The
analytical population is every BUY plus MAKER SELLs: **368,937 m15 rows
($7.07M)** / 204,594 m5 ($2.74M) **[measured]**.

- **The wallet was almost purely a maker**: 95.0% (m15) / 95.7% (m5) of its
  analytical rows have it on the maker side **[measured]**.
- **15,574 distinct counterparty addresses** in m15 (19,686 in m5) over
  three weeks; extremely top-heavy — the largest address carries **42.3%**
  of counterparty volume, the top 50 carry 68.7%, while 11,985 addresses
  appear fewer than ten times **[measured]**. Addresses are pseudonymous:
  concentration is across *addresses*, not proven identities.
- **Other liquidity providers are visible but through a keyhole**: when the
  wallet took (only ~5% of its analytical rows), the counterparty was by
  definition a maker — 1,851 distinct maker-acting addresses ($310k, 4.4%
  of analytical volume), the largest holding 14.3% of that maker volume
  **[measured]**. The small volume is partly a *viewing-angle artifact*: we
  observe others' making only in the rare moments our wallet took. The
  bounded conclusion: within the wallet-taker subset (18,528 m15 rows),
  1,851 distinct addresses supplied resting orders totalling $310k — that
  is all this data establishes about *others'* liquidity provision. The
  wallet's $7M of maker volume evidences counterparty **taker demand** for
  its quotes, not other addresses' resting liquidity; neither continuity
  nor scale of other-address making was measured.

Harris's ch. 8 population reading (a few professionals over a long retail
tail) fits these shapes but remains a hypothesis **[open]**.

## 8. Is market making even possible here?

1. **Structurally: yes.** CLOB, resting limit orders, post-only, maker
   role, no designated dealer, open access **[documented + measured]**.
2. **Practiced: yes — by our study wallet at scale.** It ran ~95% maker
   across $7M+ of analytical volume, and its per-window economics — from
   audited ledgers, not fills — netted **+$79,163.09 over 478 m15 windows**
   (287 positive) **[measured: measurement_contract derivations]**; nothing
   here attributes that PnL to spread capture vs direction. Making by
   *other* addresses is directly visible only through the keyhole of §7 —
   real, dispersed across 1,851 addresses, small in observed volume.
3. **Economically, for us: not established.** Favourable: taker-pays fee
   design with maker rebates **[documented]**; $0.01 spreads on a
   tight-complementarity book **[measured]**. Unpriced: adverse selection
   against faster BTC-feed readers (Phase-2 markouts), inventory risk in
   markets that change sides 5–8 times per window (categorisation module),
   terminal risk at expiry, and fee costs whose engine-applied charges and
   per-market applicability remain unverified (the March schedule itself
   is documented — §6). Harris chs. 13–14
   frame exactly this: the spread must pay for adverse selection +
   inventory + processing. Whether it does *here* is the study's central
   open question.

## 9. Harris mapping, in one table

| Harris dimension | These markets | Evidence |
|---|---|---|
| Instrument | Binary contingent claim, $1-collateralized CTF pair, cash-settled | documented + measured complementarity |
| Market structure | Continuous-auction order-driven CLOB, no designated dealer | documented |
| Matching | Off-chain operator matching, atomic on-chain settlement; priority rule unpublished | documented / open |
| Session | All 24 UTC hour bins active (March); July m15 capture: all 2,363 full-session windows have book data, 8 calendar slots in one 2.28 h inter-session gap unobserved; no documented trading-hours commitment | measured / open |
| Orders | Signed limit orders; GTC/GTD; FAK/FOK; post-only; 250 ms taker delay | documented |
| Price increments | Per-market tick from a documented set; books on 0.001 grid, analytical fills ~77% at 0.01 | documented + measured |
| Fees | Taker-only, maker-free with rebates; March documented schedule pinned: `C·p·0.25·[p(1−p)]²`, exact peak 1.5625% (current `0.07·p(1−p)`); engine-applied charges unverified | documented / open |
| Participants | 15,574 counterparty addresses (m15), top-1 ≈ 42% of volume; 1,851 maker-acting addresses seen through a ~5% keyhole | measured (wallet-relative) |
| Transparency | Public book (venue API), public on-chain settlement | documented |

## 10. Honesty box

- Participant facts are **wallet-relative and phantom-excluded**; addresses
  are not identities; the counterparty-maker view covers only the ~5% of
  analytical rows where our wallet took.
- The matching priority rule, March tick configuration, engine-applied
  fees (any era), automated-resolution workflow, and a documented
  trading-hours/continuity commitment are **[open]**. July continuity is
  measured for the union of the observed session spans only (99.56% of
  the 24.8-day wall time), not a venue guarantee: eight calendar slots
  inside one 2.28 h inter-session gap are unobserved, and the census
  records event bounds, not recorder lifecycle.
- The March fee schedule is [documented] from pinned archived captures
  (Mar 5 + Mar 11 fee pages; Jan 5 and Mar 30 changelog pins; the Apr 1
  post-V2 page as bracket). No capture covers the Mar 2–5 and Mar 11–22
  shoulders; documented ≠ applied — no fills, contract events, or
  `fee_usdc` were read for this amendment.
- Quote-centre complementarity is not an arbitrage demonstration (§5).
- Four [measured] claim families rest on named artifacts outside this
  module's two characterisation scripts: the 0.001 book grid (audit §4),
  fill identifier non-emptiness (F9 domain checks), the ledger PnL figures
  (audit §7/§8 derivations), and the July session-continuity numbers (the
  certified July-refresh capture census, QMS #31 — re-derived and gated by
  this module's own `session_continuity_from_census.py`).
- Venue documentation read 2026-08-05; post-window changes flagged (pUSD
  2026-04-28, crypto feeRate now 0.07; a TWAP resolution switch for these
  series is reported but unconfirmed in official docs — [open]).
- §8's economics is framework, not evidence; nothing here shows market
  making is profitable for us.
