# Did the market change? The m15 taxonomy re-run on July 2026 data

> Superseded as the controlling synthesis by
> [../MARKET_CATEGORISATION_M15_2026-08-09.md](../MARKET_CATEGORISATION_M15_2026-08-09.md).
> Retained as a historical report; its original certified blob is preserved
> at commit `c3ea7ec` (QMS #31).

*A drift check, not a redo: the March categorisation
([report](../MARKET_CATEGORISATION_2026-08-04.md), approved QMS #10) stands
untouched. This companion re-runs the **same frozen taxonomy** on the July
5–30 2026 recorder_v2 tape, **m15 markets only** — the operator scoped the
refresh to the 15-minute market (March covered both m5 and m15). Computed
by [`categorise_m15_july2026.py`](categorise_m15_july2026.py); machine
outputs in `outputs/`. Rerun:*

```
python categorise_m15_july2026.py [--raw-dir "G:/Meine Ablage/recorder_v2_raw"]
```

**Provenance, stated precisely.** Imported UNCHANGED from the
QMS #10-approved March module (its blob is verified against a pinned
sha256 at runtime, refusing on mismatch): `prob_band`,
`tie_safe_crossings`, `window_features`, `categorise`, `DURATION`,
`PROB_LABELS` — that is, the probability partition, the tie-safe crossing
rule, the 60 s carry semantics, the decision rule, every threshold, and
the label precedence. NEWLY IMPLEMENTED in this module (audited here, not
inherited): the recorder_v2 event parsing, event-second snapshot
construction (last event within a second wins), the in-window filter,
the two-sided-validity/midpoint bridge, the session census and
primary/edge population split, the BIN join, and the volatility-tercile
bridge.

## 1. The July tape, re-derived

- **Inputs pinned and enforced:** the analysis refuses to start unless
  every file matches the committed 33-entry manifest (exact name set,
  sizes, sha256) and the March taxonomy blob hashes to its pin. The
  producer's own `MANIFEST.txt` is stale — it describes 13 files through
  July 13 only — so **the operator-released folder defines the input
  scope**; the producer manifest does not certify the later files.
- **Line census** (named for what it measures): 58,080,354 lines scanned;
  16,734,064 m15 UP-leg book events and 18,073,025 BIN events **decoded**
  (decoded = JSON-parsed among byte-token-matched candidate lines, not
  "used"); 650,828 book events outside their window's lifetime dropped;
  **2,131,792 per-window snapshot-seconds retained**, of which 2,124,602
  joined a same-second Binance price (2,122,842 distinct BIN price
  seconds captured — the joined count can exceed it because a boundary
  second belongs to both adjacent windows under the inclusive rule);
  0 malformed candidate lines (non-candidate lines are never decoded).
- **Sessions and the population rule (QMS #28 ruling):** seven capture
  sessions (two momentary restart stubs), observed session time ~99.6% of
  the 24.8-day wall span. The **primary population is the 2,363 windows
  whose full lifetime lies inside one session — every one of them has
  data (0 missing).** Eight session-edge windows are quarantined in
  [`edge_window_diagnostics.csv`](outputs/edge_window_diagnostics.csv):
  three are 3-snapshot stubs (they carry all three July THIN_DATA
  labels), two span a recorder restart (their rows record
  `n_sessions_contributing = 3`: the main session on each side of the
  restart PLUS the momentary restart stub — such windows would stitch
  observations across sessions and are therefore never in the primary
  population), and three have partial coverage (0.16–0.86). Primary
  membership additionally ENFORCES single-session contribution: the run
  refuses outright if any expected full-session window received events
  from more than one session. No edge window enters any number below.
- **Method bridge (what is genuinely new vs March — three things):**
  (i) the March tape sampled the book once per second; the recorder is
  event-driven, so here a "snapshot" is a second containing at least one
  m15 UP-leg book event (last event in the second wins; a fractional
  second belongs to the second it started in: `wts <= int(t) <= wts+900`,
  both ends inclusive, mirroring the March in-window rule); (ii) the BTC
  price source is recorder BIN events rather than the March tape's own
  BTC column; (iii) the session-based primary/edge population rule above
  has no March counterpart. The audited carry semantics apply
  identically, and the tapes are similarly dense (median 60.0 updates/min
  vs 58.6 in March).

## 2. March vs July, side by side (primary population)

| m15 | March 2–22 (468 w) | July 5–30 (2,363 w) |
|---|---:|---:|
| WHIPSAW | **63.5%** (297) | **62.1%** (1,468) |
| EARLY_DECIDED | 25.4% (119) | 27.3% (644) |
| LATE_DECIDED | 10.3% (48) | 10.3% (244) |
| CONTESTED | 0.4% (2) | 0.3% (7) |
| THIN_DATA | 0.4% (2) | 0 *(the 3 July THIN windows are edge stubs)* |
| middle-heavy windows (precedence-free) | 39 (8.3%) | 172 (7.3%) |
| middle-heavy decomposition | 36 WHIPSAW + 2 CONTESTED + 1 THIN | 165 WHIPSAW + 7 CONTESTED |
| mean true 0.5-crossings | 8.09 | **6.71** |
| median decision point (defined windows) | 0.626 (452 = 96.6%) | **0.596** (2,345 = 99.2%) |
| mean time share in 0.40–0.60 | 25.6% | 24.4% |
| median quoted spread | $0.01 | $0.01 |
| median coverage / valid-state share | 0.981 / 0.923 | 1.000 / 0.966 |

**Reading, scoped to what a descriptive comparison can say:** under two
different capture instruments four months apart, the **broad taxonomy
proportions are similar** — the label mix moves by at most ~2 points, the
middle-heavy share is 7–8% in both, windows that spend half their time
near 50/50 are overwhelmingly *churning* rather than parked (July: 165 of
the 172 middle-heavy windows are WHIPSAW; 7 are CONTESTED), the
probability spends about a quarter of its time in the middle band, and
the median quoted spread is one cent in both samples.

Two quantities did move, and downstream work calibrated on them may
require recalibration even though the broad labels are stable:

1. **Fewer side-changes per window: 8.09 → 6.71 on average.** Whether
   this reflects a different BTC volatility regime or something else is
   not tested here (the two periods' volatility levels were not compared,
   and the BTC sources differ — see honesty box).
2. **Slightly earlier decisions: median 0.626 → 0.596**, with a decision
   point defined in 99.2% of windows (96.6% in March).

## 3. The volatility association: half replicates

Within-July volatility terciles (Binance 1-second returns, audited
definition, computed on the primary population):

- **LATE_DECIDED falls with volatility — replicates:** 115 → 75 → 54
  across low/mid/high (March: 22 → 13 → 13).
- **EARLY_DECIDED rises with volatility — does NOT replicate cleanly:**
  226 → 206 → 212 (March m15: 32 → 42 → 45). On this larger sample the
  m15 EARLY count is flat-to-U-shaped, while WHIPSAW rises with
  volatility (443 → 503 → 522).

## 4. What this changes for the study

- The categorisation picture the spread & depth study inherited (churn,
  late decisions, a middle that is churned through rather than parked at)
  appears in the fresh data as similar label proportions — 172
  middle-heavy windows decomposing into 165 WHIPSAW + 7 CONTESTED. This
  refresh measures **no depth**, so the depth-based "thin middle" result
  is untouched by it, in either direction.
- **Crossing intensity and decision timing drifted** (§2); anything
  downstream that uses those levels quantitatively should recalibrate on
  the July values before use.
- The recorder tape was *sampled to contain* UP- and DOWN-leg ladders
  with up to ten captured levels, so DOWN-leg and m5 depth work is an
  **availability hypothesis** — ladder completeness and population
  validity are unaudited, and a separate depth audit must precede any
  claim there.

## 5. Honesty box

- **m15 only**, by operator scope; the m5 July windows exist on the same
  tape and were not analysed.
- **No winner label exists on this tape**, so the March label-consistency
  check has no July counterpart (our implied final side over the primary
  population: 1,187 DOWN / 1,175 UP / 1 tied — a balance check only,
  verified against nothing). A Dune resolutions pull for July would
  enable it (not done).
- Provenance is split exactly as the header states: the taxonomy is the
  imported QMS #10 code — canonical-LF hash-gated **on every access**, so
  neither a post-load file change nor a CRLF checkout defeats the pin,
  and the loader's window duration is asserted equal to the imported
  `DURATION` before processing; the loader semantics are new code,
  audited in this module's QMS rounds, with regression tests in
  `tests/test_regressions.py` (July section).
- The primary/edge population rule is the QMS #28 ruling; edge windows —
  including the two restart-spanning ones — live only in the diagnostics
  CSV. Within a single session, capture gaps are handled by the 60 s
  carry cap.
- BTC volatility comes from recorder BIN events (Binance top-of-book)
  vs the March tape's own BTC column; §3 compares within-sample
  associations, never volatility levels across periods.
- Census semantics are stated in the JSON itself (`semantics_note`):
  decoded ≠ used; per-window seconds vs distinct wall-clock seconds.
- Median spread is exactly the $0.01 float the March run produced; spread
  here means top-of-book UP-leg quoted spread — no depth claims.
- July 5–30 was released by the operator for descriptive use on
  2026-08-08; under the plan's Phase-7 rule this window is **spent for
  untouched-forward evaluation** (ruling accepted at QMS #28) — forward
  evidence needs a later, preregistered window (recorder status after
  Jul 30 unverified).
