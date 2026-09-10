"""Claim ledger for the task-6 MM-feasibility assessment.

Revision 4 — applies the QMS #54 (seven), QMS #55 (four), and QMS #56
(three) audit findings on top of the QMS #52/#53 approved design: the ledger implements its declared schema (basis and
denominators wherever the source provides them; formula/prose entries are
kind "verbatim", never "numeric"); populations are DERIVED per claim from
(source, locator) rules and every population's cardinality is reconciled
against an explicit source locator; statuses are DERIVED (JSON sources)
or RECONCILED against claim-specific proximity witnesses in the anchored
source text (a status tamper refuses); the wallet ledger is gated against
the PARSED, PINNED certified v0.8 input-identity manifest (not hardcoded
constants alone); synthesis claims derive their population from their
dependencies (single-population synthesis is NOT cross-population).

The report MM_FEASIBILITY_2026-08-14.md may state empirical market claims
ONLY if they are ledger entries (cited by claim id). Framing (Harris),
task-table navigation, and study-status notes are DECLARED EXEMPT in the
report and assert no market fact.

Populations (fixed vocabulary; every empirical claim single-population;
no co-occurrence or causal inference across populations):
  JULY_FULL_SESSION_2363, MARCH_CATEGORISED_468, MARCH_TAPE_SPREAD_468,
  MARCH_DEPTH_SOURCE_489, WALLET_LEDGER_478,
  MARCH_WALLET_ANALYTICAL_FILLS_368937 (n_windows unknown by design),
  DOCUMENTED_SOURCE, CROSS_POPULATION_SYNTHESIS (derived, mixed-dep
  synthesis only).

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
REPO = HERE.parent.parent.parent          # Quant_Market_Making_Study

F = "research/01_Foundation"

# ---------------------------------------------------------------------------
# Pinned sources (canonical LF sha256 = git blob content hash), repo-root
# relative. The wallet ledger is OUT-OF-REPO and gated via the parsed
# certified manifest (below), not via this table.
# ---------------------------------------------------------------------------

SOURCES = {
    "july_summary": {
        "path": f"{F}/market_categorisation/july2026_m15_refresh/outputs/summary_july_m15.json",
        "sha256": "4c9feec280ef25d38d240e20954ee99632b81d1e787a00efbe85358b249188b2"},
    "march_summary": {
        "path": f"{F}/market_categorisation/outputs/summary.json",
        "sha256": "3cc34939706b660efd95c308a09d45ad5c3ea25c14b0b6bfeb6c4977a19cd609"},
    "structure_summary": {
        "path": f"{F}/market_structure/outputs/structure_summary.json",
        "sha256": "9a3b2d0c437d29a9dbe149685da2fc03e97253dca05ab36d89fccf0c7454f617"},
    "participants_summary": {
        "path": f"{F}/market_structure/outputs/participants_summary.json",
        "sha256": "0c06f522ec1bf5e02e5c3966ad67a6b8cd14409284bcd29584f0c0d4130eea39"},
    "session_continuity": {
        "path": f"{F}/market_structure/outputs/session_continuity_summary.json",
        "sha256": "fd6c43e66bd9a81a8dd547a2491456d68bfeb5b5f78617a8effb2063b0606d4a"},
    "march_fee_schedule": {
        "path": f"{F}/market_structure/outputs/march_fee_schedule.json",
        "sha256": "ff4c67b08a0380f940fc18ddd893f95e9ceffa7896e897790f18aecc78e427e4"},
    "spread_summary": {
        "path": f"{F}/spread_depth/outputs/spread_summary.json",
        "sha256": "86cf9c34aa18ac11e7c9e6b591dbc2540d8212893a48e904851926cd6a8f4025"},
    "depth_summary": {
        "path": f"{F}/spread_depth/outputs/depth_summary.json",
        "sha256": "9c115403b435c35abda12c394db3aab00b46ecb4fc61a286db3ca2d707fab328"},
    "structure_report": {
        "path": f"{F}/market_structure/MARKET_STRUCTURE_2026-08-05.md",
        "sha256": "b71ca8ae1a22135666329edf24e0679e218dea0d92b86cbe2a7c8b8140581b20"},
    "spread_report": {
        "path": f"{F}/spread_depth/SPREAD_DEPTH_2026-08-06.md",
        "sha256": "21168bffa68d2dfd11472b2f2de5867e61c1efe93325434d9aa89611e4a351ac"},
    "input_manifest": {
        "path": f"{F}/measurement_contract/input_identity_manifest.json",
        "sha256": "a0c49f82186e4a801a9c9c402f48a2bb237b860f7484fa6a7d6fdbabb605d436"},
    # AGENTS.md pin advanced 2026-09-10 (auditor rotation, QMS #77): the
    # Roles entry now names Astra; the pinned data rules are byte-identical.
    # Previous pin (through 9a3a813): 12aad9b2db4df1ee42a1006e6be2289fb3d6adc813321a2af5e49023c4fc9ff0
    "agents_md": {
        "path": "AGENTS.md",
        "sha256": "8cca3b789658ee3c7831e0e1a4f64f575814df5a1a87d2eba12d3bcc6ff5fc55"},
}

WALLET_LEDGER_MANIFEST_PATH = "data/overlap_data_complete/true_per_window_ledger.csv"

# ---------------------------------------------------------------------------
# Population machinery (QMS #54 finding 2). Cardinalities reconcile against
# explicit source locators; per-claim population derives from
# (source, locator prefix) rules for JSON claims and from the audited
# ANCHORED_POPULATIONS table for text-anchored claims.
# ---------------------------------------------------------------------------

POPULATION_DEFINITIONS = {
    "JULY_FULL_SESSION_2363": ("july_summary", "windows_primary", 2363),
    "MARCH_CATEGORISED_468": ("march_summary", "m15/windows", 468),
    "MARCH_TAPE_SPREAD_468": ("spread_summary", "m15/up_leg/overall/n_windows", 468),
    "MARCH_DEPTH_SOURCE_489": ("depth_summary", "m15/both_valid/total_within_0.01/n_windows", 489),
    "MARCH_WALLET_ANALYTICAL_FILLS_368937": ("participants_summary", "m15/analytical_rows", 368937),
    "WALLET_LEDGER_478": ("wallet_ledger", "row_count", 478),
}

LOCATOR_POPULATION_RULES = [          # (source, locator-prefix, population)
    ("july_summary", "", "JULY_FULL_SESSION_2363"),
    ("march_summary", "m15/", "MARCH_CATEGORISED_468"),
    ("spread_summary", "m15/", "MARCH_TAPE_SPREAD_468"),
    ("depth_summary", "m15/", "MARCH_DEPTH_SOURCE_489"),
    ("participants_summary", "m15/", "MARCH_WALLET_ANALYTICAL_FILLS_368937"),
    ("session_continuity", "", "JULY_FULL_SESSION_2363"),
    ("march_fee_schedule", "", "DOCUMENTED_SOURCE"),
    ("structure_summary", "book_venue_wide/m15/", "MARCH_TAPE_SPREAD_468"),
    ("wallet_ledger", "", "WALLET_LEDGER_478"),
]

ANCHORED_POPULATIONS = {
    "STRUCT_CLOB": "DOCUMENTED_SOURCE",
    "FEE_MARCH_TAKER_ONLY": "DOCUMENTED_SOURCE",
    "STRUCT_POST_ONLY": "DOCUMENTED_SOURCE",
    "STRUCT_NO_DEALER": "DOCUMENTED_SOURCE",
    "SPREAD_EVERY_CUT": "MARCH_TAPE_SPREAD_468",
    "PARITY_NOT_ARB": "MARCH_TAPE_SPREAD_468",
    "ADVERSE_SELECTION_OPEN": "DOCUMENTED_SOURCE",
    "TERMINAL_RISK_OPEN": "DOCUMENTED_SOURCE",
    "INVENTORY_RISK_UNMEASURED": "DOCUMENTED_SOURCE",
    "PNL_UNATTRIBUTED": "DOCUMENTED_SOURCE",
    "ECON_NOT_ESTABLISHED": "DOCUMENTED_SOURCE",
    "ENGINE_FEES_OPEN": "DOCUMENTED_SOURCE",
    "FEE_APPLICABILITY_OPEN": "DOCUMENTED_SOURCE",
    "QUEUE_POSITION_OPEN": "DOCUMENTED_SOURCE",
}

POPULATIONS = set(POPULATION_DEFINITIONS) | {
    "DOCUMENTED_SOURCE", "CROSS_POPULATION_SYNTHESIS"}

# QMS #56 finding 1: the INDEPENDENT closed expected mapping. The live
# route/anchor tables above must equal these frozen literals exactly, so a
# runtime mutation of EITHER live table refuses — including routes never
# reached by a population definition and anchored assignments.
EXPECTED_LOCATOR_POPULATION_RULES = (
    ("july_summary", "", "JULY_FULL_SESSION_2363"),
    ("march_summary", "m15/", "MARCH_CATEGORISED_468"),
    ("spread_summary", "m15/", "MARCH_TAPE_SPREAD_468"),
    ("depth_summary", "m15/", "MARCH_DEPTH_SOURCE_489"),
    ("participants_summary", "m15/", "MARCH_WALLET_ANALYTICAL_FILLS_368937"),
    ("session_continuity", "", "JULY_FULL_SESSION_2363"),
    ("march_fee_schedule", "", "DOCUMENTED_SOURCE"),
    ("structure_summary", "book_venue_wide/m15/", "MARCH_TAPE_SPREAD_468"),
    ("wallet_ledger", "", "WALLET_LEDGER_478"),
)
EXPECTED_ANCHORED_POPULATIONS = (
    ("STRUCT_CLOB", "DOCUMENTED_SOURCE"),
    ("FEE_MARCH_TAKER_ONLY", "DOCUMENTED_SOURCE"),
    ("STRUCT_POST_ONLY", "DOCUMENTED_SOURCE"),
    ("STRUCT_NO_DEALER", "DOCUMENTED_SOURCE"),
    ("SPREAD_EVERY_CUT", "MARCH_TAPE_SPREAD_468"),
    ("PARITY_NOT_ARB", "MARCH_TAPE_SPREAD_468"),
    ("ADVERSE_SELECTION_OPEN", "DOCUMENTED_SOURCE"),
    ("TERMINAL_RISK_OPEN", "DOCUMENTED_SOURCE"),
    ("INVENTORY_RISK_UNMEASURED", "DOCUMENTED_SOURCE"),
    ("PNL_UNATTRIBUTED", "DOCUMENTED_SOURCE"),
    ("ECON_NOT_ESTABLISHED", "DOCUMENTED_SOURCE"),
    ("ENGINE_FEES_OPEN", "DOCUMENTED_SOURCE"),
    ("FEE_APPLICABILITY_OPEN", "DOCUMENTED_SOURCE"),
    ("QUEUE_POSITION_OPEN", "DOCUMENTED_SOURCE"),
)

BASIS_VOCAB = {"pooled", "equal_window_primary", "per_window", "n/a"}

# ---------------------------------------------------------------------------
# Status machinery (QMS #54 finding 3). JSON sources DERIVE status; anchored
# claims RECONCILE against a claim-specific proximity witness in the pinned
# source text (window in characters around the anchor). A declared status
# that disagrees with either authority refuses.
# ---------------------------------------------------------------------------

SOURCE_STATUS = {
    "july_summary": "measured", "march_summary": "measured",
    "structure_summary": "measured", "participants_summary": "measured",
    "session_continuity": "measured", "spread_summary": "measured",
    "depth_summary": "measured", "wallet_ledger": "measured",
    "march_fee_schedule": "documented",
}

STATUS_RECONCILIATION = {   # claim_id: (status, witness pattern, window chars)
    "STRUCT_CLOB": ("documented", "[documented", 400),
    "FEE_MARCH_TAKER_ONLY": ("documented", "[documented", 800),
    "STRUCT_POST_ONLY": ("documented", "[documented", 200),
    "STRUCT_NO_DEALER": ("documented", "[documented", 200),
    "SPREAD_EVERY_CUT": ("measured", "equal-window primary basis", 400),
    "PARITY_NOT_ARB": ("measured", "[measured", 400),
    "ADVERSE_SELECTION_OPEN": ("open", "remain unverified", 400),
    "TERMINAL_RISK_OPEN": ("open", "remain unverified", 400),
    "INVENTORY_RISK_UNMEASURED": ("open", "remain unverified", 400),
    "PNL_UNATTRIBUTED": ("open", "nothing", 120),
    "ECON_NOT_ESTABLISHED": ("open", "is the study's central", 800),
    "ENGINE_FEES_OPEN": ("open", "[open]", 200),
    "FEE_APPLICABILITY_OPEN": ("open", "[open]", 300),
    "QUEUE_POSITION_OPEN": ("open", "never exact historical queue placement", 300),
}


class ClaimRefused(RuntimeError):
    """A pin, manifest, anchor, population, status, dependency, schema, or
    value gate failed; nothing is emitted."""


def _canon_sha(b: bytes) -> str:
    return hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()


def load_sources(repo_dir: Path = REPO) -> dict:
    out = {}
    for name, meta in SOURCES.items():
        raw = (repo_dir / meta["path"]).read_bytes()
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


def manifest_gate_wallet_ledger(srcs: dict, root: Path) -> dict:
    """QMS #54 finding 4: the raw wallet ledger is gated against the PARSED
    certified v0.8 input-identity manifest entry, then re-derived in exact
    Decimal under the QMS #52 Q3(a) gates."""
    manifest = srcs["input_manifest"]
    items = manifest if isinstance(manifest, list) else manifest.get("inputs")
    if not isinstance(items, list):
        raise ClaimRefused("input manifest: unrecognised structure")
    entries = [e for e in items if e.get("path") == WALLET_LEDGER_MANIFEST_PATH]
    if len(entries) != 1:
        raise ClaimRefused(
            f"input manifest: {len(entries)} entries for the wallet ledger")
    ent = entries[0]
    raw = (root / WALLET_LEDGER_MANIFEST_PATH).read_bytes()
    if len(raw) != ent["bytes"]:
        raise ClaimRefused(f"wallet ledger: {len(raw)} bytes != manifest "
                           f"{ent['bytes']}")
    if hashlib.sha256(raw).hexdigest() != ent["sha256"]:
        raise ClaimRefused("wallet ledger: raw sha256 != manifest pin")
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
            "strictly_positive_windows": sum(1 for x in pnl if x > 0),
            "manifest_entry": dict(ent)}


