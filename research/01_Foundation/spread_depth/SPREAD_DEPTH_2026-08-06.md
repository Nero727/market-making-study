# The one-cent spread and where the size hides — spread & depth study

> ⚠️ **REVISION 5 UNDER AUDIT (QMS #49)** — the sub-cent-by-band
> extension is not yet certified; revision 4 (certified QMS #47 at
> `6ebf29b`) remains the controlling text until approval. *(This banner
> comes off in the post-approval commit.)*

*Revision 5 (2026-08-14) — sub-cent conditional extension (QMS #48
consultation = design approval): §2 gains the off-cent-quote and
$0.001-spread indicators conditioned on the seven contract bands, plus
the reverse conditional, computed by the extended script on the same
certified UP-leg population; no other section changes.*

*Revision 4 (2026-08-14) — m15-only, per operator directive (QMS #45
design ruling): every m5 quantity and cross-market comparison removed;
every retained m15 number is unchanged from the certified revision 3;
§§3–4 untouched. The unchanged script and `outputs/` remain historically
dual-market (m5 derivations present); this report presents m15 only —
preservation provenance in the honesty box.*

*Revision 3 (2026-08-08) — applies the six QMS #24 audit findings
(probability states gated on a valid UP leg with exclusions counted; depth
top-of-book refusals counted before exclusion; both bases and denominators
on every grouped statistic; measured sub-cent phrasing; directional
tail-queue facts only) on top of revision 2's eleven QMS #23 findings
(controlling seven-band probability partition on the UP-leg mid; the
contract's equal-window primary basis with weighted-Hazen quantiles;
exact-Decimal validation; side-independent ladder retention; population
disclosures — an interim version with a known-defect banner was pushed
between revisions at operator request, see PROGRESS.md). Task 5 in
[TASKS.md](../../../TASKS.md), the first
implementation slice of the market factsheet, written alongside Harris
chs. 13–14. All numbers computed by
[`spread_depth_study.py`](spread_depth_study.py); machine results with full
group denominators (`n_windows`, `n_observations` on every grouped
statistic) in `outputs/`. Rerun:*

```
python spread_depth_study.py --root <POLYBOT_ROOT>
```

## 1. The headline: the spread is a one-cent constant — almost everywhere

The median quoted spread is **$0.01 in every cut** of the m15 market:
both legs, all five time-to-resolution buckets, all seven contract
probability bands, all three volatility terciles, all five window
categories — on both the contract's equal-window primary basis and the
pooled basis. Conditions that should widen a dealer's spread do not move
the median.

For m15, the tail statistics are (UP leg, snapshot shares):

| | m15 |
|---|---:|
| share exactly $0.01 | 84.9% |
| share > $0.02 | 2.0% |
| pooled p75 / p95 | 0.01 / 0.02 |
| pooled mean | 0.0111 |

Wide-spread *windows* are rare but they exist (an earlier draft wrongly said
they don't): per-window median spreads exceed $0.01 in **1 UP / 1 DOWN of
468 m15 windows** (maximum window median $0.02); the rest of the widening
is within-window and brief in snapshot terms.

## 2. Sub-cent quoting existed at the margins

Top-of-book quotes off the one-cent grid appear in **4.89%** of m15
leg-valid snapshots (per-leg definition stated in the output; the any-leg
variant is 4.93%). Spreads of exactly $0.001 — requiring
sub-cent-separated quotes — occur in 1.99%. The bounded
inference: **at those observations, sub-cent price levels were displayable
and displayed**, so quoting finer than a cent was possible at least then.
This does not establish one uniform March tick configuration, nor that
$0.01 was always voluntary — the exact configured tick remains [open]. The
measured result, stated plainly: **one cent is the modal and median
spread, while finer prices and finer spreads appear in a minority of
observations** (off-cent quotes: pooled 4.89% / equal-window primary 4.98%
of m15 leg-valid rows). Where competition "stops," and
why, is not established here.

**Where the fine grid lives (revision 5; QMS #48 ruling).** Conditioning
the same UP-leg-valid population on the seven contract bands of the
UP-leg mid: off-cent quotes appear in **32.8%** (p<0.05) and **33.4%**
(p≥0.95) of band snapshots (pooled; equal-window primary 16.0% / 14.1%),
versus **0.07%–1.4%** in every interior band; $0.001 spreads appear in
13.4% / 14.9% at the extremes (primary 7.1% / 6.3%) versus ≤0.19%
elsewhere. The reverse conditional: **93.7% of all off-cent
observations** (pooled; primary 96.0% — equal-weight mean of the
per-window tail share over the 187 windows with at least one such
observation) **and 98.0% of all $0.001-spread observations** (primary
96.9%; 173 windows) **lie in the two extreme bands.** Stated per the
ruling's language: these are **extreme UP-mid price states**, not
established "decided windows" — a snapshot at p<0.05 or p≥0.95 can
reverse later, and no within-window decision status is claimed. Full
per-band counts, both bases, and both denominators are in the output;
the band populations partition the 343,703 UP-valid rows exactly and
reproduce the aggregate shares above (script gates).

## 3. Depth: where the size actually is (m15, UP leg)

Populations, fully disclosed and counted before any exclusion: the depth
source holds **387,874** deduplicated in-window rows, of which **30,004
(across 462 windows) lack a top-of-book quote** (missing bid or ask; zero
integrity-refused, zero boundary/crossed) — leaving 357,870 valid-top rows.
Ladder validation is **side-independent** — 357,869 bid-ladders and 357,771
ask-ladders pass (357,770 rows pass on both sides; 1 bid and 98 ask
first-level/top mismatches; 1 ask ladder missing). The depth source spans
**489 distinct windows: all 468 categorised-roster windows plus 21 outside
the roster** (the overlap file is not roster-gated; disclosed, not silently
pooled).

Typical book: median ~181 shares at best bid / ~176 at best ask; ~1,797
shares within one cent of the touch (pooled; equal-window primary 1,798);
~7,868 within five cents.

Two patterns, both **pooled descriptive associations** (bucket composition
can shift; nothing here establishes within-window dynamics):

1. **Depth is lowest mid-early and highest at the end.** Median
   within-a-cent depth by time-to-resolution: 1,676 (12–15 min) → **1,640**
   (9–12, the minimum) → 1,826 → 2,015 → **2,365** (final 3 min). Not
   monotone — there is an early dip — but the last three minutes carry the
   deepest books, the opposite of a naive settlement-flight story.
   *Hypothesis (untested):* most windows are effectively decided late
   (categorisation: median decision ~⅔), and a decided binary is low-risk
   inventory, so size arrives as uncertainty leaves.
2. **Depth is steeply U-shaped in probability.** Median within-a-cent
   depth by the seven contract bands: **7,513** (p<0.05) and **7,473**
   (p≥0.95) at the tails; 1,880 / 1,828 on the shoulders (0.05–0.20 /
   0.80–0.95); **1,449–1,476** across the contested middle — a five-to-one
   tail-to-middle ratio. The tail queues are one-sided, stated directionally
   (pooled p50s; primary basis shows the same >2:1 pattern): at p≥0.95 the
   best **ask** — offers to sell UP tokens near $1 — holds 1,075 shares
   versus 490 at the bid; at p<0.05 the best **bid** — demand to buy UP
   tokens near $0 — holds 1,018 versus 455. Whether these queues are
   economically equivalent across the two tails would require mechanism and
   execution assumptions not measured here.

Top-of-book **imbalance** is violently dispersed (pooled quartiles −0.63 /
+0.64 around a ~0.01 median over the 489-window depth population): at any
instant the touch is usually heavily one-sided.

## 4. Reading it with Harris 13–14 — hypotheses, not findings

Harris decomposes the spread into adverse-selection, inventory, and
order-processing components, all expressed in *price*. These markets hold
the price dimension at one cent nearly always; what varies is *quantity*.
The following are hypotheses this study does **not** test:

- that risk management here operates through size and presence rather than
  spread width;
- that the thin contested middle and the churn documented in the
  categorisation study coincide in time within windows (never tested — the
  crossing events were not joined to contemporaneous depth);
- that the deep tail queues reflect profitable last-cent selling rather
  than exit liquidity or stale orders (terminal-risk economics, Phase 5);
- that adverse selection versus inventory risk explains the patterns
  (the Phase-2 markout study is the discriminator).

## 5. Honesty box

- Snapshot-based (~1 s cadence) throughout; all shares are snapshot shares,
  not duration-weighted time. March 2–22 segmented sample (~118 h).
- Spread statistics: contract primary basis (equal-window mixture,
  weighted-Hazen quantiles) and pooled basis both reported; the per-window
  median table is auxiliary and is *not* the contract's equal-window basis.
- Prices validated by exact Decimal parse (finite, in [0,1], on the 0.001
  grid); refused values are counted, never passed or crashed on — including
  the depth source's 30,004 missing-top rows, counted before exclusion.
- Probability states exist only where the UP leg is valid; DOWN-leg rows
  without one are excluded from probability bands and counted (29 rows /
  26 windows).
- All shares carry pooled and equal-window primary values with both
  denominators; every grouped statistic carries `n_windows` and
  `n_observations`.
- Depth: m15 **UP-leg** ladders only (DOWN-leg ladders exist, unparsed —
  follow-up); sizes are captured-ladder totals, producer completeness not
  established; the tape and depth sources are **separate populations**
  (343,703 UP-valid tape snapshots vs 357,870 valid-top depth rows over
  489 windows incl. 21 non-roster; the both-ladders subset is 357,770).
- Probability bands use the UP-leg mid for both legs (contract rule).
- Vol-tercile and category labels come from the audited categorisation
  outputs; label-join and TTR reconciliation counts are emitted (all zero
  except the disclosed non-roster depth windows).
- The §2 inference bounds what was displayable at specific observations;
  the exact March tick configuration remains [open].
- No causal claim anywhere; §4 is explicitly a hypothesis list.
- **m15-only per operator directive (2026-08-14).** Revision 3 —
  including all m5 results and the cross-market comparisons — was
  certified at QMS #27, commit `7c54dc4`, and its report content is
  recoverable there (canonical LF/git-blob-content sha256
  `dbe9e68358476568180065ba584ce956746fdf72f56f7aabb61ea74898df596c`).
  The unchanged [`spread_depth_study.py`](spread_depth_study.py) and
  `outputs/` remain historically dual-market (m5 derivations present);
  this report presents m15 only.
