# How the BTC up/down markets actually behave — a first categorisation

> Superseded as the controlling synthesis by
> [MARKET_CATEGORISATION_M15_2026-08-09.md](MARKET_CATEGORISATION_M15_2026-08-09.md).
> Retained as a historical report (including the m5 results); its original
> certified blob is preserved at commit `59adaa1` (QMS #10).

*2026-08-04, revision 2 — corrected after the QMS #8 audit (tie-safe crossing
counting, explicit probability partition, final-snapshot carry, usable-snapshot
gating, and tightened claims). Everything here was computed by
[`categorise_markets.py`](categorise_markets.py) from one input file (the
recorded event tape). No prior conclusion or label is imported; the tape's
`winner` column appears only as a label-consistency check. Rerun it:*

```
python categorise_markets.py --root <POLYBOT_ROOT>
```

## 1. The markets, in one paragraph

Polymarket runs binary contracts on "will BTC be up or down at the end of this
window" — a new market every 5 minutes (`m5`) and every 15 minutes (`m15`). A
share of the winning side pays $1, the loser 0, so the price of the UP share
reads directly as *the market's probability that BTC ends up*. Framing
hypotheses from Harris (ch. 2, 8, 10), **not measured here**: the trading
population is presumably speculators with BTC views; hedging demand should be
rare at these horizons; and the closest thing to an "informed trader" is
plausibly whoever reacts to the public BTC price fastest. The analyses that
could test these come later (fill-level work).

## 2. What the data is, re-derived

- **1,320 m5 windows and 478 m15 windows** (March 2–22, 2026). Ten m15
  windows have no book data and appear nowhere below; 3 m5 + 2 m15 more have
  fewer than 30 usable snapshots (`THIN_DATA`).
- One snapshot per second, bounded to each window's own lifetime: **722,316
  snapshots** (23,028 rows recorded after resolution were dropped). This
  pandas pipeline was written independently of the earlier audit code and
  reproduced its counts exactly.
- The book updates about **once per second** (median ≈ 59 updates/min, both
  markets), covers ~95–98% of the window's lifetime (median), and provides a
  valid two-sided UP book for a median **90% (m5) / 92% (m15) of the nominal
  window** — the denominator for every "time share" below.
- **Median quoted spread: $0.01 — ten times the 0.001 price grid.** Why it is
  ten ticks rather than one is a question this note *raises* for Harris
  ch. 13–14; the spread/depth study will address it.

## 3. A five-way window taxonomy

Each window gets exactly one label; the first matching rule wins. All
thresholds are declared at the top of the script. A "crossing" is a **true
side change** of 0.5 — touching 0.5 and returning to the same side does not
count (907 m5 and 382 m15 observations sit exactly at 0.5, so this matters).

| label | rule (plain language) |
|---|---|
| `THIN_DATA` | fewer than 30 *usable* (two-sided) snapshots |
| `WHIPSAW` | the probability changed sides at least 4 times |
| `CONTESTED` | ≥ half of valid state time in 0.40–0.60, and not already THIN/WHIPSAW |
| `EARLY_DECIDED` | reached ≥ 0.80 (or ≤ 0.20) in the first half and was never again observed in 0.40–0.60 |
| `LATE_DECIDED` | everything else |

**Result:**

| | m5 (1,320) | m15 (468) |
|---|---:|---:|
| WHIPSAW | **53.1%** (701) | **63.5%** (297) |
| EARLY_DECIDED | 26.4% (349) | 25.4% (119) |
| LATE_DECIDED | 19.8% (261) | 10.3% (48) |
| CONTESTED | 0.5% (6) | 0.4% (2) |
| THIN_DATA | 0.2% (3) | 0.4% (2) |

Two facts to hold together — they sound contradictory and are not:

1. **These are side-changing markets.** The modal window changes sides at
   least 4 times: mean 5.1 true crossings per m5 window, 8.1 per m15 window.
