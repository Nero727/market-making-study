# How the 15-minute BTC up/down market behaves — the categorisation, on both certified samples

> **UNDER AUDIT.** Synthesis written 2026-08-09; revision 2 submitted as
> QMS #34 (QMS #33: REVISE, 6 findings). Do not cite or push before the
> verdict; this banner is removed in the post-approval commit.

*This is the **controlling categorisation report** for the study's
m15-only scope (operator directive, 2026-08-08). It synthesises the two
certified samples — March 2–22 2026 and July 5–30 2026 — with the **July
package as the most recent certified calibration** and March as the
baseline. It contains **no new computation**: every number comes from the
two certified output sets (presentation percentages re-derived from them
directly, rounded to one decimal). Per operator directive (one report per
task, 2026-08-09) this file is the study's single categorisation report:
the original March report (which also covers m5) and the July refresh
report are preserved in git history at their certification commits
`59adaa1` and `c3ea7ec`, not as files in the tree.*

**Provenance.** March package certified through QMS #8–#10 at `59adaa1`
(outputs: [`outputs/`](outputs/), script
[`categorise_markets.py`](categorise_markets.py)). July package certified
through QMS #28–#31 at `c3ea7ec` (outputs:
[`july2026_m15_refresh/outputs/`](july2026_m15_refresh/outputs/), script
[`categorise_m15_july2026.py`](july2026_m15_refresh/categorise_m15_july2026.py)).
Both pipelines execute the **same taxonomy implementation** (one blob,
sha256 `d4e295b0…`; the July pipeline imports it and re-verifies that hash
at every access). The pipelines are **not methodologically identical**
beyond that shared taxonomy: the loader, session rule, event-second
snapshot construction, and BTC source differ, as the boundary table below
states.

## 1. The market and the question

Every 15 minutes Polymarket opens a binary contract on "will BTC end this
window up or down." The winning share pays $1, so the UP share's price
reads directly as the market's probability that BTC ends up. Task 1's
question: what kinds of windows does this market produce — early-decided,
genuinely contested, or churning?

## 2. The two certified samples

| | **July 5–30 2026 (most recent)** | March 2–22 2026 (baseline) |
|---|---|---|
| Period | Jul 5 21:57 – Jul 30 16:15 UTC (24.8 days) | Mar 2–22 2026 (segmented sample) |
| Instrument | recorder_v2 event log (event-driven) | sampler tape (one row/second) |
| Population rule | **2,363 primary windows**: full lifetime inside one capture session, single-session contribution enforced; 8 session-edge windows quarantined as diagnostics | 478 windows recorded; 10 without book data excluded → **468 analysed** |
| Snapshot construction | a second containing ≥1 m15 UP book event (last event in the second wins) | one sampled row per second |
| BTC source | recorder BIN events (Binance top-of-book) | the tape's own BTC column |
| Window accounting | 0 missing in-capture; 8 edge windows quarantined (diagnostics only) | 10 no-book windows excluded; 2 windows included and labelled THIN_DATA |
| Outputs | `july2026_m15_refresh/outputs/` | `outputs/` (m15 files) |
| Certification | QMS #31 at `c3ea7ec` | QMS #10 at `59adaa1` |
| Phase-7 forward status | **SPENT** (released for descriptive use 2026-08-08) | spent (historical/calibration) |

Shared, byte-identical across both: the five-way taxonomy, the tie-safe
crossing counter, the 60 s carry semantics, the decision rule, every
threshold, and the label precedence.

## 3. The taxonomy (frozen, shared)

Each window gets exactly one label; the first matching rule wins. A
"crossing" is a **true side change** of 0.5 — touching 0.5 and returning
to the same side does not count.

| label | rule (plain language) |
|---|---|
| `THIN_DATA` | fewer than 30 usable (two-sided) snapshots |
| `WHIPSAW` | the probability changed sides at least 4 times |
| `CONTESTED` | ≥ half of valid state time in 0.40–0.60, and not already THIN/WHIPSAW |
| `EARLY_DECIDED` | reached ≥ 0.80 (or ≤ 0.20) in the first half and was never again observed in 0.40–0.60 |
| `LATE_DECIDED` | everything else |

## 4. The result — the m15 market is a churning market, in both samples

