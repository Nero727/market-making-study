# The one-cent spread and where the size hides — spread & depth study

> ⚠️ **Interim version, pushed at operator request ahead of the audit
> revision.** The QMS #23 review returned REVISE: the headline numbers
> reproduce, but several conclusions in this version are being corrected
> (contract probability bands, statistics basis, ladder-side accounting,
> and over-claims in §§2–4). A corrected revision follows; see
> [PROGRESS.md](../../../PROGRESS.md) for the finding list.

*2026-08-06 · task 5 in [TASKS.md](../../../TASKS.md), the first
implementation slice of the market factsheet, written alongside Harris
chs. 13–14 (Dealers; Bid/Ask Spreads). Everything computed by
[`spread_depth_study.py`](spread_depth_study.py) on the audited analytical
population, reusing audited definitions (probability partition imported from
the categorisation script; ruled time buckets; vol terciles and window
categories joined from the published per-window tables; ladder validation
per the approved contract's F3 rules). Machine results in `outputs/`.
Rerun:*

```
python spread_depth_study.py --root <POLYBOT_ROOT>
```

## 1. The headline: the spread is a one-cent constant — everywhere

The median quoted spread is **$0.01 in every cut we made**: both markets,
both legs, all five time-to-resolution buckets, all five probability bands,
all three volatility terciles, and all five window categories. Conditions
that should widen a dealer's spread — expiry approaching, a contested price,
wild BTC — do not move the *median* at all.

Where the risk shows up instead is the **tails**, and there the two markets
differ sharply:

| (UP leg) | m15 | m5 |
|---|---:|---:|
| share exactly $0.01 | 84.9% | 73.3% |
| share > $0.02 | 2.0% | 10.4% |
| p75 / p95 | 0.01 / 0.02 | 0.02 / 0.04 |
| mean | 0.0111 | 0.0154 |

The 5-minute market's snapshots sit beyond two cents five times as often as
the 15-minute market's. Per-window median spreads are 0.01 even at the 95th
percentile in both markets. *(A prior claim here that "no window is a
wide-spread window" was refuted in audit — a small number of windows do
carry wider medians; exact counts follow in the corrected revision.)*

## 2. Sub-cent quoting existed — and nobody used it

Spreads of exactly **$0.001** appear in 2.0% of valid m15 snapshots and
0.08% of m5 snapshots. A one-grid-step spread requires prices off the
one-cent grid, so the venue's March configuration **permitted sub-cent
quoting** in both markets — yet quoting finer than a cent was rare to
vanishing. The exact configured tick remains [open], but this bounds it:
$0.01 was a *choice of the market*, not a constraint of the venue. In
Harris's terms: price competition between liquidity suppliers stops at one
cent; below that, competing must happen some other way (time priority,
size, presence).

## 3. Depth: the risk lever these markets actually use

(m15 UP leg only — m5 has no depth data anywhere, and the DOWN-leg ladders
are a follow-up. Ladder hygiene was excellent: 357,770 of 357,870 rows had
both ladders pass the full F3 validation; 100 rows dropped, counted.)

Typical book: median ~180 shares at best bid, ~176 at best ask; ~1,800
shares within one cent of the touch; ~7,900 within five cents.

Two structural patterns, both descriptive associations (no causal claim):

1. **Depth grows toward expiry.** Median size within one cent, by
   time-to-resolution bucket: 1,676 → 1,640 → 1,826 → 2,015 → **2,365**
   (12–15 min out → last 3 min). The naive dealer story — makers pull size
   as settlement risk approaches — is the opposite of what the book shows.
   A consistent reading (hypothesis): most windows are effectively decided
   by late-window (categorisation: median decision at ~⅔), and a decided
   binary is a *low-risk* inventory, so size arrives when uncertainty
   leaves. The thin-book danger zone is the *contested middle* of a
   window's life, not its end.
2. **Depth is U-shaped in probability, with a telling asymmetry.** Median
   within-a-cent depth: ~2,970 (p ≤ 0.20) and ~3,010 (p ≥ 0.80) versus
   ~1,450–1,475 across the whole middle (0.20–0.80). Books are twice as
   deep when the outcome is near-certain as when it is contested. At the
   extremes the *sides* differ: at p ≥ 0.80 the ask is deeper (300 vs 237
   at best) — a queue to sell the near-winner short of $1; mirrored at
   p ≤ 0.20 where the bid is deeper (304 vs 224).

Top-of-book **imbalance** is violently dispersed (quartiles −0.63 / +0.64
around a ~0 median): at any instant the touch is usually heavily one-sided,
even though neither side dominates on average.

## 4. What this says for Harris 13–14

Harris decomposes the spread into adverse-selection, inventory, and
order-processing components — all *price* adjustments. These markets appear
to hold the price dimension fixed at one cent and adjust **quantity**
instead: risk shows up as thinner books and transient widenings, not as a
shifted median spread. For the eventual market-making model that inverts
the usual question — from "what spread should I quote?" (nearly always: one
cent, or don't quote) to "**how much size, and when should I be absent?**"
The thin-contested-middle result also sharpens the inventory problem: the
5–8 side-changes per window from the categorisation study happen precisely
where the book is at its thinnest.

Hypotheses, explicitly untested here: whether the depth patterns reflect
inventory risk or adverse-selection avoidance (the Phase-2 markout study is
the discriminator); whether the deep-extreme queues earn or donate money
(terminal-risk economics, Phase 5).

## 5. Honesty box

- Snapshot-based (~1 s cadence) throughout; moments between snapshots are
  invisible — transient widenings are, if anything, undercounted.
- Depth: m15 UP-leg ladders only; DOWN-leg ladders exist and are unparsed
  (follow-up); sizes are captured-ladder totals, producer completeness not
  established; m5 depth does not exist in any input (documented gap).
- Probability bands for depth use the row's own top-of-book mid; spread
  cuts use each leg's own mid; per-leg valid populations differ slightly.
- Pooled statistics are labeled; the equal-window basis is reported for
  spreads via per-window medians.
- Vol-tercile and category labels come from the audited categorisation
  outputs (our artifact, reused as data).
- The sub-cent inference in §2 bounds what the venue *permitted*; the
  exact March tick configuration remains [open].
- No causality anywhere; §3's readings are hypotheses for later phases.