2. **A meaningful minority is also middle-heavy.** Ignoring label precedence,
   **190 m5 windows (14%) and 39 m15 (8%)** spent at least half their valid
   time in the 0.40–0.60 band. Their decomposition: 183 / 36 are claimed by
   WHIPSAW first, 6 / 2 are labelled CONTESTED, and 1 / 1 fell to THIN_DATA —
   so **7 m5 and 3 m15** middle-heavy windows did not whipsaw. "Contested" in
   these markets means *churning around 50/50*, not *parked at 50/50*.

m15 windows cross sides more than m5 (8.1 vs 5.1 on average). A candidate
explanation is simply that a longer window gives BTC more opportunities to
recross its start price — but this analysis does not test whether duration
explains the m15–m5 difference (see the honesty box).

## 4. When do these markets decide?

`decision_frac` = the point in the window (0 = open, 1 = close) after which
the probability reached the 0.80/0.20 zone and was **never again observed** in
the middle band. Such a point exists in **1,267 of 1,320** m5 windows and
**452 of 468** m15 windows; the medians below are over those windows only.

- Median terminal-decision point, under the stated observed-path rule:
  **0.677** of the window (m5), **0.626** (m15). Note what this measures: the
  first terminal observation after the last observed middle-band state — it
  does not establish that the market was continuously competitive before
  that point.
- **Higher BTC volatility is associated with earlier decisions** (descriptive
  association, not a causal claim): EARLY_DECIDED counts rise across our
  re-derived volatility terciles (m5: 95 → 109 → 145; m15: 32 → 42 → 45)
  while LATE_DECIDED falls (104 → 90 → 66; 22 → 13 → 13). WHIPSAW is roughly
  flat across terciles.

Averaged over windows, the probability spends ~26–29% of valid state time in
the 0.40–0.60 band, with the remainder spread roughly symmetrically across
the outer bands.

## 5. Label-consistency check

We called the final side ourselves (last valid mid vs 0.5) and compared it
with the tape's recorded `winner` label: **98.1% agreement** in both markets
(25 m5 + 9 m15 disagreements). This is a *consistency diagnostic between two
labels*, not an accuracy claim about either: saying "the market was wrong" in
those windows would require independently deriving winners from the
authoritative CTF/redemption data, which we have not done (follow-up
candidate). A first look shows near-tie finishes or thin coverage explain
only about half the disagreements (12/25 and 5/9 under
`|final_mid − 0.5| ≤ 0.10` or coverage < 0.9) — the rest are unexplained and
listed in the CSVs (`winner_agrees == False`).

## 6. What this sets up — read Harris 13–14 with these numbers in mind

Questions (not findings) to carry into the Dealers and Bid/Ask Spreads
chapters:

- The spread sits at $0.01, ten times the grid. Harris ch. 13–14 offers three
  candidate components — adverse selection, inventory risk, order-processing
  cost. Which fits a market whose "information" is a public BTC feed?
- A dealer holding inventory through a window that changes sides 5–8 times is
  repeatedly wrong-footed. Does inventory risk, rather than adverse
  selection, dominate the spread here?
- In EARLY_DECIDED windows near 0.9, what should a dealer quote when there is
  almost nothing left to earn on the favourite? (Terminal-risk theme,
  returns in Phase 5.)

**Natural next analysis:** the spread & depth study — how the spread and the
m15 depth ladders behave across these categories, time-to-resolution, and
volatility terciles.

## 7. Honesty box

- One-second snapshots: everything between updates is invisible; all
  statements are snapshot-based.
- Probability = mid of the UP leg only; DOWN-leg consistency is untested
  here (worth adding).
- Time shares are shares of *valid state time* (~90% of the window, median),
  not of the full window; the per-window denominators are in the CSVs.
- The five thresholds (4 crossings, 0.80 terminal, 50% shares, 30 snapshots,
  60 s carry cap) are declared choices, easy to vary in the script.
- Section 1's population statements, section 3's duration interpretation of
  the m15–m5 crossing difference, and section 6's spread mechanisms are
  Harris-motivated hypotheses, not results of this analysis.
- This data was analysed many times by the earlier v10 effort. We re-derive
  rather than trust — and hypotheses formed on this data still need untouched
  forward data before they count as evidence (the plan's Phase 7 rule).
