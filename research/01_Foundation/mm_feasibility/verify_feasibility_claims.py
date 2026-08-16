"""Claim ledger for the task-6 MM-feasibility assessment (QMS #52/#53 design).

The report MM_FEASIBILITY_2026-08-14.md may state ONLY claims present in
the ledger this script emits. Every claim — numeric AND qualitative —
carries: claim_id, kind, status (documented | measured | open |
hypothesis), its pinned source artifact and locator, a POPULATION label
assigned BY CODE from the source (never hand-trusted), denominators where
the source provides them, basis, and rounding. Synthesis / open /
hypothesis claims carry depends_on_claim_ids; empirical claims are atomic
and single-population (QMS #53 amendments 1–4).

Sources: the certified in-repo outputs of tasks 1, 2 (incl. the session
and fee amendments) and 5, the two certified reports (for qualitative
anchors — anchoring does NOT upgrade a claim's status), and ONE
out-of-repo input: the authoritative per-window wallet ledger, gated
against the certified v0.8 input-identity-manifest pin and re-derived in
exact Decimal per the QMS #52 Q3(a) ruling.

Populations (fixed vocabulary; no claim may mix them, and no
co-occurrence or causal inference is drawn across them):
  JULY_FULL_SESSION_2363, MARCH_CATEGORISED_468, MARCH_TAPE_SPREAD_468,
  MARCH_DEPTH_SOURCE_489, WALLET_LEDGER_478,
  MARCH_WALLET_ANALYTICAL_FILLS_368937 (n_windows unknown by design),
  DOCUMENTED_SOURCE, CROSS_POPULATION_SYNTHESIS (synthesis only).

Output (deterministic bytes, no run timestamps):
    outputs/feasibility_claim_ledger.json

Run:  python verify_feasibility_claims.py --root <POLYBOT_ROOT>
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).parent
FOUNDATION = HERE.parent

# ---------------------------------------------------------------------------
# Pinned sources (canonical LF sha256 = git blob content hash). The wallet
# ledger is pinned on RAW bytes exactly as in the certified v0.8
# input_identity_manifest.json entry.
# ---------------------------------------------------------------------------

SOURCES = {
    "july_summary": {
        "path": "market_categorisation/july2026_m15_refresh/outputs/summary_july_m15.json",
        "sha256": "4c9feec280ef25d38d240e20954ee99632b81d1e787a00efbe85358b249188b2",
        "population": "JULY_FULL_SESSION_2363"},
    "march_summary": {
        "path": "market_categorisation/outputs/summary.json",
        "sha256": "3cc34939706b660efd95c308a09d45ad5c3ea25c14b0b6bfeb6c4977a19cd609",
        "population": "MARCH_CATEGORISED_468"},
    "structure_summary": {
        "path": "market_structure/outputs/structure_summary.json",
        "sha256": "9a3b2d0c437d29a9dbe149685da2fc03e97253dca05ab36d89fccf0c7454f617",
        "population": "MARCH_TAPE_SPREAD_468"},
    "participants_summary": {
        "path": "market_structure/outputs/participants_summary.json",
        "sha256": "0c06f522ec1bf5e02e5c3966ad67a6b8cd14409284bcd29584f0c0d4130eea39",
        "population": "MARCH_WALLET_ANALYTICAL_FILLS_368937"},
    "session_continuity": {
        "path": "market_structure/outputs/session_continuity_summary.json",
        "sha256": "fd6c43e66bd9a81a8dd547a2491456d68bfeb5b5f78617a8effb2063b0606d4a",
        "population": "JULY_FULL_SESSION_2363"},
    "march_fee_schedule": {
        "path": "market_structure/outputs/march_fee_schedule.json",
        "sha256": "ff4c67b08a0380f940fc18ddd893f95e9ceffa7896e897790f18aecc78e427e4",
        "population": "DOCUMENTED_SOURCE"},
    "spread_summary": {
        "path": "spread_depth/outputs/spread_summary.json",
        "sha256": "86cf9c34aa18ac11e7c9e6b591dbc2540d8212893a48e904851926cd6a8f4025",
        "population": "MARCH_TAPE_SPREAD_468"},
    "depth_summary": {
        "path": "spread_depth/outputs/depth_summary.json",
        "sha256": "9c115403b435c35abda12c394db3aab00b46ecb4fc61a286db3ca2d707fab328",
        "population": "MARCH_DEPTH_SOURCE_489"},
    "structure_report": {
        "path": "market_structure/MARKET_STRUCTURE_2026-08-05.md",
        "sha256": "b71ca8ae1a22135666329edf24e0679e218dea0d92b86cbe2a7c8b8140581b20",
        "population": "DOCUMENTED_SOURCE"},
    "spread_report": {
        "path": "spread_depth/SPREAD_DEPTH_2026-08-06.md",
        "sha256": "21168bffa68d2dfd11472b2f2de5867e61c1efe93325434d9aa89611e4a351ac",
        "population": "MARCH_TAPE_SPREAD_468"},
}

LEDGER_CSV = {
    "root_relative_path": "data/overlap_data_complete/true_per_window_ledger.csv",
    "sha256_raw": "ee46c2f95c932bf664e3a175baf0bcc26d1b7d4babbbab75dd41c836d34764a6",
    "bytes": 59412,
    "population": "WALLET_LEDGER_478",
}

POPULATIONS = {
    "JULY_FULL_SESSION_2363", "MARCH_CATEGORISED_468", "MARCH_TAPE_SPREAD_468",
    "MARCH_DEPTH_SOURCE_489", "WALLET_LEDGER_478",
    "MARCH_WALLET_ANALYTICAL_FILLS_368937", "DOCUMENTED_SOURCE",
    "CROSS_POPULATION_SYNTHESIS",
}


class ClaimRefused(RuntimeError):
    """A pin, anchor, population, dependency, or value gate failed."""


def _canon_sha(b: bytes) -> str:
    return hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()


def load_sources(base_dir: Path = FOUNDATION) -> dict:
    out = {}
    for name, meta in SOURCES.items():
        raw = (base_dir / meta["path"]).read_bytes()
        if _canon_sha(raw) != meta["sha256"]:
            raise ClaimRefused(f"source {name}: canonical sha256 mismatch")
        text = raw.replace(b"\r\n", b"\n").decode("utf-8")
        out[name] = json.loads(text) if meta["path"].endswith(".json") else text
    return out


def jpath(obj, locator: str):
    cur = obj
    for part in locator.split("/"):
        if not isinstance(cur, dict) or part not in cur:
            raise ClaimRefused(f"locator not found: {locator!r} (at {part!r})")
        cur = cur[part]
    return cur


# ---------------------------------------------------------------------------
# The claims. kind: numeric (locator+expect, equality-gated) | qualitative
# (anchor must appear verbatim in the pinned source; status is the SOURCE's
# classification — anchoring never upgrades it) | synthesis/open/hypothesis
# (depends_on_claim_ids required; no empirical extraction of its own).
# ---------------------------------------------------------------------------

CLAIMS = [
    # --- §2 structural feasibility -----------------------------------------
    dict(id="STRUCT_CLOB", kind="qualitative", status="documented",
         source="structure_report",
         anchor="continuous-auction, order-driven market with a central limit order",
         text="The venue is a continuous-auction, order-driven CLOB (hybrid-"
              "decentralized: signed orders, off-chain matching, on-chain settlement)."),
    dict(id="STRUCT_POST_ONLY", kind="qualitative", status="documented",
         source="structure_report", anchor="**post-only**",
         text="Post-only orders exist; resting liquidity provision is supported."),
    dict(id="STRUCT_NO_DEALER", kind="qualitative", status="documented",
         source="structure_report",
         anchor="No designated dealer exists in the documentation",
         text="No designated dealer; liquidity provision is voluntary and open."),
    dict(id="WALLET_MAKER_SHARE", kind="numeric", status="measured",
         source="participants_summary",
         locator="m15/wallet_maker_share_of_analytical", expect=0.9498,
         rounding="4dp share",
         note="the study wallet's own behavior, not venue-wide making"),
    dict(id="WALLET_ANALYTICAL_ROWS", kind="numeric", status="measured",
         source="participants_summary", locator="m15/analytical_rows",
         expect=368937, rounding="exact count"),
    dict(id="WALLET_ANALYTICAL_USDC", kind="numeric", status="measured",
         source="participants_summary", locator="m15/analytical_usdc",
         expect="7071180.043456", rounding="as stored (Decimal string)"),
    dict(id="SESSION_FULL_WINDOWS", kind="numeric", status="measured",
         source="session_continuity", locator="n_full_session_windows",
         expect=2363, rounding="exact count"),
    dict(id="SESSION_MISSING", kind="numeric", status="measured",
         source="session_continuity", locator="n_missing_windows", expect=0,
         rounding="exact count"),
    dict(id="SESSION_UNOBSERVED_SLOTS", kind="numeric", status="measured",
         source="session_continuity", locator="n_unobserved_full_slots",
         expect=8, rounding="exact count"),
    dict(id="SESSION_SPAN_SHARE", kind="numeric", status="measured",
         source="session_continuity", locator="session_span_share",
         expect=0.9956, rounding="4dp share"),
    # --- §3 potentially favourable historical findings ---------------------
    dict(id="FEE_MARCH_FORMULA", kind="numeric", status="documented",
         source="march_fee_schedule",
         locator="march_documented_schedule/formula",
         expect="fee = C × p × feeRate × (p × (1 - p))^exponent",
         rounding="verbatim"),
    dict(id="FEE_MARCH_PEAK", kind="numeric", status="documented",
         source="march_fee_schedule",
         locator="march_documented_schedule/exact_peak_pct", expect="1.5625",
         rounding="exact Decimal, %", note="documented schedule parameter, "
         "not a measured cost"),
    dict(id="FEE_REBATE_PARAM", kind="numeric", status="documented",
         source="march_fee_schedule",
         locator="march_documented_schedule/parameters/crypto/maker_rebate",
         expect="20%", rounding="verbatim",
         note="documented program parameter, not a verified per-trade receipt"),
    dict(id="FEE_V2_MAKER_SENTENCE", kind="numeric", status="documented",
         source="march_fee_schedule",
         locator="v2_projection_20260401/maker_sentence",
         expect="Makers are never charged fees. Only takers pay fees.",
         rounding="verbatim", note="post-window (Apr 1) page"),
    dict(id="SPREAD_MEDIAN_POOLED", kind="numeric", status="measured",
         source="spread_summary", locator="m15/up_leg/overall/pooled/p50",
         expect=0.01, rounding="5dp"),
    dict(id="SPREAD_MEDIAN_PRIMARY", kind="numeric", status="measured",
         source="spread_summary", locator="m15/up_leg/overall/primary/p50",
         expect=0.01, rounding="5dp"),
    dict(id="SPREAD_EVERY_CUT", kind="qualitative", status="measured",
         source="spread_report",
         anchor="The median quoted spread is **$0.01 in every cut** of the m15",
         text="The median quoted spread is $0.01 in every certified cut of "
              "the m15 market (both legs, all TTR/probability/volatility/"
              "category groups, both bases)."),
    dict(id="SPREAD_TAIL_GT2C", kind="numeric", status="measured",
         source="spread_summary",
         locator="m15/up_leg/share_spread_gt_0.020/pooled", expect=0.02,
         rounding="4dp share"),
    dict(id="DEPTH_WITHIN1C_MEDIAN", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01/pooled/p50",
         expect=1797.01, rounding="5dp shares"),
    dict(id="DEPTH_TTR_LATE", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_ttr/0_3/pooled_p50",
         expect=2364.96, rounding="5dp shares"),
    dict(id="DEPTH_TTR_EARLYDIP", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_ttr/9_12/pooled_p50",
         expect=1640.01, rounding="5dp shares"),
    dict(id="SUBCENT_REVERSE_POOLED", kind="numeric", status="measured",
         source="spread_summary",
         locator="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/pooled",
         expect=0.9374, rounding="4dp share"),
    dict(id="SUBCENT_REVERSE_PRIMARY", kind="numeric", status="measured",
         source="spread_summary",
         locator="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/primary",
         expect=0.9596, rounding="4dp share"),
    dict(id="PARITY_WITHIN_1C", kind="numeric", status="measured",
         source="structure_summary",
         locator="book_venue_wide/m15/parity_quote_centre/share_abs_le_0.01",
         expect=0.989, rounding="4dp share"),
    dict(id="PARITY_N", kind="numeric", status="measured",
         source="structure_summary",
         locator="book_venue_wide/m15/parity_quote_centre/n", expect=343682,
         rounding="exact count"),
    dict(id="PARITY_NOT_ARB", kind="qualitative", status="measured",
         source="structure_report",
         anchor="quote-centre complementarity, not arbitrage",
         text="Complementarity is a quote-centre fact, not arbitrage or "
              "profitability evidence; executable pair sums straddle $1."),
    # --- §4 potentially adverse or ambiguous considerations ----------------
    dict(id="WHIPSAW_PCT_JULY", kind="numeric", status="measured",
         source="july_summary", locator="category_pct/WHIPSAW", expect=62.1,
         rounding="1dp %", crosscheck=("categories/WHIPSAW", "windows_primary")),
    dict(id="CROSSINGS_JULY", kind="numeric", status="measured",
         source="july_summary", locator="mean_crossings_05", expect=6.71,
         rounding="2dp"),
    dict(id="DECISION_MEDIAN_JULY", kind="numeric", status="measured",
         source="july_summary", locator="median_decision_frac", expect=0.596,
         rounding="3dp fraction of window"),
    dict(id="MIDDLE_TIME_JULY", kind="numeric", status="measured",
         source="july_summary", locator="time_share_means_pct/0.40-0.60",
         expect=24.4, rounding="1dp %"),
    dict(id="WHIPSAW_PCT_MARCH", kind="numeric", status="measured",
         source="march_summary", locator="m15/category_pct/WHIPSAW",
         expect=63.5, rounding="1dp %"),
    dict(id="DEPTH_MIDDLE_P4060", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p40_60/pooled_p50",
         expect=1475.315, rounding="5dp shares"),
    dict(id="DEPTH_TAIL_P0005", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p00_05/pooled_p50",
         expect=7513.185, rounding="5dp shares"),
    dict(id="DEPTH_TAIL_P95100", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p95_100/pooled_p50",
         expect=7473.31, rounding="5dp shares"),
    dict(id="IMBALANCE_P25", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/imbalance_at_best/pooled/p25",
         expect=-0.63047, rounding="5dp"),
    dict(id="IMBALANCE_P75", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/imbalance_at_best/pooled/p75",
         expect=0.64343, rounding="5dp"),
    dict(id="ADVERSE_SELECTION_OPEN", kind="qualitative", status="open",
         source="structure_report", anchor="Unpriced: adverse selection",
         text="Adverse selection against faster BTC-feed readers is unpriced "
              "by any certified result.",
         depends_on_claim_ids=[]),
    dict(id="TERMINAL_RISK_OPEN", kind="qualitative", status="open",
         source="structure_report", anchor="terminal risk at expiry",
         text="Terminal risk at expiry is an open mechanism, not a measured "
              "historical negative.", depends_on_claim_ids=[]),
    # --- §5 not established ------------------------------------------------
    dict(id="WALLET_PNL", kind="numeric", status="measured",
         source="wallet_ledger", locator="decimal_recompute",
         expect="79163.09", rounding="exact Decimal sum, USD",
         note="historical wallet ledger PnL, unattributed to spread capture "
              "versus direction; not MM EV"),
    dict(id="WALLET_PNL_ROWS", kind="numeric", status="measured",
         source="wallet_ledger", locator="row_count", expect=478,
         rounding="exact count"),
    dict(id="WALLET_PNL_POSITIVE", kind="numeric", status="measured",
         source="wallet_ledger", locator="strictly_positive_windows",
         expect=287, rounding="exact count"),
    dict(id="PNL_UNATTRIBUTED", kind="qualitative", status="open",
         source="structure_report",
         anchor="attributes that PnL to spread capture vs direction",
         text="Nothing certified attributes the wallet's ledger PnL to "
              "spread capture versus direction.", depends_on_claim_ids=[]),
    dict(id="ECON_NOT_ESTABLISHED", kind="qualitative", status="open",
         source="structure_report",
         anchor="Economically, for us: not established.",
         text="Whether market making is economical for us is not established "
              "by any certified result.", depends_on_claim_ids=[]),
    dict(id="ENGINE_FEES_OPEN", kind="qualitative", status="open",
         source="structure_report", anchor="engine-applied",
         text="Engine-applied fees (any era) are open; the March schedule is "
              "documented, not measured.", depends_on_claim_ids=[]),
    # --- synthesis (CROSS_POPULATION_SYNTHESIS; no empirical extraction) ---
    dict(id="SYN_STRUCTURALLY_POSSIBLE", kind="synthesis", status="measured",
         text="Structurally, market making is possible on this venue and was "
              "practiced at scale by the study wallet (its own behavior "
              "only); nothing here establishes venue-wide making or its "
              "economics.",
         depends_on_claim_ids=["STRUCT_CLOB", "STRUCT_POST_ONLY",
                               "STRUCT_NO_DEALER", "WALLET_MAKER_SHARE",
                               "WALLET_ANALYTICAL_ROWS"]),
    dict(id="SYN_DEPTH_U_SHAPE", kind="synthesis", status="measured",
         text="Within the March depth-source population, within-a-cent depth "
              "is U-shaped across the seven bands (tail medians ~5x the "
              "contested middle).",
         depends_on_claim_ids=["DEPTH_TAIL_P0005", "DEPTH_TAIL_P95100",
                               "DEPTH_MIDDLE_P4060"]),
    dict(id="SYN_CHURN_INVENTORY_RISK", kind="synthesis", status="hypothesis",
         text="Churning (side-changes) is a plausible Harris ch. 13-14 "
              "inventory-risk pressure on any resting quote; measured "
              "inventory loss does not exist in any certified result.",
         depends_on_claim_ids=["WHIPSAW_PCT_JULY", "CROSSINGS_JULY",
                               "ADVERSE_SELECTION_OPEN"]),
    dict(id="SYN_QUEUES_AMBIGUOUS", kind="synthesis", status="hypothesis",
         text="Deep tail queues are economically ambiguous without queue "
              "position and fill probability (task 13); they are not an "
              "established maker benefit.",
         depends_on_claim_ids=["DEPTH_TAIL_P0005", "DEPTH_TAIL_P95100"]),
]


def gate_claims(claims: list[dict]) -> None:
    ids = [c["id"] for c in claims]
    if len(ids) != len(set(ids)):
        raise ClaimRefused("duplicate claim ids")
    known = set(ids)
    for c in claims:
        if c["status"] not in ("documented", "measured", "open", "hypothesis"):
            raise ClaimRefused(f"{c['id']}: unknown status {c['status']!r}")
        if c["kind"] == "synthesis":
            deps = c.get("depends_on_claim_ids")
            if not deps:
                raise ClaimRefused(f"{c['id']}: synthesis without dependencies")
            missing = [d for d in deps if d not in known]
            if missing:
                raise ClaimRefused(f"{c['id']}: unknown dependencies {missing}")
        elif c["kind"] == "numeric":
            if "depends_on_claim_ids" in c:
                raise ClaimRefused(
                    f"{c['id']}: empirical claims are atomic (no depends_on)")
        elif c["kind"] == "qualitative":
            if c["status"] in ("open", "hypothesis") and \
                    "depends_on_claim_ids" not in c:
                raise ClaimRefused(f"{c['id']}: open/hypothesis claims must "
                                   "declare depends_on_claim_ids (may be [])")
        else:
            raise ClaimRefused(f"{c['id']}: unknown kind {c['kind']!r}")


def recompute_wallet_ledger(root: Path) -> dict:
    """QMS #52 Q3(a): raw-byte manifest gate + exact-Decimal recompute."""
    p = root / LEDGER_CSV["root_relative_path"]
    raw = p.read_bytes()
    if len(raw) != LEDGER_CSV["bytes"]:
        raise ClaimRefused(f"wallet ledger: {len(raw)} bytes != "
                           f"{LEDGER_CSV['bytes']} (manifest)")
    if hashlib.sha256(raw).hexdigest() != LEDGER_CSV["sha256_raw"]:
        raise ClaimRefused("wallet ledger: raw sha256 != certified manifest pin")
    rows = list(csv.DictReader(raw.decode("utf-8").splitlines()))
    need = {"question", "span_min", "pnl"}
    if rows and not need <= set(rows[0]):
        raise ClaimRefused(f"wallet ledger: schema lacks {need - set(rows[0])}")
    if len(rows) != 478:
        raise ClaimRefused(f"wallet ledger: {len(rows)} rows != 478")
    qs = [r["question"] for r in rows]
    if len(set(qs)) != len(qs) or not all(qs):
        raise ClaimRefused("wallet ledger: window identity not unique/nonempty")
    if set(r["span_min"] for r in rows) != {"15"}:
        raise ClaimRefused("wallet ledger: span_min not uniformly 15")
    pnl = [Decimal(r["pnl"]) for r in rows]
    if not all(x.is_finite() for x in pnl):
        raise ClaimRefused("wallet ledger: non-finite PnL")
    return {"decimal_recompute": str(sum(pnl)), "row_count": len(rows),
            "strictly_positive_windows": sum(1 for x in pnl if x > 0)}


