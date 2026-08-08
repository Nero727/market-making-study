# Did the market change? The m15 taxonomy re-run on July 2026 data

> **UNDER AUDIT.** Submitted 2026-08-08 as QMS #28 (task 5 closed at
> QMS #27 the same day). Do not cite or push before the verdict; this
> banner is removed in the post-approval commit.

*A drift check, not a redo: the March categorisation
([report](../MARKET_CATEGORISATION_2026-08-04.md), approved QMS #10) stands
untouched. This companion re-runs the **same frozen taxonomy** on the July
5–30 2026 recorder_v2 tape, **m15 markets only** — the operator scoped the
refresh to the 15-minute market (March covered both m5 and m15). The
taxonomy is not reimplemented — `prob_band`, `tie_safe_crossings`,
`window_features` and `categorise` are imported UNCHANGED from the audited
March module by [`categorise_m15_july2026.py`](categorise_m15_july2026.py);
only the tape loader is new. Machine outputs in `outputs/`. Rerun:*

```
python categorise_m15_july2026.py [--raw-dir "G:/Meine Ablage/recorder_v2_raw"]
```

## 1. The July tape, re-derived

- **Source:** 32 recorder_v2 event-log files (Jul 5 21:57 – Jul 30 16:15
  UTC, 24.8 days), 58,080,354 lines; 16,734,064 m15 UP-leg book events and
  18,073,025 Binance ticks used; **0 bad lines**. Seven capture sessions
  (two momentary restart stubs); observed session time covers ~99.6% of the
  wall-clock span.
- **2,371 m15 windows carry data — every one of the 2,363 windows whose
  full lifetime lies inside a capture session (0 missing), plus 8
  session-edge windows** with partial coverage. 650,828 events recorded
  outside their window's own lifetime (mostly post-resolution quoting) were
  dropped, mirroring the March in-window rule.
- **Method bridge (the one real difference):** the March tape sampled the
  book once per second; the recorder is event-driven, so here a "snapshot"
  is a second containing at least one book event (last event in the second
  wins). The audited carry semantics (state persists to the next
  observation, capped at 60 s) apply identically — and the tapes are
  similarly dense anyway (median 60.0 updates/min vs 58.6 in March).
  Two-sided validity, mid construction, and every threshold are the
  imported, audited ones.

## 2. March vs July, side by side

| m15 | March 2–22 (468 w) | July 5–30 (2,371 w) |
|---|---:|---:|
| WHIPSAW | **63.5%** (297) | **62.0%** (1,471) |
| EARLY_DECIDED | 25.4% (119) | 27.2% (645) |
| LATE_DECIDED | 10.3% (48) | 10.3% (245) |
| CONTESTED | 0.4% (2) | 0.3% (7) |
| THIN_DATA | 0.4% (2) | 0.1% (3) |
| middle-heavy windows (precedence-free) | 39 (8.3%) | 175 (7.4%) |
| mean true 0.5-crossings | 8.09 | **6.69** |
| median decision point (defined windows) | 0.626 (452) | **0.595** (2,350) |
| mean time share in 0.40–0.60 | 25.6% | 24.4% |
| median quoted spread | $0.01 | $0.01 |
| median coverage / valid-state share | 0.981 / 0.923 | 1.000 / 0.966 |

**Reading:** four months later, on a five-times-larger sample captured by a
different instrument, the window taxonomy is **essentially unchanged**.
These are still churning markets — three in five windows change sides at
least four times, almost none park at 50/50 (7 CONTESTED in 2,371), the
probability spends about a quarter of its time in the middle band, and the
spread still sits at one cent. The March picture was not a March artifact.

Two genuine shifts, stated without interpretation beyond what is measured:

1. **Fewer side-changes per window: 8.09 → 6.69 on average.** The July
   windows are somewhat calmer in crossing terms. Whether this reflects a
   different BTC volatility regime or something else is not tested here
   (the two periods' BTC volatilities were not compared).
2. **Slightly earlier decisions: median 0.626 → 0.595** of the window, with
   a decision point defined in 99.1% of windows (96.6% in March).

## 3. The volatility association: half replicates

Within-July volatility terciles (Binance 1-second returns, same audited
definition; 2,368 windows with a vol number):

- **LATE_DECIDED falls with volatility — replicates:** 115 → 76 → 54
  across low/mid/high (March: 22 → 13 → 13).
- **EARLY_DECIDED rises with volatility — does NOT replicate cleanly:**
  227 → 205 → 213 (March m15: 32 → 42 → 45). The March report already
  flagged this association as descriptive; on the larger July sample the
  m15 EARLY count is flat-to-U-shaped, while WHIPSAW rises with volatility
  (443 → 505 → 523).

## 4. What this changes for the study

Nothing downstream needs revisiting — the working assumptions the spread &
depth study inherited from the categorisation (churn, late decisions, thin
contested middle) hold in fresh data. The refresh also removes a March
limitation: coverage is near-total (1.000/0.966), so the July window
roster is a better base population for any July-data follow-up (the
spread & depth drift check is the natural next slice; the recorder tape
carries 10-level ladders for BOTH legs, closing the March DOWN-leg gap).

## 5. Honesty box

- **m15 only**, by operator scope; the m5 July windows exist on the same
  tape and were not analysed.
- **No winner label exists on this tape**, so the March label-consistency
  check has no July counterpart (our implied final side splits 1,189
  DOWN / 1,181 UP / 1 tied — a balance check only, verified against
  nothing). A Dune resolutions pull for July would enable it (not done).
- The snapshot definition differs as described in §1; the 60 s carry cap,
  in-window rule, two-sided validity, thresholds, and label precedence are
  byte-identical (imported from the audited module, not copied).
- BTC volatility here comes from recorder BIN events (Binance top-of-book)
  vs the March tape's own BTC column; terciles are within-sample, so §3
  compares associations, not volatility levels across periods.
- 8 session-edge windows carry data outside the strict session spans;
  session restarts appear as coverage gaps handled by the carry cap, never
  stitched across.
- Median spread is exactly the $0.01 float the March run produced; spreads
  here are top-of-book UP-leg quoted spreads only — no depth claims.
- July 5–30 was released by the operator for descriptive use on 2026-08-08;
  under the plan's Phase-7 rule this window is thereby **spent for
  untouched-forward evaluation** — forward evidence needs a later,
  preregistered window (recorder status after Jul 30 unverified).