def derive_population(source: str, locator: str) -> str:
    matches = [p for s, prefix, p in LOCATOR_POPULATION_RULES
               if s == source and locator.startswith(prefix)]
    if not matches:
        raise ClaimRefused(f"no population rule for {source}:{locator!r}")
    # every matching rule must agree on ONE population; rules matching the
    # same locator with DIFFERENT populations refuse (no precedence exists)
    if len(set(matches)) > 1:
        raise ClaimRefused(f"ambiguous population for {source}:{locator!r}")
    return matches[0]


def gate_population_routes() -> None:
    """QMS #55 finding 2: the route table and the population definitions
    must be mutually consistent — a rerouted source cannot silently carry a
    false population, because every population's own defining locator must
    route back to that same population."""
    # QMS #56 finding 1: the LIVE tables must equal the frozen expected
    # mapping exactly — every route and every anchored assignment is bound,
    # not only those reached by a population definition.
    if tuple(LOCATOR_POPULATION_RULES) != EXPECTED_LOCATOR_POPULATION_RULES:
        raise ClaimRefused(
            "population route table does not equal the frozen expected "
            "mapping")
    if tuple(sorted(ANCHORED_POPULATIONS.items())) !=             tuple(sorted(EXPECTED_ANCHORED_POPULATIONS)):
        raise ClaimRefused(
            "anchored-population table does not equal the frozen expected "
            "mapping")
    seen: dict[tuple, str] = {}
    for s, prefix, p in LOCATOR_POPULATION_RULES:
        key = (s, prefix)
        if key in seen and seen[key] != p:
            raise ClaimRefused(f"population route {key} maps to two "
                               f"populations: {seen[key]}, {p}")
        seen[key] = p
        if p not in POPULATIONS or p == "CROSS_POPULATION_SYNTHESIS":
            raise ClaimRefused(f"population route {key} -> unknown or "
                               f"synthetic population {p!r}")
    for pop, (src, loc, _card) in POPULATION_DEFINITIONS.items():
        routed = derive_population(src, loc)
        if routed != pop:
            raise ClaimRefused(
                f"population route inconsistency: {pop}'s defining locator "
                f"{src}:{loc} routes to {routed}")


