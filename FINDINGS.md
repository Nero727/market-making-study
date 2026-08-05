# Findings — the study in one document

*One readable page for humans: everything this study has established so far,
organised to match the reading programme. Each section names the reading it
pairs with, states what we now know, and links the module that proved it.
Updated as modules complete; module status is marked honestly:*
**✅ audited & published** *(Sol-approved, on GitHub) ·* **🔎 under audit** *·*
**🗓 planned**.

*Last updated: 2026-08-05.*

---

## How the folders map to the papers

| Reading (plan phase) | Research module | Status |
|---|---|---|
| Harris chs. 1–10 — markets, orders, "good markets", informed traders | [`research/02_market_categorisation/`](research/02_market_categorisation/) — how the windows behave | ✅ |
| Harris chs. 3–7 — the trading *institution* | [`research/03_market_structure/`](research/03_market_structure/) — what kind of market this is | 🔎 |
| Harris chs. 13–14 — dealers and spreads *(reading next)* | spread & depth study | 🗓 |
| Glosten–Milgrom (1985) — adverse selection | post-fill markout study | 🗓 |
| Kyle (1985) — price impact | impact study (with explicit flow limits) | 🗓 |
| Ho–Stoll (1981), Avellaneda–Stoikov (2008), Guéant et al. | inventory-aware quoting ladder | 🗓 |
| Cont et al. (2014), Huang et al. (2015) — OFI, queues | snapshot-OFI + queue/fill models | 🗓 |
| Feil–Nendel (2026), Bartlett–O'Hara — prediction markets | binary-settlement extension | 🗓 |

*(`research/01_market_factsheet/` holds the frozen measurement contract from
the earlier spec arc — infrastructure, not findings.)*

The working rules behind every module: v10 data files may serve as raw
inputs, but **every result is re-derived by our own readable code**; nothing
is published before an adversarial Sol audit returns APPROVE; and historical
results are hypotheses and calibrations — **evidence only ever comes from
untouched forward data**.

---

## The object of study

Polymarket runs a binary market on "will BTC end this window at or above its
start price?" — a fresh market every 5 minutes (`m5`) and 15 minutes (`m15`).
The UP share's price *is* the market's probability. Our historical window:
**March 2–22, 2026** — 1,320 m5 and 478 m15 windows, ~722k usable book
snapshots, and 865k recorded fills of one very active wallet.

---

## Part I — What kind of market is this? *(Harris chs. 3–7 · 🔎 under audit)*

**A continuous, order-driven CLOB with no designated dealer.** The venue's
own docs confirm it: a "hybrid-decentralized" central limit order book —
orders are signed messages, matched off-chain by an operator, settled
atomically on-chain against fully-collateralized $1 token pairs. Limit
(GTC/GTD), market (FAK/FOK), and post-only orders exist; a 250 ms
taker-delay window is documented; the priority rule, notably, is **not**
officially published anywhere we could find.

**Trading never stops.** The docs don't state hours; our data does — book
activity in all 24 UTC hours, hour shares between 1.7% and 7.0%.

**The $1 pair really holds.** `UP mid + DOWN mid − 1`: median exactly 0,
within one 0.001 grid step in 94% of m15 snapshots. Mint/merge arbitrage
keeps the two legs glued — a textbook "law of one price" result.

**Prices move on a 0.001 grid, but fills happen at cents.** ~84% of fills
execute at exact $0.01 prices; median quoted spread is $0.01 on both legs of
both markets — ten grid steps, not one.

**Fees favour the maker by design.** Documented schedule: makers pay
nothing (and earn rebates); takers pay `feeRate × p × (1−p)` — and the BTC
up/down series was the *first* to carry fees (Jan/Feb 2026), so they were
live in our data window. (The `fee_usdc` column in our fill exports is not
the venue fee — operator-attested — and is excluded from all economics.)

