# Market factsheet — measurement specification v0.7 (AMENDMENT, DRAFT)

Status: **amendment under review — not locked.** Author: Fable. Date:
2026-08-05. Supersedes v0.6, which was approved without amendments at QMS #7
(frozen commit `a26ea4b1425ce97398e2c487898e39af136f11f7`) and is preserved
in git history. **Everything in v0.6 carries forward unchanged except the
single amendment below.** Normative companions:
`output_identifier_manifest.json` (updated to spec_version v0_7 by this
amendment) and `input_identity_manifest.json` (unchanged).

## The amendment: F9 fee metrics removed

**What changes.** The three fee output identities are struck from the
manifest and from F9:

- `fee_rate_per_fill`
- `fee_rate_aggregate`
- `fee_total_usd`

**No final factsheet row reports a fee statistic or interprets `fee_usdc`
as a venue fee.** Two inherited raw-field uses are explicitly PRESERVED and
are not fee interpretations: the audit instrument's column-header inventory
(`outputs/data_inventory_audit.json` lists `fee_usdc` among the source
columns), and F9's domain-validation gate, which continues to require
`fee_usdc` to parse as a finite nonnegative decimal purely as a
data-integrity check on the raw export. F9's other content (mapping,
identity and reconciliation gates, canonical rational fill price with its
zero-mismatch cross-check, location bins, MAKER-only behavioral population)
is unchanged — the `f9_effprice_ratio_mismatch_count` diagnostic in F8 is a
*price* cross-check, not a fee quantity, and remains.

**Why.** After v0.6 was approved, the operator attested (2026-08-05) that
the Dune fill exports' `fee_usdc` column is **not** the Polymarket fee; its
semantics are an open data-provenance question. The v0.6 manifest, written
before that attestation, still required fee metrics computed from that
column — a direct conflict identified by external review. Under the
attestation those metrics would quantify an unknown field under a fee name.

**What replaces them.** Nothing computable: the venue's documented fee
schedule (taker-only `feeRate·p·(1−p)`, makers free) is *documentary
context* recorded in the market-structure module, and the exact March-2026
fee curve is [open], so no honest fee metric can be derived from the frozen
inputs. The ledger-based F10 remains the authoritative net wallet-economics
carrier, scoped precisely: its per-window `pnl` is net of the costs
**reflected in the transfer/redemption ledger cash flows** — it is not
established to capture every cost (e.g., gas or external charges), and it
cannot isolate a fee amount or rate.

## Unchanged

All global definitions D1–D8, families F1–F8 and F10, the remainder of F9,
both manifests' other content, the output contract, gates, determinism
rules, and non-claims of v0.6.
