# Market factsheet — measurement specification v0.6 (DRAFT)

Status: **draft for review — not locked.** Author: Fable. Date: 2026-08-04.
Supersedes v0.5 (preserved at study-repo commit
`d742ce00f58a8db3cc6fc6beece6b70750ae32f8`), applying all 4 findings, the
editorial items, and the 3 §5 rulings of Sol QMS dispatch #5. Earlier
revisions: v0.4 at `7b34cdfc…`, v0.3 at `88eb80e1…`, v0.2 at `66fd12f8…`,
v0.1 at `3509320a…`. **Normative companions:**
`output_identifier_manifest.json` (updated to spec_version v0_6 this
revision) and `input_identity_manifest.json` (unchanged). Prerequisite reading: `DATA_AUDIT_2026-08-04.md`
(Revision 6) and `<POLYBOT_ROOT>/DATA_MAP.md`.

## 0. Purpose and scope

As v0.5: a versioned descriptive report of the m5 and m15 BTC up/down
markets, per market, as the calibration reference for later simulator work.
Descriptive only. 17 frozen inputs; no Stage 0d.

## 1. Global definitions

- **D1 Snapshot stream, deduplication, and analytical population (frozen;
  QMS #5 finding 1).** Within each `(market, window_ts, ts_unix)` key over
  BOOK rows, keep the last row in file order — the end-of-second descriptive
  snapshot. **The analytical snapshot population** is then bound by the
  nominal window: `window_ts ≤ ts_unix ≤ window_ts + duration` (duration
  300 s m5, 900 s m15, inclusive end). Rows strictly outside the interval
  are **coverage diagnostics only** and are excluded from F1–F7 and from F9
  book matching; the same nominal-window rule applies to F3/F4 source-book
  rows. Gates (re-derived 2026-08-04, matching QMS #5):

  | gate | m5 | m15 |
  |---|---:|---:|
  | full-D1 snapshots (ingestion diagnostic) | 366,294 | 379,050 |
  | duplicate keys / excess rows (ingestion) | 172,913 / 436,184 | 177,667 / 450,008 |
  | pre-start rows | 0 | 0 |
  | post-end rows / windows / max lateness | 16,974 / 1,216 / 31 s | 6,054 / 428 / 30 s |
  | **analytical snapshots** | **349,320** | **372,996** |

  All book metrics are *snapshot-based*.
- **D2–D7**: as v0.5 (book-window exclusion list; legs; mid/probability; D5
  validity classes with probability/spread state existence; grid
  diagnostics, no tick claim; segmentation axes). All applied to the
  analytical population.
- **D8 Statistics (frozen)**: as v0.5 (mixture weights, Hazen quantiles,
  B = 2,000, full-identity SHA-256 seeds, any-undefined ⇒ `ci_unavailable`),
  with the `n` semantics bound per QMS #5 finding 3: every `dist` or `share`
  row reports both `n_windows` and `n_observations`; for per-window
  distributions/shares `n_observations = n_windows`; empty `n_observations`
  only on `scalar`/`count` rows with no observation population.
  `undefined_replicates`: 0 on successful eligible CIs, positive on
  `ci_unavailable`, empty otherwise.

## 2. Metric families

Identities frozen in the output manifest; only changes from v0.5 are listed —
everything else carries forward unchanged on the analytical population.

**F1, F2, F4, F6, F10** — unchanged semantics, analytical population. F6
invalid-driver gates re-derived on the analytical population (matching
QMS #5): per-leg invalid m5 up 29,879 / dn 29,881, m15 up 29,293 / dn
29,285; `neither_leg_valid_count` m5 29,835 / m15 29,264;
`not_both_legs_valid_count` m5 29,925 / m15 29,314. The full-D1 four-way
counts (m5 46,727/46,738/46,682/46,783; m15 35,344/35,336/35,315/35,365)
remain **ingestion diagnostics**, not analytical gates.

**F3 (m15 only)** — as v0.5, plus: source-book rows outside their window's
nominal interval are excluded (coverage-only), like tape snapshots.

**F5** — as v0.5, with frozen coverage semantics (QMS #5 finding 1):
`coverage_first_gap_s = first_analytical_ts − window_ts`;
`coverage_last_gap_s = max(0, (window_ts + duration) −
last_analytical_ts)`; new `coverage_post_end_overrun_s = max(0,
last_raw_dedup_ts − (window_ts + duration))`; post-end row/window counts and
`pre_start_row_count` are F8 identities. `updates_per_min` uses analytical
snapshots; windows with < 2 analytical snapshots are undefined and counted
via `updates_per_min_undefined_window_count` (ruled; current value 0 in both
markets, re-derived).

**F7** — as v0.5 on the analytical population; retention gates
**1,317/1,320 m5 and 465/468 book-bearing m15** (re-derived; the m15 gate
changed from 466 with the population fix).

**F8** — as v0.5 plus the new identities: `analytical_snapshot_count`,
`pre_start_row_count`, `post_end_row_count`, `post_end_window_count`,
`updates_per_min_undefined_window_count`, `coverage_post_end_overrun_s`
(in F5), and the re-based F6/F7 gates above.

**F9** — as v0.5, with book matching restricted to book-overlap rows inside
their window's nominal interval.

## 3. Outputs

As v0.5 (both manifests normative; 18 columns; gates; determinism;
serialization; input-identity verification first).

## 4. Non-claims

As v0.5, plus: post-end and pre-start rows support no analytical claim —
they are coverage diagnostics only.

## 5. Open items for this review round

1. `pre_start_row_count` added for symmetry with the post-end identities
   (mine; current value 0 in both markets). Confirm or strike.
