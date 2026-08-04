# How the BTC up/down markets actually behave — a first categorisation

*2026-08-04 · the study's first ground-up analysis. Everything in this note
was computed by [`categorise_markets.py`](categorise_markets.py) from one
input file (the recorded event tape). No prior conclusion, label, or derived
statistic was imported. Rerun it yourself:*

```
python categorise_markets.py --root <POLYBOT_ROOT>
```

## 1. The markets, in one paragraph

Polymarket runs binary contracts on "will BTC be up or down at the end of
this window" — a new market every 5 minutes (`m5`) and every 15 minutes
(`m15`). A share of the winning side pays $1, the loser pays 0, so the price
of the UP share (between 0 and 1) reads directly as *the market's probability
that BTC ends up*. Harris's early chapters are about who shows up to trade
and why (ch. 2, 8): here the natural population is speculators with BTC
views, hedgers are rare, and — because the contract expires in minutes — the
"informed trader" of ch. 10 is mostly someone reacting to the live BTC price
faster than the rest of the book.

## 2. What the data is, re-derived

- **1,320 m5 windows and 478 m15 windows** (March 2–22, 2026). Ten m15
  windows have no book data at all and appear nowhere below; two more per
  market have too few snapshots to classify (`THIN_DATA`).
- After keeping one book snapshot per second and cutting rows recorded after
  a window had already resolved (23,028 of them — up to ~30 s late), we get
  **722,316 usable snapshots**. A pleasant check: this pandas pipeline was
  written independently of the earlier audit code and reproduced its counts
  exactly.
- The book updates about **once per second** (median ≈ 59 updates/min in
  both markets) and covers ~95–98% of each window's lifetime (median).
- **Median quoted spread: $0.01 — ten times the 0.001 price grid.** The
  spread is set by competition, not pinned at the minimum increment. Keep
  this in mind for Harris ch. 13–14: someone is *choosing* that width.

## 3. A five-way window taxonomy

Each window gets exactly one label; the first matching rule wins. All
thresholds are declared at the top of the script.

| label | rule (plain language) |
|---|---|
| `THIN_DATA` | fewer than 30 usable snapshots — unclassifiable |
| `WHIPSAW` | the probability crossed 50/50 at least 4 times |
| `CONTESTED` | ≥ half the window's time spent in the 0.40–0.60 band |
| `EARLY_DECIDED` | reached ≥ 0.80 (or ≤ 0.20) in the first half and never came back to the middle |
| `LATE_DECIDED` | everything else — decided in the second half, or never firmly |

**Result:**

| | m5 (1,320) | m15 (468) |
|---|---:|---:|
| WHIPSAW | **57.7%** | **65.6%** |
| EARLY_DECIDED | 24.5% | 24.1% |
| LATE_DECIDED | 17.0% | 9.4% |
| CONTESTED | 0.6% | 0.4% |
| THIN_DATA | 0.2% | 0.4% |

Three things worth internalising:

1. **These are whipsaw markets.** The modal window flips across 50/50 at
   least four times — on average ~6 crossings in five minutes (m5) and ~9 in
   fifteen (m15). The probability is not a slow drift toward an answer; it
   chases the live BTC price back and forth across the strike.
2. **Almost nothing stays contested.** Only ~0.5% of windows *park* near
   50/50. BTC essentially never sits exactly at the window's start price, so
   the market is nearly always leaning one way — it just changes its lean
   constantly.
3. **m15 whipsaws more than m5** (66% vs 58%, ~9 vs ~6 crossings) for the
   simple reason that a longer window gives BTC more chances to recross its
   start price.

## 4. When do these markets decide?

`decision_frac` = the point in the window (0 = open, 1 = close) after which
the probability reached the 0.80/0.20 zone and never returned to the middle.

- Median decision point: **68% of the way through** an m5 window, **63%**
  through an m15 window. The typical market spends two-thirds of its life
  genuinely in play.
- **Higher BTC volatility ⇒ earlier decisions.** EARLY_DECIDED counts rise
  across our re-derived volatility terciles (m5: 91 → 100 → 132 from calm to
  wild; m15: 32 → 39 → 42) while LATE_DECIDED falls (95 → 76 → 54; 21 → 10 →
  13). Intuition: a big BTC move puts distance between price and strike, and
  the contract is decided early. WHIPSAW is roughly flat across terciles —
  chop is the default state at every volatility level.

Averaged over all windows, the probability spends ~26–29% of its time in the
0.40–0.60 band and distributes the rest roughly symmetrically — consistent
with a market that is usually leaning but rarely certain until late.

## 5. Does our answer match the recorded outcome?

As a cross-check (not an input), we called the winner ourselves from the
final valid mid (> 0.5 ⇒ UP) and compared it with the tape's recorded winner
label: **98.1% agreement in both markets** (25 m5 + 9 m15 disagreements).
The disagreements cluster where you'd expect — windows whose final observed
mid sat near 0.5 or whose book data ends early. They're listed in the output
CSVs (`winner_agrees == False`) and are worth a look as their own follow-up:
*the market was still wrong (or blind) at the last observable second in ~2%
of windows.*

## 6. What this sets up — read Harris 13–14 with these numbers in mind

You've read through ch. 10; the next first-pass chapters are **13 (Dealers)
and 14 (Bid/Ask Spreads)**. This categorisation gives you live questions to
carry into them:

- Harris says a dealer's spread compensates for **adverse selection** (ch.
  13/14) — being picked off by better-informed traders. In a whipsaw market
  where the "information" is the public BTC price, who is picking off whom?
  Why is the spread $0.01 and not $0.001 or $0.05?
- Harris's **inventory risk** story: a dealer leaning UP in a window that
  whipsaws 6–9 times gets repeatedly caught on the wrong side. Does that
  explain wide spreads better than adverse selection here?
- `EARLY_DECIDED` windows near 0.9 probability are Harris's "one-sided
  markets": what should a dealer quote when there's almost nothing left to
  win? (This is the terminal-risk theme that returns in Phase 5.)

**Natural next analysis:** the spread & depth study — how the $0.01 spread
and the m15 depth ladders behave across our categories, time-to-resolution,
and volatility terciles. That is the direct empirical companion to ch. 13–14.

## 7. Honesty box

- One-second snapshots: everything between updates is invisible; all
  statements are snapshot-based.
- Probability = mid of the UP leg only; the DOWN leg exists and should agree
  (a consistency check worth adding).
- The five thresholds (4 crossings, 0.80 terminal band, 50% shares, etc.)
  are reasonable choices, not laws; the script makes them easy to vary.
- This data has been analysed many times before in this repository (by the
  v10 effort). We re-derive rather than trust, but *hypotheses* formed on
  this data still need untouched forward data before they count as evidence
  — the plan's Phase 7 rule.
