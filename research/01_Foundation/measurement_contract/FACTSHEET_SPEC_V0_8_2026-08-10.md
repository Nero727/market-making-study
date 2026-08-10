# Market factsheet — measurement specification v0.8 (m15 SCOPE AMENDMENT)

> **UNDER AUDIT.** Built 2026-08-10 against the QMS #35-approved design;
> submitted as QMS #36. Not controlling until approved; do not push
> before the verdict.

Status: amendment under review. Author: Fable. Supersedes **v0.7** (the
fee-metric amendment, approved at QMS #16, preserved at commit `d0b157a`)
and, through it, **v0.6** (approved without amendments at QMS #7,
preserved at commit `a26ea4b`) and v0.5. Per the repository's
single-version convention the v0.7 file is removed from the tree; both
prior versions remain byte-retrievable at their commits. Normative
companions, updated to `spec_version: v0_8` by this amendment:
`output_identifier_manifest.json` and `input_identity_manifest.json`.

## The amendment: m15-only scope

**Authority.** Operator directive (2026-08-08, stated twice): the study is
about the 15-minute markets only. QMS #32 ruled that v0.7's closed
`["m5","m15"]` market axis is incompatible with that scope and that this
amendment must be separately audited, never silently subset.

**The override (global, normative):** Every inherited m5 input, duration,
population, metric branch, expected value, reconciliation gate, and output
identity is **out of scope and non-normative in v0.8**. Every
corresponding m15 definition and gate carries forward unchanged except
where this amendment states otherwise.

**Scope-only:** no metric definition, probability band, basis, exclusion
rule, determinism rule, or non-claim changes. The v0.7 fee amendment
(three F9 fee identities struck; `fee_usdc` never interpreted as a venue
fee) remains in force in full.

## Consolidated m15 gate table (normative under v0.8)

The inherited v0.6 gates and expected values, restated on their m15 side
only (the m5 columns of v0.6 are non-normative under the override):

| gate (m15) | value |
|---|---:|
| D1 window duration | 900 s (inclusive end) |
| D1 full-dedup snapshots (ingestion diagnostic) | 379,050 |
| D1 duplicate keys / excess rows (ingestion) | 177,667 / 450,008 |
| D1 pre-start rows | 0 |
| D1 post-end rows / windows / max lateness | 6,054 / 428 / 30 s |
| **D1 analytical snapshots** | **372,996** |
| F6 per-leg invalid (up / dn) | 29,293 / 29,285 |
| F6 `neither_leg_valid_count` | 29,264 |
| F6 `not_both_legs_valid_count` | 29,314 |
| F6 full-dedup four-way counts (ingestion diagnostics, not analytical gates) | 35,344 / 35,336 / 35,315 / 35,365 |
| F5 `updates_per_min_undefined_window_count` | 0 |
| F7 retention gate (book-bearing windows) | 465 / 468 |
| F8 `input_files_present_count` | **11** *(changed — see changelog)* |

F3 and F4 were m15-only in v0.6 already and are unchanged.

## Manifest changes

**`output_identifier_manifest.json`** (projection onto m15, verified by
structure-level identity enumeration): `spec_version` → `v0_8`;
`vocabularies.market` → `["m15"]`; all eight dual family-level market
lists → `["m15"]` (f03/f04 were m15-only; the five F8 metric-level
`["m15"]` overrides are unchanged and no redundant overrides were added);
the `ttr` axis (the only `closed_per_market` axis) drops its m5 segment
list; the `market` CSV column, primary key, and every non-market metric
attribute are unchanged. **Verified invariants:** the v0.8
closed-structure identity set (8,116 tuples) equals the v0.7 set (10,073)
filtered to `market=m15` exactly; no m5 identity validates; metric
definitions 78 → 78; effective metric-market pairs 146 → 78. Rule-axis
(`spread_bin`, `prob_transition`) expansions remain data-dependent and
support-complete as inherited.

**`input_identity_manifest.json`**: `spec_version` → `v0_8`; the six
m5-only pins are **dropped** (ruled Q2): `true_per_window_ledger_5min`,
`dune_0x8dxd_5min_ctf_per_condition`, `dune_0x8dxd_5min_fills`,
`m5_book_overlap`, `completeness_audit_5min`, `window_regime9_5min`. The
**11 retained pins were freshly re-hashed against the on-disk bytes**
(all matching their 2026-08-04 values; original `hashed` date preserved,
distinct `verified: 2026-08-10` field added). The build refuses to run on
any sha256 or byte-size difference.

## Changelog (v0.7 → v0.8)

- Scope: m5 struck from every normative surface (the override above).
- `input_files_present_count` expected value: **17 → 11**. This is the
  one **output-value change** in this amendment ("no metric-definition
  changes" holds; "no output-value changes" would be false).
- Effective metric-market pairs 146 → 78; metric definitions unchanged
  at 78.
- Everything else carries forward unchanged from the v0.6+v0.7 chain on
  its m15 side.

## Explicit non-goal

This amendment does **not** add the July 2026 recorder tape (or any new
data) to the contract: v0.8 remains a March-input factsheet contract with
the 11 pinned inputs above. The July tape is separate calibration
evidence; consuming it in the factsheet would require a future amendment
with its own input pins and population rules.

## Effect

Approval of v0.8 removes the scope prerequisite blocking task-4
implementation (QMS #32). It authorizes implementation against the
amended contract only — it does not certify any factsheet value, and it
does not authorize any probe, order, capital action, or real-byte
opening.