| | **July (2,363 w)** | March (468 w) |
|---|---:|---:|
| WHIPSAW | **62.1%** (1,468) | **63.5%** (297) |
| EARLY_DECIDED | 27.3% (644) | 25.4% (119) |
| LATE_DECIDED | 10.3% (244) | 10.3% (48) |
| CONTESTED | 0.3% (7) | 0.4% (2) |
| THIN_DATA | 0 *(the 3 July THIN windows are edge stubs)* | 0.4% (2) |
| middle-heavy windows (precedence-free) | 172 (7.3%) | 39 (8.3%) |
| middle-heavy decomposition | 165 WHIPSAW + 7 CONTESTED | 36 WHIPSAW + 2 CONTESTED + 1 THIN |
| mean true 0.5-crossings | **6.71** | 8.09 |
| mean time share in 0.40–0.60 | 24.4% | 25.6% |
| median quoted spread | $0.01 | $0.01 |
| median coverage / valid-state share | 1.000 / 0.966 | 0.981 / 0.923 |
| median book updates per minute | 60.0 | 58.6 |

Read on the most recent certified sample: **three in five windows change
sides at least four times; almost nothing parks at 50/50** — of the 172
windows that spend half their valid time near the middle, 165 are churning
(WHIPSAW) and only 7 are CONTESTED. The probability spends about a quarter
of its time in the 0.40–0.60 band, and the median quoted spread sits at
one cent in both samples (the venue's configured tick remains [open]).

Between the samples, two quantities moved (a **descriptive comparison
between two certified samples under two instruments** — not causal drift,
not statistical validation, not forward evidence):

1. **Fewer side-changes per window: 8.09 → 6.71** on average.
2. **Slightly earlier decisions** (next section).

Anything downstream that consumes crossing intensity or decision timing
quantitatively should calibrate on the July values.

## 5. When do windows decide?

The decision point is the first entry into the 0.80/0.20 terminal zone
after which the probability is never again observed in the middle band.

| | **July** | March |
|---|---:|---:|
| windows with a defined decision point | 2,345 (99.2%) | 452 (96.6%) |
| median decision point (0 = open, 1 = close) | **0.596** | 0.626 |

The median decision point sits just before **60% of the window** —
slightly earlier in July than in March — under the stated observed-path
rule: the metric marks the first terminal observation after the last
observed middle-band state, and it does **not** establish that the market
was continuously undecided (or competitive) before that point.

## 6. The volatility association — half replicates

Within-sample BTC volatility terciles (1-second returns, same audited
definition; sources differ per §2, so levels are never compared across
samples — only within-sample association patterns):

- **LATE_DECIDED falls as volatility rises — in both samples:** July
  115 → 75 → 54; March 22 → 13 → 13.
- **EARLY_DECIDED rises with volatility — March only:** March 32 → 42 →
  45; July 226 → 206 → 212 (flat-to-U-shaped). The March association
  **did not replicate** and should not be treated as a stable property.
- July WHIPSAW rises with volatility (443 → 503 → 522).

## 7. The winner label-consistency check (March only)

The March tape carries a recorded `winner` label; our self-called final
side agreed with it in **98.1%** of windows (9 disagreements, about half
unexplained — a standing follow-up). **No winner label exists on the July
tape**, so this check has no July counterpart; the July implied final side
splits 1,187 DOWN / 1,175 UP / 1 tied (a balance check only, verified
against nothing).

## 8. What this hands to the rest of the study

- The factsheet and spread/depth work inherit a churning, late-deciding
  m15 market whose median and modal quoted spread is one cent while
  displayed quantity varies — the "what does the cent compensate"
  question (task 5) and the depth follow-ups.
- Crossing intensity and decision timing must be calibrated on the July
  values (§4–§5).
- The July recorder tape was *sampled to contain* both-leg ladders up to
  ten levels; ladder completeness is unaudited, so any depth extension
  requires its own source audit first (availability hypothesis, ruled at
  QMS #28).

## 9. Honesty box

- **Scope:** this controlling report is strictly m15 (operator directive
  2026-08-08). The m5 results live in the archived March report,
  preserved in git history at `59adaa1`; no m5 quantity is quoted here.
- Everything is snapshot-based (~1 s cadence in both instruments);
  probability = the UP-leg mid; time shares are shares of valid state
  time with per-window denominators in the certified CSVs.
- The five thresholds are declared choices, byte-identical across both
  runs (hash-pinned taxonomy).
- The two samples come from **different capture instruments with
  different population rules and BTC sources** (§2); the comparison shows
  that broad taxonomy proportions are similar under the two measurement
  systems, and where they differ (§4–§6). It establishes nothing causal.
- July data end 2026-07-30 and were certified 2026-08-08; July is the
  most recent **certified sample**, not "the current market."
- Both windows are **spent for Phase-7 untouched-forward evaluation**;
  forward evidence requires a later, preregistered window (recorder
  status after Jul 30 unverified).
- The measurement contract v0.7 predates the m15-only scope and still
  defines its market axis as m5+m15; it remains controlling for metric
  definitions, and a separately audited scope amendment is required
  before factsheet implementation continues (flagged at QMS #32).