**Who trades here** (visible only as counterparties of our one wallet):
18,059 distinct accounts in m15 over three weeks — but the single largest
carries **30%** of the volume and the top 50 carry 60%, while 13,073
accounts appear fewer than ten times. A two-tier population: a handful of
heavyweights over a long occasional tail. On the liquidity side, **7,806
different accounts rested orders** against our wallet, the largest holding
only 9% of that maker volume — liquidity provision is real and dispersed.

**Is market making possible?** Structurally yes (CLOB, post-only, maker
role). In practice yes — thousands do it, and our study wallet ran 62% maker
with audited economics of **+$79,163 over 478 m15 windows** (though nothing
yet attributes that PnL to *making* specifically). Economically for us:
**not established** — maker-free fees and a $0.01 spread are the income
side; the cost side (adverse selection, inventory risk in whipsawing
markets, terminal risk at expiry) is exactly what Harris 13–14 frames and
the Phase-2 markout study will measure.

**One live warning:** resolution switches from last-price to TWAP on
**2026-08-07** (30 s / 60 s windows). Any forward data we collect lives
under different rules than the history we study.

## Part II — How do these markets behave? *(Harris chs. 1–10 · ✅ audited & published)*

Every window classified by explicit, declared rules (all thresholds at the
top of the script):

| category | meaning | m5 | m15 |
|---|---|---:|---:|
| WHIPSAW | changed sides (crossed 0.5) ≥ 4 times | **53.1%** | **63.5%** |
| EARLY_DECIDED | hit 0.80/0.20 in the first half, never returned to the middle | 26.4% | 25.4% |
| LATE_DECIDED | decided late or never firmly | 19.8% | 10.3% |
| CONTESTED | middle-heavy without whipsawing | 0.5% | 0.4% |
| THIN_DATA | too few usable snapshots | 0.2% | 0.4% |

What that means:

- **These are churning markets.** The modal window truly changes sides 5
  (m5) to 8 (m15) times. Almost no window *parks* at 50/50 — but 14% (m5) /
  8% (m15) spend half their time near it *while* flipping: contested here
  means churn, not stalemate.
- **Decisions come late**: the median terminal-decision point sits at ~⅔ of
  the window (0.68 / 0.63, over the 1,267 / 452 windows where one exists).
- **Volatility is associated with earlier decisions**: early-decided windows
  rise monotonically across our BTC-vol terciles (95→109→145 in m5) while
  late-decided fall — a big BTC move separates price from strike and ends
  the contest.
- The book updates ~once per second and both legs quote two-sided ~92% of
  the time; our final-mid-implied winner agrees with the recorded label in
  98.1% of windows (the disagreements are flagged, about half unexplained —
  an open follow-up).

*Why it matters for what comes next:* a dealer in this market gets
wrong-footed 5–8 times per window. Whether the $0.01 spread pays for that
inventory risk plus adverse selection is the central open question of the
study.

## Part III — Open questions, mapped to upcoming reading

| Question | Where it goes |
|---|---|
| Why $0.01 and not one tick? What does the spread compensate? | Harris 13–14 → spread & depth study 🗓 |
| Are fills against our wallet "informed"? How toxic is flow near BTC moves? | Glosten–Milgrom → markout study 🗓 |
| Does wallet flow move prices? (venue-wide flow is *not* observable) | Kyle → impact study, with honest limits 🗓 |
| How should inventory and time-to-expiry bend quotes in a whipsaw market? | Ho–Stoll / A–S / Guéant 🗓 |
| The unexplained ~half of winner-label disagreements; DOWN-leg book depth; the exact tick configuration; the priority rule | small follow-ups, parked |

---

*Depth on any claim: each module's report carries the full method, honesty
box, and per-claim evidence tags —*
[`MARKET_CATEGORISATION_2026-08-04.md`](research/02_market_categorisation/MARKET_CATEGORISATION_2026-08-04.md),
[`MARKET_STRUCTURE_2026-08-05.md`](research/03_market_structure/MARKET_STRUCTURE_2026-08-05.md).
*Process history (audits, pushes, revisions): [`PROGRESS.md`](PROGRESS.md).*