def build_ledger(root: Path, base_dir: Path = FOUNDATION,
                 claims: list[dict] | None = None) -> dict:
    claims = CLAIMS if claims is None else claims
    gate_claims(claims)
    srcs = load_sources(base_dir)
    wallet = recompute_wallet_ledger(root)
    entries = []
    for c in claims:
        e = {"claim_id": c["id"], "kind": c["kind"], "status": c["status"]}
        if c["kind"] == "synthesis":
            e["population"] = "CROSS_POPULATION_SYNTHESIS"
            e["text"] = c["text"]
            e["depends_on_claim_ids"] = c["depends_on_claim_ids"]
            e["source_artifact"] = None
        else:
            src = c["source"]
            # population assigned BY CODE from the source (QMS #53 am. 2)
            e["population"] = (LEDGER_CSV["population"]
                               if src == "wallet_ledger"
                               else SOURCES[src]["population"])
            e["source_artifact"] = (LEDGER_CSV["root_relative_path"]
                                    if src == "wallet_ledger"
                                    else SOURCES[src]["path"])
            if c["kind"] == "numeric":
                if src == "wallet_ledger":
                    value = wallet[c["locator"]]
                else:
                    value = jpath(srcs[src], c["locator"])
                if value != c["expect"]:
                    raise ClaimRefused(
                        f"{c['id']}: extracted {value!r} != expected "
                        f"{c['expect']!r}")
                if "crosscheck" in c:   # pct must reproduce from raw counts
                    num = jpath(srcs[src], c["crosscheck"][0])
                    den = jpath(srcs[src], c["crosscheck"][1])
                    pct = (Decimal(num) / Decimal(den) * 100
                           ).quantize(Decimal("0.1"))
                    if float(pct) != value:
                        raise ClaimRefused(
                            f"{c['id']}: {num}/{den} -> {pct}% != {value}")
                e["value"] = value
                e["source_locator"] = c["locator"]
                e["rounding"] = c["rounding"]
            else:                        # qualitative
                if c["anchor"] not in srcs[src]:
                    raise ClaimRefused(
                        f"{c['id']}: anchor not found in {src}: {c['anchor']!r}")
                e["text"] = c["text"]
                e["source_locator"] = {"anchor": c["anchor"]}
                if "depends_on_claim_ids" in c:
                    e["depends_on_claim_ids"] = c["depends_on_claim_ids"]
            if e["population"] not in POPULATIONS:
                raise ClaimRefused(f"{c['id']}: unknown population")
            if e["population"] == "MARCH_WALLET_ANALYTICAL_FILLS_368937":
                e["n_windows"] = None    # unknown by design (QMS #53 am. 1)
        if "note" in c:
            e["note"] = c["note"]
        entries.append(e)
    return {
        "population_vocabulary": sorted(POPULATIONS),
        "population_rule": ("every empirical claim is single-population; no "
                            "co-occurrence or causal inference across "
                            "populations; synthesis claims expose their "
                            "dependencies and assert neither"),
        "claims": entries,
        "sources": {**{k: {"path": v["path"], "sha256": v["sha256"],
                           "population": v["population"]}
                       for k, v in SOURCES.items()},
                    "wallet_ledger": dict(LEDGER_CSV)},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    args = ap.parse_args()
    ledger = build_ledger(Path(args.root))
    out = HERE / "outputs" / "feasibility_claim_ledger.json"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(ledger, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    kinds = {}
    for e in ledger["claims"]:
        kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
    print(f"wrote {out.relative_to(HERE)}: {len(ledger['claims'])} claims "
          f"({', '.join(f'{k}={v}' for k, v in sorted(kinds.items()))}); "
          "all pins, anchors, populations, dependencies, and value gates passed")


if __name__ == "__main__":
    main()