def _quantitative(v) -> bool:
    """A numeric claim's value must be a genuine quantity: int/float, or a
    string that parses as a finite Decimal (optionally with a trailing %)."""
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return True
    if isinstance(v, str):
        s = v[:-1] if v.endswith("%") else v
        try:
            return Decimal(s).is_finite()
        except Exception:
            return False
    return False


# ---------------------------------------------------------------------------
# The claims. kinds: numeric (a quantitative value; status derived from the
# source) | verbatim (an exact formula/prose field; status derived) |
# qualitative (text claim anchored in a pinned document; status reconciled
# per STATUS_RECONCILIATION) | synthesis (depends_on only; population
# derived from dependencies).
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
         basis="pooled", rounding="4dp share",
         n_obs_from="m15/analytical_rows",
         note="the study wallet's own behavior, not venue-wide making"),
    dict(id="WALLET_ANALYTICAL_ROWS", kind="numeric", status="measured",
         source="participants_summary", locator="m15/analytical_rows",
         expect=368937, basis="n/a", rounding="exact count"),
    dict(id="WALLET_ANALYTICAL_USDC", kind="numeric", status="measured",
         source="participants_summary", locator="m15/analytical_usdc",
         expect="7071180.043456", basis="n/a",
         rounding="as stored (Decimal string)"),
    dict(id="SESSION_FULL_WINDOWS", kind="numeric", status="measured",
         source="session_continuity", locator="n_full_session_windows",
         expect=2363, basis="n/a", rounding="exact count"),
    dict(id="SESSION_MISSING", kind="numeric", status="measured",
         source="session_continuity", locator="n_missing_windows", expect=0,
         basis="n/a", rounding="exact count"),
    dict(id="SESSION_UNOBSERVED_SLOTS", kind="numeric", status="measured",
         source="session_continuity", locator="n_unobserved_full_slots",
         expect=8, basis="n/a", rounding="exact count"),
    dict(id="SESSION_SPAN_SHARE", kind="numeric", status="measured",
         source="session_continuity", locator="session_span_share",
         expect=0.9956, basis="n/a", rounding="4dp share"),
    dict(id="SESSION_WALL_DAYS", kind="numeric", status="measured",
         source="session_continuity", locator="wall_span_days", expect=24.76,
         basis="n/a", rounding="2dp days"),
    # --- §3 potentially favourable historical findings ---------------------
    dict(id="FEE_MARCH_FORMULA", kind="verbatim", status="documented",
         source="march_fee_schedule",
         locator="march_documented_schedule/formula",
         expect="fee = C × p × feeRate × (p × (1 - p))^exponent"),
    dict(id="FEE_MARCH_PEAK", kind="numeric", status="documented",
         source="march_fee_schedule",
         locator="march_documented_schedule/exact_peak_pct", expect="1.5625",
         basis="n/a", rounding="exact Decimal, %",
         note="documented schedule parameter, not a measured cost"),
    dict(id="FEE_REBATE_PARAM", kind="numeric", status="documented",
         source="march_fee_schedule",
         locator="march_documented_schedule/parameters/crypto/maker_rebate",
         expect="20%", basis="n/a", rounding="verbatim parameter",
         note="documented program parameter, not a verified per-trade receipt"),
    dict(id="FEE_V2_MAKER_SENTENCE", kind="verbatim", status="documented",
         source="march_fee_schedule",
         locator="v2_projection_20260401/maker_sentence",
         expect="Makers are never charged fees. Only takers pay fees.",
         note="post-window (Apr 1) page"),
    dict(id="FEE_MARCH_TAKER_ONLY", kind="qualitative", status="documented",
         source="structure_report",
         anchor="Taker-only, funding the maker-rebate program",
         text="The documented March schedule is taker-only, funding the "
              "maker-rebate program."),
    dict(id="SPREAD_MEDIAN_POOLED", kind="numeric", status="measured",
         source="spread_summary", locator="m15/up_leg/overall/pooled/p50",
         expect=0.01, basis="pooled", rounding="5dp",
         n_from="m15/up_leg/overall"),
    dict(id="SPREAD_MEDIAN_PRIMARY", kind="numeric", status="measured",
         source="spread_summary", locator="m15/up_leg/overall/primary/p50",
         expect=0.01, basis="equal_window_primary", rounding="5dp",
         n_from="m15/up_leg/overall"),
    dict(id="SPREAD_EVERY_CUT", kind="qualitative", status="measured",
         source="spread_report",
         anchor="The median quoted spread is **$0.01 in every cut** of the m15",
         text="The measured median quoted spread is $0.01 in every certified "
              "cut of the m15 market (both legs, all TTR/probability/"
              "volatility/category groups, both bases)."),
    dict(id="SPREAD_TAIL_GT2C", kind="numeric", status="measured",
         source="spread_summary",
         locator="m15/up_leg/share_spread_gt_0.020/pooled", expect=0.02,
         basis="pooled", rounding="4dp share",
         n_from="m15/up_leg/share_spread_gt_0.020"),
    dict(id="DEPTH_WITHIN1C_MEDIAN", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01/pooled/p50",
         expect=1797.01, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01"),
    dict(id="DEPTH_TTR_LATE", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_ttr/0_3/pooled_p50",
         expect=2364.96, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_ttr/0_3"),
    dict(id="DEPTH_TTR_EARLYDIP", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_ttr/9_12/pooled_p50",
         expect=1640.01, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_ttr/9_12"),
    dict(id="SUBCENT_REVERSE_POOLED", kind="numeric", status="measured",
         source="spread_summary",
         locator="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/pooled",
         expect=0.9374, basis="pooled", rounding="4dp share",
         n_win_from="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/windows_with_positive",
         n_obs_from="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/positives_total"),
    dict(id="SUBCENT_REVERSE_PRIMARY", kind="numeric", status="measured",
         source="spread_summary",
         locator="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/primary",
         expect=0.9596, basis="equal_window_primary", rounding="4dp share",
         n_win_from="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/windows_with_positive",
         n_obs_from="m15/offcent_by_prob_upmid/reverse_conditional_extreme_bands/offcent/positives_total"),
    dict(id="PARITY_WITHIN_1C", kind="numeric", status="measured",
         source="structure_summary",
         locator="book_venue_wide/m15/parity_quote_centre/share_abs_le_0.01",
         expect=0.989, basis="pooled", rounding="4dp share",
         n_obs_from="book_venue_wide/m15/parity_quote_centre/n"),
    dict(id="PARITY_NOT_ARB", kind="qualitative", status="measured",
         source="structure_report",
         anchor="quote-centre complementarity, not arbitrage",
         text="Complementarity is a quote-centre fact, not arbitrage or "
              "profitability evidence; executable pair sums straddle $1."),
    # --- §4 potentially adverse or ambiguous considerations ----------------
    dict(id="WHIPSAW_PCT_JULY", kind="numeric", status="measured",
         source="july_summary", locator="category_pct/WHIPSAW", expect=62.1,
         basis="per_window", rounding="1dp %",
         crosscheck=("categories/WHIPSAW", "windows_primary"),
         n_win_from="windows_primary"),
    dict(id="CROSSINGS_JULY", kind="numeric", status="measured",
         source="july_summary", locator="mean_crossings_05", expect=6.71,
         basis="per_window", rounding="2dp", n_win_from="windows_primary"),
    dict(id="DECISION_MEDIAN_JULY", kind="numeric", status="measured",
         source="july_summary", locator="median_decision_frac", expect=0.596,
         basis="per_window", rounding="3dp fraction",
         n_win_from="decision_defined_windows"),
    dict(id="MIDDLE_TIME_JULY", kind="numeric", status="measured",
         source="july_summary", locator="time_share_means_pct/0.40-0.60",
         expect=24.4, basis="per_window", rounding="1dp %",
         n_win_from="windows_primary"),
    dict(id="WHIPSAW_PCT_MARCH", kind="numeric", status="measured",
         source="march_summary", locator="m15/category_pct/WHIPSAW",
         expect=63.5, basis="per_window", rounding="1dp %",
         n_win_from="m15/windows"),
    dict(id="DEPTH_BAND_P0005", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p00_05/pooled_p50",
         expect=7513.185, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p00_05"),
    dict(id="DEPTH_BAND_P0520", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p05_20/pooled_p50",
         expect=1879.58, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p05_20"),
    dict(id="DEPTH_BAND_P2040", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p20_40/pooled_p50",
         expect=1472.62, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p20_40"),
    dict(id="DEPTH_BAND_P4060", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p40_60/pooled_p50",
         expect=1475.315, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p40_60"),
    dict(id="DEPTH_BAND_P6080", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p60_80/pooled_p50",
         expect=1448.5, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p60_80"),
    dict(id="DEPTH_BAND_P8095", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p80_95/pooled_p50",
         expect=1828.325, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p80_95"),
    dict(id="DEPTH_BAND_P95100", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/total_within_0.01_by_prob_upmid/p95_100/pooled_p50",
         expect=7473.31, basis="pooled", rounding="5dp shares",
         n_from="m15/both_valid/total_within_0.01_by_prob_upmid/p95_100"),
    dict(id="IMBALANCE_P25", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/imbalance_at_best/pooled/p25",
         expect=-0.63047, basis="pooled", rounding="5dp",
         n_from="m15/both_valid/imbalance_at_best"),
    dict(id="IMBALANCE_P75", kind="numeric", status="measured",
         source="depth_summary",
         locator="m15/both_valid/imbalance_at_best/pooled/p75",
         expect=0.64343, basis="pooled", rounding="5dp",
         n_from="m15/both_valid/imbalance_at_best"),
    dict(id="ADVERSE_SELECTION_OPEN", kind="qualitative", status="open",
         source="structure_report", anchor="Unpriced: adverse selection",
         text="Adverse selection against faster BTC-feed readers is unpriced "
              "by any certified result.", depends_on_claim_ids=[]),
    dict(id="INVENTORY_RISK_UNMEASURED", kind="qualitative", status="open",
         source="structure_report",
         anchor="inventory risk in\n   markets that change sides",
         text="Inventory risk from side-changing windows is named but "
              "unmeasured — no certified result prices it.",
         depends_on_claim_ids=[]),
    dict(id="TERMINAL_RISK_OPEN", kind="qualitative", status="open",
         source="structure_report", anchor="terminal risk at expiry",
         text="Terminal risk at expiry is an open mechanism, not a measured "
              "historical negative.", depends_on_claim_ids=[]),
    dict(id="QUEUE_POSITION_OPEN", kind="qualitative", status="open",
         source="agents_md",
         anchor="Exact FIFO queue position is unavailable",
         text="Exact queue position is unavailable in this data; fill models "
              "may only report bounds or calibrated probabilities.",
         depends_on_claim_ids=[]),
    # --- §5 not established ------------------------------------------------
    dict(id="WALLET_PNL", kind="numeric", status="measured",
         source="wallet_ledger", locator="decimal_recompute",
         expect="79163.09", basis="n/a", rounding="exact Decimal sum, USD",
         n_win_from="row_count",
         note="historical wallet ledger PnL, unattributed to spread capture "
              "versus direction; not MM EV"),
    dict(id="WALLET_PNL_ROWS", kind="numeric", status="measured",
         source="wallet_ledger", locator="row_count", expect=478,
         basis="n/a", rounding="exact count"),
    dict(id="WALLET_PNL_POSITIVE", kind="numeric", status="measured",
         source="wallet_ledger", locator="strictly_positive_windows",
         expect=287, basis="n/a", rounding="exact count",
         n_win_from="row_count"),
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
         source="structure_report", anchor="fees (any era)",
         text="Engine-applied fees (any era) are open; the March schedule is "
              "documented, not measured.", depends_on_claim_ids=[]),
    dict(id="FEE_APPLICABILITY_OPEN", kind="qualitative", status="open",
         source="structure_report",
         anchor="per-market applicability (deployment time",
         text="Per-market fee applicability (deployment time / feesEnabled "
              "state of individual March markets) was not verified.",
         depends_on_claim_ids=[]),
    # --- synthesis (population DERIVED from dependencies) ------------------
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
              "is U-shaped across all seven bands (tail medians ~5x the "
              "contested middle).",
         depends_on_claim_ids=["DEPTH_BAND_P0005", "DEPTH_BAND_P0520",
                               "DEPTH_BAND_P2040", "DEPTH_BAND_P4060",
                               "DEPTH_BAND_P6080", "DEPTH_BAND_P8095",
                               "DEPTH_BAND_P95100"]),
    dict(id="SYN_CHURN_INVENTORY_RISK", kind="synthesis", status="hypothesis",
         text="Churning (side-changes) is a plausible Harris ch. 13-14 "
              "inventory-risk pressure on any resting quote; measured "
              "inventory loss exists in no certified result.",
         depends_on_claim_ids=["WHIPSAW_PCT_JULY", "CROSSINGS_JULY",
                               "INVENTORY_RISK_UNMEASURED"]),
    dict(id="SYN_QUEUES_AMBIGUOUS", kind="synthesis", status="hypothesis",
         text="Deep tail queues are economically ambiguous without queue "
              "position and fill probability; they are not an established "
              "maker benefit.",
         depends_on_claim_ids=["DEPTH_BAND_P0005", "DEPTH_BAND_P95100",
                               "QUEUE_POSITION_OPEN"]),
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
        elif c["kind"] in ("numeric", "verbatim"):
            if "depends_on_claim_ids" in c:
                raise ClaimRefused(
                    f"{c['id']}: empirical claims are atomic (no depends_on)")
        elif c["kind"] == "qualitative":
            if c["status"] in ("open", "hypothesis") and \
                    "depends_on_claim_ids" not in c:
                raise ClaimRefused(f"{c['id']}: open/hypothesis claims must "
                                   "declare depends_on_claim_ids (may be [])")
            if c["id"] not in STATUS_RECONCILIATION:
                raise ClaimRefused(f"{c['id']}: anchored claim without a "
                                   "status-reconciliation entry")
            if c["id"] not in ANCHORED_POPULATIONS:
                raise ClaimRefused(f"{c['id']}: anchored claim without a "
                                   "population entry")
        else:
            raise ClaimRefused(f"{c['id']}: unknown kind {c['kind']!r}")


def build_ledger(root: Path, repo_dir: Path = REPO,
                 claims: list[dict] | None = None) -> dict:
    claims = CLAIMS if claims is None else claims
    gate_claims(claims)
    gate_population_routes()
    srcs = load_sources(repo_dir)
    wallet = manifest_gate_wallet_ledger(srcs, root)

    def extract(source: str, locator: str):
        return wallet[locator] if source == "wallet_ledger" \
            else jpath(srcs[source], locator)

    # population cardinalities reconcile against their defining locators
    for pop, (src, loc, expected) in POPULATION_DEFINITIONS.items():
        got = extract(src, loc)
        if got != expected:
            raise ClaimRefused(
                f"population {pop}: {src}:{loc} = {got!r} != {expected}")

    entries = []
    pop_of: dict[str, str] = {}
    for c in claims:
        e = {"claim_id": c["id"], "kind": c["kind"], "status": c["status"]}
        if c["kind"] == "synthesis":
            e["text"] = c["text"]
            e["depends_on_claim_ids"] = c["depends_on_claim_ids"]
            e["source_artifact"] = None
            entries.append(e)
            continue
        if c["kind"] in ("numeric", "verbatim"):
            src = c["source"]
            derived_status = SOURCE_STATUS[src]
            if c["status"] != derived_status:
                raise ClaimRefused(
                    f"{c['id']}: status {c['status']!r} != source-derived "
                    f"{derived_status!r}")
            e["population"] = derive_population(src, c["locator"])
            value = extract(src, c["locator"])
            if value != c["expect"]:
                raise ClaimRefused(
                    f"{c['id']}: extracted {value!r} != expected {c['expect']!r}")
            if "crosscheck" in c:
                num = extract(src, c["crosscheck"][0])
                den = extract(src, c["crosscheck"][1])
                pct = (Decimal(num) / Decimal(den) * 100).quantize(Decimal("0.1"))
                if float(pct) != value:
                    raise ClaimRefused(
                        f"{c['id']}: {num}/{den} -> {pct}% != {value}")
            e["value"] = value
            e["source_locator"] = c["locator"]
            if c["kind"] == "numeric":
                # QMS #55 finding 1: a numeric claim's value must BE a
                # quantity, and its basis must come from the closed enum
                if not _quantitative(value):
                    raise ClaimRefused(
                        f"{c['id']}: kind=numeric but value is not "
                        f"quantitative: {value!r}")
                if c.get("basis") not in BASIS_VOCAB:
                    raise ClaimRefused(
                        f"{c['id']}: basis {c.get('basis')!r} not in "
                        f"{sorted(BASIS_VOCAB)}")
                e["basis"] = c["basis"]
                e["rounding"] = c["rounding"]
                if "n_from" in c:
                    parent = extract(src, c["n_from"])
                    e["n_windows"] = parent["n_windows"]
                    e["n_observations"] = parent["n_observations"]
                if "n_win_from" in c:
                    e["n_windows"] = extract(src, c["n_win_from"])
                if "n_obs_from" in c:
                    e["n_observations"] = extract(src, c["n_obs_from"])
                # per-window statistics: each window contributes exactly one
                # observation, so the observation denominator equals the
                # window denominator when not separately sourced
                if c["basis"] == "per_window" and "n_windows" in e \
                        and "n_observations" not in e:
                    e["n_observations"] = e["n_windows"]
            else:                            # verbatim: exact text field
                if not isinstance(value, str):
                    raise ClaimRefused(
                        f"{c['id']}: kind=verbatim requires a string field")
        else:                                # qualitative, anchored
            src = c["source"]
            text = srcs[src]
            anchor = c["anchor"]
            n_hits = text.count(anchor)
            if n_hits != 1:
                raise ClaimRefused(
                    f"{c['id']}: anchor occurs {n_hits}x in {src} (need 1)")
            recon_status, witness, window = STATUS_RECONCILIATION[c["id"]]
            if c["status"] != recon_status:
                raise ClaimRefused(
                    f"{c['id']}: status {c['status']!r} != reconciled "
                    f"{recon_status!r}")
            i = text.find(anchor)
            neighborhood = text[max(0, i - window): i + len(anchor) + window]
            if witness not in neighborhood:
                raise ClaimRefused(
                    f"{c['id']}: status witness {witness!r} not within "
                    f"{window} chars of the anchor")
            e["population"] = ANCHORED_POPULATIONS[c["id"]]
            e["text"] = c["text"]
            e["source_locator"] = {"anchor": anchor, "status_witness": witness}
            if "depends_on_claim_ids" in c:
                e["depends_on_claim_ids"] = c["depends_on_claim_ids"]
        e["source_artifact"] = (WALLET_LEDGER_MANIFEST_PATH
                                if c["source"] == "wallet_ledger"
                                else SOURCES[c["source"]]["path"])
        if e["population"] not in POPULATIONS:
            raise ClaimRefused(f"{c['id']}: unknown population")
        if e["population"] == "MARCH_WALLET_ANALYTICAL_FILLS_368937":
            e["n_windows"] = None            # unknown by design (QMS #53 am. 1)
        if "note" in c:
            e["note"] = c["note"]
        pop_of[c["id"]] = e["population"]
        entries.append(e)

    # synthesis population DERIVED from dependencies (QMS #54 finding 2):
    # one distinct non-documented dependency population -> that population;
    # otherwise cross-population.
    for e in entries:
        if e["kind"] != "synthesis":
            continue
        dep_pops = {pop_of[d] for d in e["depends_on_claim_ids"]
                    if d in pop_of and pop_of[d] != "DOCUMENTED_SOURCE"}
        e["population"] = (dep_pops.pop() if len(dep_pops) == 1
                           else "CROSS_POPULATION_SYNTHESIS")

    return {
        "population_vocabulary": sorted(POPULATIONS),
        "population_definitions": {
            p: {"source": s, "locator": l, "cardinality": v}
            for p, (s, l, v) in sorted(POPULATION_DEFINITIONS.items())},
        "population_rule": ("every empirical claim is single-population, "
                            "derived from its source locator; no "
                            "co-occurrence or causal inference across "
                            "populations; synthesis populations derive from "
                            "their dependencies"),
        "claims": entries,
        "sources": {k: dict(v) for k, v in SOURCES.items()},
        "wallet_ledger_gate": {
            "path": WALLET_LEDGER_MANIFEST_PATH,
            "gated_against": "parsed certified v0.8 input_identity_manifest",
            "manifest_entry": wallet["manifest_entry"]},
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
          f"({', '.join(f'{k}={v}' for k, v in sorted(kinds.items()))}); all "
          "pin, manifest, population, status, anchor, dependency, schema, "
          "and value gates passed")


if __name__ == "__main__":
    main()
