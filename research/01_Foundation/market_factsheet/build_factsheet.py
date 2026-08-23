"""Market factsheet builder — task 4, slice S1 (QMS #62 approved design).

Authority chain (QMS #61/#62 ruling): spec v0.8 + its two manifests >
v0.7 (fee removal) > v0.6 (analytical population, denominators) > v0.5
(D8 procedure, QMS #4 rulings) > v0.4 (F9/F10 detail, output packaging,
CLI). Later amendments override earlier text; the manifest controls
identities/schema; textual specifications control computation semantics;
a genuine conflict stops this arc for a contract amendment.

S1 SCOPE (only): the contract/manifest loader and closed-identity
expander; input-identity verification — ALL 11 pinned files are
byte-counted and sha256-hashed BEFORE any file is parsed or ingested
(QMS #62 clarification 1); D1 ingestion (last-wins dedup, nominal-window
analytical population, every v0.8 D1 gate); D2 as a RE-DERIVED EQUALITY
gate (the zero-BOOK m15 window set is derived from the pinned roster and
tape and must equal the frozen ten-element set exactly — QMS #62
clarification 2, never a mere hard-coded filter); and the f08 identities
computable at this stage. Inherited F8 distinctions are preserved
(clarification 3): tape headline and D1 gates are runtime gates here;
full-D1 D5 counts are S2 ingestion diagnostics; analytical-population
invalid-driver counts are S2 runtime gates — S1 never compares full-D1
counts against analytical gates.

S1 CREATES NO PROJECT OUTPUT ARTIFACT (no partial CSVs, no partial gate
outputs — the no-partial-output convention; the Python interpreter's own
ignored __pycache__ is the only disk side effect). Run as a script it
prints the S1 verification record. Outputs, report, and navigation updates arrive only
at S5 per the frozen packaging (outputs/csv/f{NN}_m15.csv,
outputs/factsheet_m15.md, CLI --root/--market, RFC 4180 rules).

Usage:  python build_factsheet.py --root <POLYBOT_ROOT> --market m15
        (--market m5 refuses: struck by the v0.8 override)
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
CONTRACT_DIR = HERE.parent / "measurement_contract"

DURATION_M15 = 900
TAPE_RELPATH = "data/overlap_data_complete/event_tape_full.csv.gz"
ROSTER_RELPATH = "data/overlap_data_complete/window_index.csv"

# --- frozen gate values (v0.8 consolidated m15 gate table) ------------------
D1_GATES_M15 = {
    "full_dedup_snapshots": 379_050,
    "duplicate_keys": 177_667,
    "excess_rows": 450_008,
    "pre_start_rows": 0,
    "post_end_rows": 6_054,
    "post_end_windows": 428,
    "post_end_max_lateness_s": 30,
    "analytical_snapshots": 372_996,
}

# --- the 11 frozen input paths (completeness gate: exactly these,
# distinct — QMS #63 finding 2) ---------------------------------------------
EXPECTED_INPUT_PATHS = frozenset({
    "data/overlap_data_complete/event_tape_full.csv.gz",
    "data/overlap_data_complete/window_index.csv",
    "data/overlap_data_complete/his_token_usdc_ledger_overlap_q7690216.csv",
    "data/overlap_data_complete/true_per_window_ledger.csv",
    "data/overlap_data/outcomes.csv",
    "data/overlap_data/ctf_per_condition.csv",
    "data/overlap_data/ctf_redeem.csv",
    "data/dune_0x8dxd_15min_backfill.csv",
    "data/overlap_data/m15_book_overlap.csv.gz",
    "data/overlap_data_complete/completeness_audit_all_overlap_windows.csv",
    "v10/window_regime9_2026-06-21.csv",
})

# --- frozen normative manifest schema (QMS #63 finding 3) -------------------
EXPECTED_CSV_COLUMNS = ["family", "market", "metric", "segment_axis",
                        "segment", "statistic", "basis", "variant", "leg",
                        "side", "unit", "status", "value", "n_windows",
                        "n_observations", "undefined_replicates",
                        "ci_lo", "ci_hi"]
EXPECTED_PRIMARY_KEY = ["family", "market", "metric", "segment_axis",
                        "segment", "statistic", "basis", "variant", "leg",
                        "side"]

# --- frozen m15 per-market tape population (F8 semantics under v0.8;
# QMS #63 finding 1) ---------------------------------------------------------
M15_TAPE_GATES = {
    "m15_book_rows": 829_058,
    "m15_buy_rows": 80_239,
    "m15_sell_rows": 66_706,
    "m15_window_rows": 478,
    "m15_tape_rows": 976_481,
}

# --- frozen whole-tape INGESTION diagnostics (DATA_AUDIT §2; input-file
# integrity checks, NEVER normative F8 outputs under v0.8) -------------------
TAPE_HEADLINE_GATES = {
    "data_rows": 2_078_931,
    "book_rows": 1_631_536,
    "buy_rows": 249_617,
    "sell_rows": 195_980,
    "window_rows": 1_798,
    "m15_windows": 478,
    "m5_windows": 1_320,
}

# --- frozen D2 exclusion set (DATA_AUDIT §3). The gate RE-DERIVES the
# zero-BOOK window set from roster and tape and requires exact equality
# with this list — filtering against it without re-derivation is forbidden.
D2_FROZEN_EXCLUSION_M15 = frozenset({
    1772460000, 1772561700, 1772562600, 1772643600, 1772644500,
    1773346500, 1773743400, 1774134000, 1774134900, 1774135800,
})

# --- the QMS #37-verified closed-structure identity count under v0.8 --------
CLOSED_IDENTITY_COUNT_V08 = 8_116

RULE_AXES = {"spread_bin", "prob_transition"}


class FactsheetRefused(RuntimeError):
    """A contract, pin, or gate check failed; the build stops."""


def _exact_int(value: str, what: str) -> int:
    """Exact integral parse — fractional, nonfinite, or malformed values
    refuse (silent flooring is incompatible with an exact last-wins
    identity; QMS #63)."""
    v = value.strip()
    try:
        return int(v)
    except ValueError:
        pass
    try:
        from decimal import Decimal
        d = Decimal(v)
        if d.is_finite() and d == int(d):
            return int(d)
    except Exception:
        pass
    raise FactsheetRefused(f"{what}: non-integral value {value!r}")


# ---------------------------------------------------------------------------
# Contract loading and closed-identity expansion
# ---------------------------------------------------------------------------

def load_manifests(contract_dir: Path = CONTRACT_DIR) -> tuple[dict, dict]:
    out = json.loads((contract_dir / "output_identifier_manifest.json")
                     .read_text(encoding="utf-8"))
    inp = json.loads((contract_dir / "input_identity_manifest.json")
                     .read_text(encoding="utf-8"))
    for name, m, artifact in (("output", out, "output_identifier_manifest"),
                              ("input", inp, "input_identity_manifest")):
        if m.get("spec_version") != "v0_8":
            raise FactsheetRefused(
                f"{name} manifest spec_version {m.get('spec_version')!r} != v0_8")
        if m.get("artifact") != artifact:
            raise FactsheetRefused(
                f"{name} manifest artifact {m.get('artifact')!r} != {artifact!r}")
        if m.get("normative") is not True:
            raise FactsheetRefused(f"{name} manifest is not marked normative")
    if out["csv_columns"] != EXPECTED_CSV_COLUMNS:
        raise FactsheetRefused("output manifest csv_columns != the frozen "
                               "18-column schema (order-sensitive)")
    if out["primary_key"] != EXPECTED_PRIMARY_KEY:
        raise FactsheetRefused("output manifest primary_key != the frozen "
                               "ordered 10-column key")
    if out["vocabularies"]["market"] != ["m15"]:
        raise FactsheetRefused("output manifest market vocabulary != ['m15']")
    return out, inp


def expand_closed_identities(out_manifest: dict) -> list[tuple]:
    """The full closed-structure identity expansion (rule axes excluded —
    they are data-dependent and gated at S5). Tuple order = the manifest's
    10 primary-key columns."""
    axes_def = out_manifest["segment_axes"]
    stat_sets = out_manifest["stat_sets"]
    rows = []
    for family, fd in out_manifest["families"].items():
        fam_markets = fd["markets"]
        for metric, md in fd["metrics"].items():
            markets = md.get("markets", fam_markets)
            stats = stat_sets[md["stats"]]
            for market in markets:
                for axis in md["axes"]:
                    ad = axes_def[axis]
                    if axis in RULE_AXES or ad["kind"] == "rule":
                        continue
                    if ad["kind"] == "closed":
                        segments = ad["segments"]
                    elif ad["kind"] == "closed_per_market":
                        segments = ad["segments"][market]
                    else:
                        raise FactsheetRefused(
                            f"unknown axis kind {ad['kind']!r} for {axis}")
                    for segment in segments:
                        for statistic in stats:
                            for basis in md["bases"]:
                                for variant in md["variants"]:
                                    for leg in md["legs"]:
                                        for side in md["sides"]:
                                            rows.append((family, market,
                                                         metric, axis,
                                                         segment, statistic,
                                                         basis, variant,
                                                         leg, side))
    if len(rows) != len(set(rows)):
        raise FactsheetRefused("closed identity expansion is not unique")
    if len(rows) != CLOSED_IDENTITY_COUNT_V08:
        raise FactsheetRefused(
            f"closed identity expansion {len(rows)} != the QMS #37-verified "
            f"{CLOSED_IDENTITY_COUNT_V08}")
    return sorted(rows)


# ---------------------------------------------------------------------------
# Input-identity verification: hash EVERYTHING before parsing ANYTHING
# ---------------------------------------------------------------------------

def verify_inputs(inp_manifest: dict, root: Path) -> int:
    """Every pinned file is byte-counted and sha256-hashed here, before any
    input is parsed or ingested anywhere in the build. The manifest must
    carry EXACTLY the 11 frozen distinct paths (QMS #63 finding 2); size
    and hash are checked independently on every file; all mismatches are
    collected and reported together; any failure refuses the build."""
    entries = inp_manifest if isinstance(inp_manifest, list) \
        else inp_manifest["inputs"]
    paths = [ent["path"] for ent in entries]
    if sorted(set(paths)) != sorted(EXPECTED_INPUT_PATHS) or \
            len(paths) != len(EXPECTED_INPUT_PATHS):
        raise FactsheetRefused(
            "input manifest completeness gate: expected exactly the 11 "
            f"frozen distinct paths; missing "
            f"{sorted(EXPECTED_INPUT_PATHS - set(paths))}, unexpected "
            f"{sorted(set(paths) - EXPECTED_INPUT_PATHS)}, "
            f"{len(paths)} entries")
    failures = []
    for ent in entries:
        p = root / ent["path"]
        if not p.is_file():
            failures.append(f"{ent['path']}: missing")
            continue
        raw = p.read_bytes()
        if len(raw) != ent["bytes"]:
            failures.append(
                f"{ent['path']}: {len(raw)} bytes != {ent['bytes']}")
        if hashlib.sha256(raw).hexdigest() != ent["sha256"]:
            failures.append(f"{ent['path']}: sha256 mismatch")
    if failures:
        raise FactsheetRefused("input identity gate: " + "; ".join(failures))
    return len(entries)


# ---------------------------------------------------------------------------
# D1 — tape ingestion, last-wins dedup, analytical population, frozen gates
# ---------------------------------------------------------------------------

def d1_ingest(root: Path, tape_relpath: str = TAPE_RELPATH,
              headline_gates: dict = TAPE_HEADLINE_GATES,
              d1_gates: dict = D1_GATES_M15,
              m15_gates: dict = M15_TAPE_GATES) -> dict:
    """Single streaming pass over the tape. Headline counts cover the whole
    tape (all markets — ingestion gates); dedup and the analytical
    population are m15-only under the v0.8 override. Every gate defaults
    to its frozen production value; fixture tests may pass their own
    expected values, but a gate always runs."""
    counts = {"data_rows": 0, "book_rows": 0, "buy_rows": 0,
              "sell_rows": 0, "window_rows": 0}
    m15 = {"m15_book_rows": 0, "m15_buy_rows": 0, "m15_sell_rows": 0,
           "m15_window_rows": 0}
    m15_window_rows, m5_window_rows = set(), set()
    from decimal import Decimal, InvalidOperation
    key_counts: Counter = Counter()
    last_by_key: dict[tuple[int, int], dict] = {}
    side_counts: Counter = Counter()      # (window_ts, side) fill-row counts
    m15_window_tape_rows: list = []       # m15 WINDOW rows (F10 recon)
    fill_usd_sum = Decimal(0)             # m15 BUY+SELL usd (F10 recon)

    def _fill_usd(row):
        try:
            u = Decimal(row["usd"])
        except (InvalidOperation, KeyError):
            raise FactsheetRefused(
                f"tape integrity: unparseable usd on a "
                f"{row.get('etype')} row in window {row.get('window_ts')}")
        if not u.is_finite():
            raise FactsheetRefused(
                f"tape integrity: non-finite usd on a "
                f"{row.get('etype')} row in window {row.get('window_ts')}")
        return u
    with gzip.open(root / tape_relpath, "rt", encoding="utf-8",
                   newline="") as fh:
        for row in csv.DictReader(fh):
            counts["data_rows"] += 1
            et = row["etype"]
            is_m15 = row["market"] == "m15"
            if et == "BOOK":
                counts["book_rows"] += 1
                if is_m15:
                    m15["m15_book_rows"] += 1
                    key = (_exact_int(row["window_ts"], "window_ts"),
                           _exact_int(row["ts_unix"], "ts_unix"))
                    key_counts[key] += 1
                    last_by_key[key] = row     # last row in file order wins
            elif et == "BUY":
                counts["buy_rows"] += 1
                if is_m15:
                    m15["m15_buy_rows"] += 1
                    side_counts[(_exact_int(row["window_ts"], "window_ts"),
                                 "buy")] += 1
                    fill_usd_sum += _fill_usd(row)
            elif et == "SELL":
                counts["sell_rows"] += 1
                if is_m15:
                    m15["m15_sell_rows"] += 1
                    side_counts[(_exact_int(row["window_ts"], "window_ts"),
                                 "sell")] += 1
                    fill_usd_sum += _fill_usd(row)
            elif et == "WINDOW":
                counts["window_rows"] += 1
                if is_m15:
                    m15["m15_window_rows"] += 1
                    m15_window_tape_rows.append(row)
                (m15_window_rows if is_m15
                 else m5_window_rows).add(_exact_int(row["window_ts"],
                                                     "window_ts"))
    observed_headline = {**counts, "m15_windows": len(m15_window_rows),
                         "m5_windows": len(m5_window_rows)}
    for k, expect in headline_gates.items():
        if observed_headline[k] != expect:
            raise FactsheetRefused(
                f"tape headline gate {k}: {observed_headline[k]} != {expect}")
    observed_m15 = {**m15, "m15_tape_rows": sum(m15.values())}
    for k, expect in m15_gates.items():
        if observed_m15[k] != expect:
            raise FactsheetRefused(
                f"m15 tape gate {k}: {observed_m15[k]} != {expect}")

    full_dedup = len(last_by_key)
    duplicate_keys = sum(1 for c in key_counts.values() if c > 1)
    excess_rows = m15["m15_book_rows"] - full_dedup
    pre_start, post_end, post_end_windows, max_late = 0, 0, set(), 0
    analytical = []
    for (wts, ts), row in last_by_key.items():
        if ts < wts:
            pre_start += 1
        elif ts > wts + DURATION_M15:
            post_end += 1
            post_end_windows.add(wts)
            max_late = max(max_late, ts - (wts + DURATION_M15))
        else:
            analytical.append(row)
    observed = {
        "full_dedup_snapshots": full_dedup,
        "duplicate_keys": duplicate_keys,
        "excess_rows": excess_rows,
        "pre_start_rows": pre_start,
        "post_end_rows": post_end,
        "post_end_windows": len(post_end_windows),
        "post_end_max_lateness_s": max_late,
        "analytical_snapshots": len(analytical),
    }
    for k, expect in d1_gates.items():
        if observed[k] != expect:
            raise FactsheetRefused(f"D1 gate {k}: {observed[k]} != {expect}")
    return {"headline": observed_headline, "m15_tape": observed_m15,
            "d1": observed, "analytical_rows": analytical,
            "full_dedup_rows": list(last_by_key.values()),
            "m15_book_window_set": {k[0] for k in last_by_key},
            "m15_fill_side_counts": dict(side_counts),
            "m15_fill_usd_sum": fill_usd_sum,
            "m15_window_tape_rows": m15_window_tape_rows}


# ---------------------------------------------------------------------------
# D2 — the book-window exclusion list as a RE-DERIVED equality gate
# ---------------------------------------------------------------------------

def d2_exclusion(root: Path, m15_book_window_set: set,
                 roster_relpath: str = ROSTER_RELPATH,
                 frozen: frozenset = D2_FROZEN_EXCLUSION_M15) -> frozenset:
    """Derive the zero-BOOK m15 window set = (roster m15 windows) minus
    (windows with >=1 BOOK row in the tape); require exact set equality
    with the frozen ten-element list. Book-dependent metrics exclude this
    set; fill/economics metrics keep all windows (D2)."""
    roster = set()
    with open(root / roster_relpath, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["market"] == "m15":
                roster.add(int(row["window_ts"]))
    derived = frozenset(roster - m15_book_window_set)
    if derived != frozen:
        raise FactsheetRefused(
            "D2 equality gate: derived zero-BOOK set "
            f"missing {sorted(frozen - derived)}, "
            f"extra {sorted(derived - frozen)}")
    return derived


# ---------------------------------------------------------------------------
# S1 orchestration (no project output artifact; returns the record)
# ---------------------------------------------------------------------------

def s1_run(root: Path, contract_dir: Path = CONTRACT_DIR) -> dict:
    out_manifest, inp_manifest = load_manifests(contract_dir)
    identities = expand_closed_identities(out_manifest)
    n_inputs = verify_inputs(inp_manifest, root)   # ALL pins before ANY parse
    d1 = d1_ingest(root)
    d2 = d2_exclusion(root, d1["m15_book_window_set"])
    return {
        "closed_identity_count": len(identities),
        # F8 identities are m15-scoped under the v0.8 override (QMS #63
        # finding 1): the tape population is the m15 row set, never the
        # whole file or m5 values.
        "f08_computable_now": {
            "input_files_present_count": n_inputs,
            "tape_row_count": d1["m15_tape"]["m15_tape_rows"],
            "snapshot_count": d1["d1"]["full_dedup_snapshots"],
            "dup_key_count": d1["d1"]["duplicate_keys"],
            "excess_row_count": d1["d1"]["excess_rows"],
            "analytical_snapshot_count": d1["d1"]["analytical_snapshots"],
            "pre_start_row_count": d1["d1"]["pre_start_rows"],
            "post_end_row_count": d1["d1"]["post_end_rows"],
            "post_end_window_count": d1["d1"]["post_end_windows"],
        },
        "m15_tape_population": d1["m15_tape"],
        "whole_tape_ingestion_diagnostics": d1["headline"],
        "d1_gates": d1["d1"],
        "d2_excluded_window_count": len(d2),
    }


# ===========================================================================
# SLICE S2 — D3–D7 state machinery; f07 FIRST (terciles feed vol_tercile),
# then f01/f02/f05/f06 (QMS #62 approved boundaries). No output artifact.
# ===========================================================================

# F6 invalid-driver gates on the ANALYTICAL population (v0.8 table) — runtime
# gates, never compared against the full-D1 diagnostics below.
F6_ANALYTICAL_GATES_M15 = {
    "up_invalid": 29_293, "dn_invalid": 29_285,
    "neither_leg_valid_count": 29_264, "not_both_legs_valid_count": 29_314,
}
# Full-D1 four-way D5 counts (v0.8 table) — labeled INGESTION DIAGNOSTICS.
FULL_D1_D5_DIAGNOSTICS_M15 = {
    "up_invalid": 35_344, "dn_invalid": 35_336,
    "neither_leg_valid_count": 35_315, "not_both_legs_valid_count": 35_365,
}
F7_RETENTION_GATE_M15 = 465          # of the 468 book-bearing windows
F5_UPDATES_UNDEFINED_GATE = 0
F7_MIN_RETURNS = 30

TTR_EDGES_M15 = (12.0, 9.0, 6.0, 3.0)
TTR_SEGMENTS_M15 = ("12_15", "9_12", "6_9", "3_6", "0_3")
PROB_SEGMENTS = ("p00_05", "p05_20", "p20_40", "p40_60",
                 "p60_80", "p80_95", "p95_100")
F6_CAPS = (1, 5, 10, 60)             # seconds; primary 5
GAP_THRESHOLDS = (5, 10, 30, 60)     # seconds


def _price_milli(value: str):
    """Exact D5 price parse: a NON-EMPTY string must be a finite Decimal in
    [0, 1] on the 0.001 grid -> integer thousandths; '' -> None (missing);
    anything else -> 'refused'."""
    if value is None or value == "":
        return None
    from decimal import Decimal, InvalidOperation
    try:
        d = Decimal(value.strip())
    except InvalidOperation:
        return "refused"
    if not d.is_finite() or d < 0 or d > 1:
        return "refused"
    m = d * 1000
    if m != int(m):
        return "refused"
    return int(m)


def classify_leg(bid_str: str, ask_str: str):
    """D5 (frozen precedence): integrity_refused -> missing -> boundary ->
    crossed -> valid. Returns (class, bid_milli_or_None, ask_milli_or_None);
    mills are returned only for class 'valid'."""
    b, a = _price_milli(bid_str), _price_milli(ask_str)
    if b == "refused" or a == "refused":
        return "integrity_refused", None, None
    if b is None or a is None:
        return "missing", None, None
    if b == 0 or a == 1000:
        return "boundary", None, None
    if b > a:
        return "crossed", None, None
    return "valid", b, a


def d5_classify(rows: list) -> dict:
    """Classify both legs of every row. Returns per-row states, the
    four-way counts (invalid = any class other than 'valid'), and the
    full per-leg class partition, gated to sum to the row count."""
    states = []
    up_invalid = dn_invalid = neither = not_both = 0
    class_counts = {"up": Counter(), "dn": Counter()}
    for row in rows:
        u_cls, ub, ua = classify_leg(row["up_bid"], row["up_ask"])
        d_cls, db, da = classify_leg(row["dn_bid"], row["dn_ask"])
        class_counts["up"][u_cls] += 1
        class_counts["dn"][d_cls] += 1
        u_ok, d_ok = u_cls == "valid", d_cls == "valid"
        up_invalid += not u_ok
        dn_invalid += not d_ok
        neither += (not u_ok) and (not d_ok)
        not_both += not (u_ok and d_ok)
        states.append((row, u_cls, ub, ua, d_cls, db, da))
    for leg in ("up", "dn"):
        if sum(class_counts[leg].values()) != len(rows):
            raise FactsheetRefused(
                f"D5 partition gate: {leg} class counts do not sum to "
                f"{len(rows)}")
    return {"states": states,
            "counts": {"up_invalid": up_invalid, "dn_invalid": dn_invalid,
                       "neither_leg_valid_count": neither,
                       "not_both_legs_valid_count": not_both},
            "class_counts": {
                leg: {"d5_integrity_refused_count": cc["integrity_refused"],
                      "d5_missing_count": cc["missing"],
                      "d5_boundary_count": cc["boundary"],
                      "d5_crossed_count": cc["crossed"],
                      "d5_two_sided_valid_count": cc["valid"],
                      "leg_invalid_count": len(rows) - cc["valid"]}
                for leg, cc in class_counts.items()}}


def _ttr_segment(mins_left_str: str):
    """D7 time-to-resolution quintile; out-of-range -> None (refused,
    counted by the caller)."""
    import math
    try:
        m = float(mins_left_str)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(m) or m < 0 or m > DURATION_M15 / 60:
        return None
    e = TTR_EDGES_M15
    if m > e[0]:
        return TTR_SEGMENTS_M15[0]
    if m > e[1]:
        return TTR_SEGMENTS_M15[1]
    if m > e[2]:
        return TTR_SEGMENTS_M15[2]
    if m > e[3]:
        return TTR_SEGMENTS_M15[3]
    return TTR_SEGMENTS_M15[4]


def _prob_segment(mid_milli_x2: int) -> str:
    """Probability band from 2*mid in mills (avoids fractions): band edges
    100/400/800/1200/1600/1900 correspond to 0.05/0.20/0.40/0.60/0.80/0.95."""
    m2 = mid_milli_x2
    if m2 < 100:
        return "p00_05"
    if m2 < 400:
        return "p05_20"
    if m2 < 800:
        return "p20_40"
    if m2 < 1200:
        return "p40_60"
    if m2 < 1600:
        return "p60_80"
    if m2 < 1900:
        return "p80_95"
    return "p95_100"


def _hazen_quantile_uniform(sorted_vals: list, q: float) -> float:
    """Hazen quantile with uniform weights (QMS #62 clarification 5): plot
    positions (i - 0.5)/n, linear interpolation, clamped."""
    n = len(sorted_vals)
    if n == 0:
        raise FactsheetRefused("Hazen quantile of an empty set")
    pos = [(i + 0.5) / n for i in range(n)]
    if q <= pos[0]:
        return float(sorted_vals[0])
    if q >= pos[-1]:
        return float(sorted_vals[-1])
    for i in range(1, n):
        if q <= pos[i]:
            frac = (q - pos[i - 1]) / (pos[i] - pos[i - 1])
            return float(sorted_vals[i - 1]
                         + frac * (sorted_vals[i] - sorted_vals[i - 1]))
    return float(sorted_vals[-1])


# Frozen regime segment encodings — mirror the v0_8 output manifest's
# closed segment_axes; s2_run cross-checks these against the loaded
# manifest so the constants cannot drift from the contract.
REGIME_AXIS_SEGMENTS = {
    "regime_early": ("range", "trend", "whip"),
    "regime_late": ("range", "trend", "whip"),
    "regime_bracket": ("range__range", "range__trend", "range__whip",
                       "trend__range", "trend__trend", "trend__whip",
                       "whip__range", "whip__trend", "whip__whip"),
}


def _regime_segment(axis: str, raw: str) -> str:
    """Normalize a regime-file value to the manifest encoding (lowercase,
    '->' -> '__') and domain-gate it against the closed axis."""
    seg = raw.strip().lower().replace("->", "__")
    if seg not in REGIME_AXIS_SEGMENTS[axis]:
        raise FactsheetRefused(
            f"F7 regime domain gate: {axis} value {raw!r} normalizes to "
            f"{seg!r}, not in the closed segment set")
    return seg


def f07_compute(analytical_by_window: dict, root: Path,
                roster_relpath: str = ROSTER_RELPATH,
                regime_relpath: str = "v10/window_regime9_2026-06-21.csv",
                retention_gate: int = F7_RETENTION_GATE_M15) -> dict:
    """F7: per-window 1-second BTC realized volatility, tercile cuts over
    retained windows (QMS #66 R1 ratified: the cut points use the Hazen
    operator with uniform weights at q=1/3, 2/3; 'boundaries -> lower'
    assigns rv == cut to the lower tercile), and the regime-file
    reconciliation gates (v0.5 F7). Every non-empty btc in the analytical
    population is validated BEFORE return construction (QMS #66 R2)."""
    import math
    rv_by_window = {}
    for wts, rows in analytical_by_window.items():
        rows_sorted = sorted(rows, key=lambda r: _exact_int(r["ts_unix"], "ts"))
        btc_val = []
        for r in rows_sorted:
            if not r["btc"]:
                btc_val.append(None)
                continue
            try:
                p = float(r["btc"])
            except ValueError:
                raise FactsheetRefused(
                    f"F7 btc integrity: unparseable non-empty btc in "
                    f"window {wts}")
            if not (math.isfinite(p) and p > 0):
                raise FactsheetRefused(
                    f"F7 btc integrity: non-positive or non-finite btc "
                    f"in window {wts}")
            btc_val.append(p)
        rets = []
        for i in range(len(rows_sorted) - 1):
            ta = _exact_int(rows_sorted[i]["ts_unix"], "ts")
            tb = _exact_int(rows_sorted[i + 1]["ts_unix"], "ts")
            if tb - ta == 1 and btc_val[i] is not None \
                    and btc_val[i + 1] is not None:
                rets.append(math.log(btc_val[i + 1] / btc_val[i]))
        if len(rets) >= F7_MIN_RETURNS:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
            rv_by_window[wts] = math.sqrt(var)
    if len(rv_by_window) != retention_gate:
        raise FactsheetRefused(
            f"F7 retention gate: {len(rv_by_window)} retained windows != "
            f"{retention_gate}")
    vals = sorted(rv_by_window.values())
    lo = _hazen_quantile_uniform(vals, 1 / 3)
    hi = _hazen_quantile_uniform(vals, 2 / 3)
    tercile = {w: ("ter1" if rv <= lo else "ter2" if rv <= hi else "ter3")
               for w, rv in rv_by_window.items()}

    # regime reconciliation (v0.5 F7 gates)
    roster_q = {}
    with open(root / roster_relpath, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["market"] != "m15":
                continue
            w = _exact_int(row["window_ts"], "roster window_ts")
            if w in roster_q:
                raise FactsheetRefused(f"F7 roster uniqueness: {w} duplicated")
            roster_q[w] = row["question"]
    regime = {}
    with open(root / regime_relpath, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            w = _exact_int(row["window_ts"], "regime window_ts")
            if w in regime:
                raise FactsheetRefused(f"F7 regime uniqueness: {w} duplicated")
            # domain-gate ALL THREE fields for EVERY regime row at
            # ingestion, before any contribution filtering (QMS #67
            # finding 1) — out-of-roster and non-retained rows included
            regime[w] = {
                "question": row["question"],
                "early": _regime_segment("regime_early", row["early"]),
                "late": _regime_segment("regime_late", row["late"]),
                "bracket": _regime_segment("regime_bracket", row["bracket"]),
            }
    joined = {w: r for w, r in regime.items() if w in roster_q}
    for w, r in joined.items():
        if r["question"] != roster_q[w]:
            raise FactsheetRefused(
                f"F7 question gate: window {w} regime question != roster")
    recon = {
        "regime_rows_not_in_roster_count": len(regime) - len(joined),
        "roster_windows_without_regime_count":
            len(roster_q) - len(joined),
    }
    cross = {"regime_early": Counter(), "regime_late": Counter(),
             "regime_bracket": Counter()}
    for w, ter in tercile.items():
        if w in joined:
            r = joined[w]      # fields already normalized + domain-gated
            cross["regime_early"][(ter, r["early"])] += 1
            cross["regime_late"][(ter, r["late"])] += 1
            cross["regime_bracket"][(ter, r["bracket"])] += 1
    return {"rv_by_window": rv_by_window, "tercile_lo": lo, "tercile_hi": hi,
            "tercile_by_window": tercile,
            "tercile_window_counts": dict(Counter(tercile.values())),
            "regime_recon": recon,
            "regime_cross_counts": {
                axis: {f"{t}|{s}": n for (t, s), n in sorted(c.items())}
                for axis, c in cross.items()},
            "roster_m15_windows": frozenset(roster_q)}


def f0102_observations(d5_states: list, tercile_by_window: dict) -> dict:
    """f01/f02 per-leg spread observations over two-sided-valid analytical
    rows, with D7 segment tags; f02 shares and the spread-value histogram
    (rule-axis data, emitted at S5); the f02 all_prices_on_0p01_grid
    indicator over rows with BOTH legs valid, retained per (window, TTR)
    so S5 can produce both the pooled and the equal-window primary rows;
    the single legless d7_out_of_range_count (one per analytical row,
    regardless of leg validity — QMS #66 finding 2)."""
    obs = {"up": [], "dn": []}
    d7_out_of_range_count = 0
    hist = {"up": Counter(), "dn": Counter()}
    shares = {}
    grid_counts: dict = {}       # (window_ts, ttr_segment) -> [n_rows, n_on]
    for row, u_cls, ub, ua, d_cls, db, da in d5_states:
        wts = _exact_int(row["window_ts"], "window_ts")
        ttr = _ttr_segment(row["mins_left"])
        if ttr is None:
            d7_out_of_range_count += 1
        prob_seg = None
        if u_cls == "valid":
            prob_seg = _prob_segment(ub + ua)      # 2*mid in mills
        for leg, cls, b, a in (("up", u_cls, ub, ua), ("dn", d_cls, db, da)):
            if cls != "valid":
                continue
            sp = a - b
            obs[leg].append((wts, sp, ttr, prob_seg,
                             tercile_by_window.get(wts)))
            hist[leg][sp] += 1
        if u_cls == "valid" and d_cls == "valid":
            cell = grid_counts.setdefault((wts, ttr), [0, 0])
            cell[0] += 1
            if ub % 10 == 0 and ua % 10 == 0 and db % 10 == 0 and da % 10 == 0:
                cell[1] += 1
    for leg in ("up", "dn"):
        n = len(obs[leg])
        shares[leg] = {
            "n_valid_rows": n,
            "spread_eq_0p001_share": (sum(1 for o in obs[leg] if o[1] == 1) / n) if n else None,
            "spread_eq_0p010_share": (sum(1 for o in obs[leg] if o[1] == 10) / n) if n else None,
            "spread_le_0p010_share": (sum(1 for o in obs[leg] if o[1] <= 10) / n) if n else None,
            "spread_le_0p020_share": (sum(1 for o in obs[leg] if o[1] <= 20) / n) if n else None,
        }
    both_valid_rows = sum(c[0] for c in grid_counts.values())
    on_grid_rows = sum(c[1] for c in grid_counts.values())
    return {"obs": obs, "d7_out_of_range_count": d7_out_of_range_count,
            "spread_hist": {leg: dict(h) for leg, h in hist.items()},
            "shares": shares, "both_valid_rows": both_valid_rows,
            "on_grid_rows": on_grid_rows, "grid_counts": grid_counts}


def f05_compute(analytical_by_window: dict, raw_last_ts_by_window: dict,
                undefined_gate: int = F5_UPDATES_UNDEFINED_GATE) -> dict:
    """F5 per window: updates/min (undefined if < 2 snapshots — gated),
    gaps, coverage (v0.6 semantics incl. post-end overrun from the raw
    dedup stream), per-threshold exceedance and stale time share."""
    per_window = {}
    undefined = 0
    for wts, rows in analytical_by_window.items():
        ts = sorted(_exact_int(r["ts_unix"], "ts") for r in rows)
        n = len(ts)
        span = ts[-1] - ts[0]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        if n < 2:
            undefined += 1
            upm = None
        else:
            # dedup keys are distinct integer seconds, so n >= 2 => span >= 1
            upm = (n - 1) / (span / 60)
        w = {"n_snapshots": n, "observed_span_s": span, "gaps": gaps,
             "updates_per_min": upm,
             "coverage_first_gap_s": ts[0] - wts,
             # v0.6 formula (supersedes v0.5's unclamped form; identical on
             # any population passing D1, which bounds ts at the incl. end)
             "coverage_last_gap_s": max(0, (wts + DURATION_M15) - ts[-1]),
             "coverage_post_end_overrun_s":
                 max(0, raw_last_ts_by_window.get(wts, ts[-1])
                     - (wts + DURATION_M15))}
        for t in GAP_THRESHOLDS:
            exceed = sum(1 for g in gaps if g > t)
            w[f"gap_exceed_count_thr{t}"] = exceed
            w[f"gap_exceed_fraction_thr{t}"] = (exceed / len(gaps)) if gaps else None
            w[f"gap_exceed_rate_per_min_thr{t}"] = (exceed / (span / 60)) if span > 0 else None
            w[f"stale_time_share_thr{t}"] = (sum(max(0, g - t) for g in gaps) / span) if span > 0 else None
        per_window[wts] = w
    if undefined != undefined_gate:
        raise FactsheetRefused(
            f"F5 updates_per_min undefined windows {undefined} != "
            f"{undefined_gate}")
    return {"per_window": per_window,
            "updates_per_min_undefined_window_count": undefined}


def f06_compute(d5_states: list,
                gates: dict = F6_ANALYTICAL_GATES_M15) -> dict:
    """F6 time-in-state over inter-snapshot intervals (v0.5 frozen text):
    three dimensions (probability, up-spread, dn-spread); the first
    min(gap, cap) seconds enter the prior snapshot's state if it exists,
    else that dimension's UNOBSERVED_INVALID; the remainder is
    UNOBSERVED_STALE; caps 1/5/10/60 (primary 5). Exact-integer sum-to-one
    gates per window and dimension at every cap. Transitions: adjacent
    both-valid snapshots, state changes only."""
    counts = {"up_invalid": 0, "dn_invalid": 0,
              "neither_leg_valid_count": 0, "not_both_legs_valid_count": 0}
    by_window: dict = {}
    for row, u_cls, ub, ua, d_cls, db, da in d5_states:
        u_ok, d_ok = u_cls == "valid", d_cls == "valid"
        counts["up_invalid"] += not u_ok
        counts["dn_invalid"] += not d_ok
        counts["neither_leg_valid_count"] += (not u_ok) and (not d_ok)
        counts["not_both_legs_valid_count"] += not (u_ok and d_ok)
        wts = _exact_int(row["window_ts"], "window_ts")
        ts = _exact_int(row["ts_unix"], "ts")
        prob = _prob_segment(ub + ua) if u_ok else None
        up_sp = (ua - ub) if u_ok else None
        dn_sp = (da - db) if d_ok else None
        by_window.setdefault(wts, []).append((ts, prob, up_sp, dn_sp))
    for k, expect in gates.items():
        if counts[k] != expect:
            raise FactsheetRefused(
                f"F6 invalid-driver gate {k}: {counts[k]} != {expect}")

    dims = ("prob", "up_spread", "dn_spread")
    # per-window preservation (QMS #66 finding 5): S5's equal-window
    # primary basis needs per-window state/invalid/stale/span at every cap
    per_window: dict = {}
    transitions = {d: Counter() for d in dims}
    total_span = 0
    for wts, snaps in by_window.items():
        snaps.sort()
        w_span = snaps[-1][0] - snaps[0][0] if len(snaps) > 1 else 0
        total_span += w_span
        w_state = {cap: {d: Counter() for d in dims} for cap in F6_CAPS}
        w_invalid = {cap: {d: 0 for d in dims} for cap in F6_CAPS}
        w_stale = {cap: 0 for cap in F6_CAPS}
        for a, b in zip(snaps, snaps[1:]):
            gap = b[0] - a[0]
            states = {"prob": a[1], "up_spread": a[2], "dn_spread": a[3]}
            nxt = {"prob": b[1], "up_spread": b[2], "dn_spread": b[3]}
            for cap in F6_CAPS:
                head = min(gap, cap)
                for d in dims:
                    if states[d] is not None:
                        w_state[cap][d][states[d]] += head
                    else:
                        w_invalid[cap][d] += head
                w_stale[cap] += gap - head
            for d in dims:
                if states[d] is not None and nxt[d] is not None \
                        and states[d] != nxt[d]:
                    transitions[d][(states[d], nxt[d])] += 1
        # exact-integer sum-to-one gate, per window, dimension, and cap
        for cap in F6_CAPS:
            for d in dims:
                attributed = sum(w_state[cap][d].values()) + w_invalid[cap][d]
                if attributed + w_stale[cap] != w_span:
                    raise FactsheetRefused(
                        f"F6 sum-to-one gate: window {wts} cap {cap} dim "
                        f"{d}: {attributed} + {w_stale[cap]} != {w_span}")
        per_window[wts] = {
            "span_s": w_span,
            "state_time": {cap: {d: dict(c) for d, c in v.items()}
                           for cap, v in w_state.items()},
            "invalid_time": w_invalid, "stale_time": w_stale}
    # pooled totals derived from the preserved per-window values
    time_in_state: dict = {cap: {d: Counter() for d in dims}
                           for cap in F6_CAPS}
    invalid_time = {cap: {d: 0 for d in dims} for cap in F6_CAPS}
    stale_time = {cap: 0 for cap in F6_CAPS}
    for w in per_window.values():
        for cap in F6_CAPS:
            for d in dims:
                time_in_state[cap][d].update(w["state_time"][cap][d])
                invalid_time[cap][d] += w["invalid_time"][cap][d]
            stale_time[cap] += w["stale_time"][cap]
    return {"invalid_driver_counts": counts,
            "per_window": per_window,
            "time_in_state": {cap: {d: dict(c) for d, c in v.items()}
                              for cap, v in time_in_state.items()},
            "invalid_time": invalid_time, "stale_time": stale_time,
            "total_observed_span_s": total_span,
            "prob_transition_counts":
                {f"{a}->{b}": n
                 for (a, b), n in sorted(transitions["prob"].items())}}


def _s2_core(root: Path, contract_dir: Path = CONTRACT_DIR) -> tuple:
    """S2 orchestration: S1 first (unchanged gates), then D5 on both
    populations (full-D1 = ingestion diagnostics; analytical = runtime
    gates), f07 before any vol_tercile consumer, then f01/f02/f05/f06.
    No project output artifact is written. Returns (record, state);
    state carries the f07 result for later slices."""
    out_manifest, inp_manifest = load_manifests(contract_dir)
    identities = expand_closed_identities(out_manifest)
    # bind the frozen regime encodings to the contract: the manifest's
    # closed segment_axes must equal the in-code constants exactly
    for axis, segs in REGIME_AXIS_SEGMENTS.items():
        manifest_segs = tuple(out_manifest["segment_axes"][axis]["segments"])
        if manifest_segs != segs:
            raise FactsheetRefused(
                f"regime encoding drift: manifest {axis} segments "
                f"{manifest_segs} != frozen {segs}")
    n_inputs = verify_inputs(inp_manifest, root)
    d1 = d1_ingest(root)
    d2 = d2_exclusion(root, d1["m15_book_window_set"])

    # full-D1 D5 counts: labeled ingestion diagnostics, gated against their
    # OWN frozen values, never compared with the analytical gates
    full_d5 = d5_classify(d1["full_dedup_rows"])
    for k, expect in FULL_D1_D5_DIAGNOSTICS_M15.items():
        if full_d5["counts"][k] != expect:
            raise FactsheetRefused(
                f"full-D1 D5 ingestion diagnostic {k}: "
                f"{full_d5['counts'][k]} != {expect}")

    ana_d5 = d5_classify(d1["analytical_rows"])
    by_window: dict = {}
    for row in d1["analytical_rows"]:
        by_window.setdefault(_exact_int(row["window_ts"], "wts"),
                             []).append(row)
    raw_last_ts: dict = {}
    for row in d1["full_dedup_rows"]:
        w = _exact_int(row["window_ts"], "wts")
        t = _exact_int(row["ts_unix"], "ts")
        raw_last_ts[w] = max(raw_last_ts.get(w, t), t)

    f07 = f07_compute(by_window, root)
    f0102 = f0102_observations(ana_d5["states"], f07["tercile_by_window"])
    f05 = f05_compute(by_window, raw_last_ts)
    f06 = f06_compute(ana_d5["states"])

    record = {
        "s1": {
            "closed_identity_count": len(identities),
            "input_files_present_count": n_inputs,
            "d1_gates": d1["d1"], "m15_tape_population": d1["m15_tape"],
            "d2_excluded_window_count": len(d2),
        },
        "full_d1_d5_ingestion_diagnostics": full_d5["counts"],
        "d5_analytical_class_counts": ana_d5["class_counts"],
        "d7_out_of_range_count": f0102["d7_out_of_range_count"],
        "f06_invalid_driver_gates": f06["invalid_driver_counts"],
        "f07": {
            "retained_windows": len(f07["rv_by_window"]),
            "tercile_lo": f07["tercile_lo"], "tercile_hi": f07["tercile_hi"],
            "tercile_window_counts": f07["tercile_window_counts"],
            "regime_recon": f07["regime_recon"],
            "regime_cross_counts": f07["regime_cross_counts"],
        },
        "f01_f02": {
            "valid_rows": {leg: f0102["shares"][leg]["n_valid_rows"]
                           for leg in ("up", "dn")},
            "shares": f0102["shares"],
            "both_valid_rows": f0102["both_valid_rows"],
            "all_prices_on_0p01_grid_share":
                (f0102["on_grid_rows"] / f0102["both_valid_rows"]
                 if f0102["both_valid_rows"] else None),
            "grid_cells_preserved": len(f0102["grid_counts"]),
            "distinct_spread_values":
                {leg: len(f0102["spread_hist"][leg]) for leg in ("up", "dn")},
        },
        "f05": {
            "updates_per_min_undefined_window_count":
                f05["updates_per_min_undefined_window_count"],
            "windows": len(f05["per_window"]),
        },
        "f06_summary": {
            "total_observed_span_s": f06["total_observed_span_s"],
            "prob_transition_pairs": len(f06["prob_transition_counts"]),
            "stale_time_cap5_s": f06["stale_time"][5],
            "per_window_preserved": len(f06["per_window"]),
        },
    }
    return record, {"f07": f07, "f0102": f0102, "f05": f05, "f06": f06,
                    "d1": d1["d1"], "m15_tape": d1["m15_tape"],
                    "ana_d5_class_counts": ana_d5["class_counts"],
                    "ana_d5_counts": ana_d5["counts"],
                    "m15_fill_side_counts": d1["m15_fill_side_counts"],
                    "m15_fill_usd_sum": d1["m15_fill_usd_sum"],
                    "m15_window_tape_rows": d1["m15_window_tape_rows"]}


def s2_run(root: Path, contract_dir: Path = CONTRACT_DIR) -> dict:
    """The S2 verification record (unchanged from certification)."""
    return _s2_core(root, contract_dir)[0]


# ===========================================================================
# SLICE S3 — F3/F4 depth families, BOTH legs, on the m15 book-overlap file
# (QMS #62 boundaries): every source row directly (NO tape join, NO task-5
# dedup); four ladders validated independently in exact Decimal; the
# v0.6 nominal-window rule; new DOWN-side diagnostic counts are OUTPUT
# METRICS, never frozen expected-value gates. No output artifact.
# ===========================================================================

DEPTH_RELPATH = "data/overlap_data/m15_book_overlap.csv.gz"
DEPTH_BANDS = ("0.01", "0.03", "0.05")     # inclusive |price - best| <= d
LADDER_FIELDS = {
    ("up", "bid"): ("m15_up_depth_bids", "m15_up_bid"),
    ("up", "ask"): ("m15_up_depth_asks", "m15_up_ask"),
    ("dn", "bid"): ("m15_down_depth_bids", "m15_down_bid"),
    ("dn", "ask"): ("m15_down_depth_asks", "m15_down_ask"),
}


def _parse_ladder(text: str, tob_str: str, side: str) -> tuple:
    """Validate ONE ladder per the frozen F3 rules (v0.4/v0.5): JSON list
    of [price, size]; 0 < price < 1 on the 0.001 grid; size > 0; bids
    strictly descending / asks strictly ascending (which forbids duplicate
    prices); first level must equal the row's corresponding top-of-book
    price. Exact Decimal throughout — the JSON literals are parsed with
    parse_float=Decimal so no binary float ever touches a price. Returns
    (status, levels): status in {'absent', 'invalid', 'mismatch', 'ok'};
    levels is the [(price, size)] list only for 'ok'."""
    from decimal import Decimal, InvalidOperation
    if text is None or text.strip() in ("", "[]"):
        return "absent", None
    try:
        raw = json.loads(text, parse_float=Decimal, parse_int=Decimal)
    except (json.JSONDecodeError, ValueError):
        return "invalid", None
    if not isinstance(raw, list) or not raw:
        return "invalid", None
    levels = []
    for item in raw:
        if not (isinstance(item, list) and len(item) == 2):
            return "invalid", None
        p, s = item
        if not (isinstance(p, Decimal) and isinstance(s, Decimal)):
            return "invalid", None
        if not (p.is_finite() and s.is_finite()):
            return "invalid", None
        if not (0 < p < 1) or (p * 1000) != int(p * 1000):
            return "invalid", None
        if s <= 0:
            return "invalid", None
        levels.append((p, s))
    prices = [p for p, _ in levels]
    if side == "bid":
        ordered = all(a > b for a, b in zip(prices, prices[1:]))
    else:
        ordered = all(a < b for a, b in zip(prices, prices[1:]))
    if not ordered:
        return "invalid", None
    try:
        tob = (Decimal(tob_str.strip())
               if tob_str is not None and tob_str.strip() else None)
    except InvalidOperation:
        tob = None
    if tob is None or not tob.is_finite() or prices[0] != tob:
        return "mismatch", None
    return "ok", levels


def _ttr_segment_decimal(mins_left_str: str):
    """D7 TTR bucket from the depth source's m15_mins_left column, parsed
    as exact Decimal (QMS #69 R4 ruling: the frozen contract defines D7
    on mins_left; timestamp-derived TTR would need a contract amendment).
    Unparseable, non-finite, or out-of-range -> None (counted by the
    caller; the row stays in every non-TTR identity)."""
    from decimal import Decimal, InvalidOperation
    if mins_left_str is None or not mins_left_str.strip():
        return None
    try:
        m = Decimal(mins_left_str.strip())
    except InvalidOperation:
        return None
    if not m.is_finite() or m < 0 or m > 15:
        return None
    if m > 12:
        return "12_15"
    if m > 9:
        return "9_12"
    if m > 6:
        return "6_9"
    if m > 3:
        return "3_6"
    return "0_3"


def f0304_compute(root: Path, roster_windows: frozenset,
                  tercile_by_window: dict,
                  depth_relpath: str = DEPTH_RELPATH) -> dict:
    """F3 depth + F4 imbalance over EVERY m15 book-overlap row inside its
    window's nominal interval (QMS #69 ruling on R1: the full eligible
    depth-source population — windows beyond the overlap roster stay in
    F3/F4 and simply carry no vol_tercile label). Every source row has
    its window id and timestamp validated before nominal filtering. Each
    of the four ladders is validated independently; a failing ladder
    excludes that ladder only (counted: ladder_invalid_count /
    best_mismatch_count per leg x side). F4 per leg: both ladders 'ok'
    AND ladder best_bid <= best_ask (crossed pairs refused, counted).
    All diagnostic counts are output metrics — none is a frozen
    expected-value gate."""
    from decimal import Decimal, InvalidOperation
    duration = Decimal(DURATION_M15)
    bands = tuple(Decimal(b) for b in DEPTH_BANDS)
    total_rows = 0
    out_of_window_rows = 0
    eligible_rows = 0
    extra_eligible_rows = 0
    ttr_out_of_range = 0
    status_counts = {k: Counter() for k in LADDER_FIELDS}
    crossed = {"up": 0, "dn": 0}
    f03_obs = {k: [] for k in LADDER_FIELDS}    # (wts, ttr, prob, ter,
    f04_obs = {"up": [], "dn": []}              #  best, w1, w3, w5, total)
    eligible_windows = set()        # registered on ELIGIBLE rows only
    tob_index: dict = {}            # (window, leg) -> [(ts, bid, ask) mills]
    with gzip.open(root / depth_relpath, "rt", encoding="utf-8",
                   newline="") as fh:
        for row in csv.DictReader(fh):
            total_rows += 1
            wts = _exact_int(row["m15_window_ts"], "book window_ts")
            try:
                ts = Decimal(row["timestamp"])
            except InvalidOperation:
                raise FactsheetRefused(
                    f"F3 timestamp integrity: unparseable timestamp in "
                    f"window {wts}")
            if not ts.is_finite():
                raise FactsheetRefused(
                    f"F3 timestamp integrity: non-finite timestamp in "
                    f"window {wts}")
            if not (wts <= ts <= wts + duration):
                out_of_window_rows += 1     # coverage diagnostic only
                continue
            eligible_rows += 1
            eligible_windows.add(wts)
            if wts not in roster_windows:
                extra_eligible_rows += 1    # nonnormative diagnostic
            ttr = _ttr_segment_decimal(row["m15_mins_left"])
            if ttr is None:
                ttr_out_of_range += 1
            u_cls, ub, ua = classify_leg(row["m15_up_bid"],
                                         row["m15_up_ask"])
            d_cls, db, da = classify_leg(row["m15_down_bid"],
                                         row["m15_down_ask"])
            prob = _prob_segment(ub + ua) if u_cls == "valid" else None
            ter = tercile_by_window.get(wts)
            # F9 location index: per (window, leg) the eligible rows whose
            # TOP-OF-BOOK is two-sided-valid (v0.6: book matching uses
            # book-overlap rows inside their nominal interval)
            if u_cls == "valid":
                tob_index.setdefault((wts, "up"), []).append((ts, ub, ua))
            if d_cls == "valid":
                tob_index.setdefault((wts, "dn"), []).append((ts, db, da))
            parsed = {}
            for key, (ladder_col, tob_col) in LADDER_FIELDS.items():
                status, levels = _parse_ladder(row[ladder_col],
                                               row[tob_col], key[1])
                status_counts[key][status] += 1
                parsed[key] = levels
                if levels is not None:
                    best_p, best_s = levels[0]
                    sums = []
                    for d in bands:
                        sums.append(sum(s for p, s in levels
                                        if abs(p - best_p) <= d))
                    total = sum(s for _, s in levels)
                    f03_obs[key].append((wts, ttr, prob, ter, best_s,
                                         sums[0], sums[1], sums[2], total))
            for leg in ("up", "dn"):
                b, a = parsed[(leg, "bid")], parsed[(leg, "ask")]
                if b is None or a is None:
                    continue
                if b[0][0] > a[0][0]:
                    crossed[leg] += 1       # refused from F4, counted
                    continue
                bb, ab = b[0][1], a[0][1]
                b3 = sum(s for p, s in b if abs(p - b[0][0]) <= bands[1])
                a3 = sum(s for p, s in a if abs(p - a[0][0]) <= bands[1])
                f04_obs[leg].append(
                    (wts, ttr, prob, ter,
                     (bb - ab) / (bb + ab), (b3 - a3) / (b3 + a3)))
    extra_windows = eligible_windows - roster_windows
    return {
        "total_rows": total_rows,
        "out_of_window_rows": out_of_window_rows,
        "eligible_rows": eligible_rows,
        "eligible_window_count": len(eligible_windows),
        "extra_window_count": len(extra_windows),
        "extra_window_eligible_rows": extra_eligible_rows,
        "ttr_out_of_range_count": ttr_out_of_range,
        "depth_window_recon_missing_count":
            len(roster_windows - eligible_windows),
        "ladder_status_counts": {
            f"{leg}_{side}": dict(c)
            for (leg, side), c in status_counts.items()},
        "depth_nonempty_share": {
            f"{leg}_{side}": ((eligible_rows - c["absent"])
                              / eligible_rows if eligible_rows else None)
            for (leg, side), c in status_counts.items()},
        "crossed_ladder_pair_count": crossed,
        "f03_obs": f03_obs, "f04_obs": f04_obs,
        "extra_windows": extra_windows,
        "tob_index": {k: sorted(v) for k, v in tob_index.items()},
    }


def _s3_core(root: Path, contract_dir: Path = CONTRACT_DIR) -> tuple:
    """S3 orchestration: the certified S2 pipeline first (all gates), then
    f03/f04 on the book-overlap file using f07's terciles and roster.
    No project output artifact is written. Returns (record, state); state
    additionally carries the f03/f04 result for later slices."""
    record, state = _s2_core(root, contract_dir)
    f07 = state["f07"]
    d = f0304_compute(root, f07["roster_m15_windows"],
                      f07["tercile_by_window"])
    record["f03_f04"] = {
        "total_rows": d["total_rows"],
        "out_of_window_rows": d["out_of_window_rows"],
        "eligible_rows": d["eligible_rows"],
        "eligible_window_count": d["eligible_window_count"],
        "extra_window_count": d["extra_window_count"],
        "extra_window_eligible_rows": d["extra_window_eligible_rows"],
        "ttr_out_of_range_count": d["ttr_out_of_range_count"],
        "depth_window_recon_missing_count":
            d["depth_window_recon_missing_count"],
        "ladder_status_counts": d["ladder_status_counts"],
        "depth_nonempty_share": d["depth_nonempty_share"],
        "crossed_ladder_pair_count": d["crossed_ladder_pair_count"],
        "f03_observation_counts": {k: len(v) for k, v in
                                   (("up_bid", d["f03_obs"][("up", "bid")]),
                                    ("up_ask", d["f03_obs"][("up", "ask")]),
                                    ("dn_bid", d["f03_obs"][("dn", "bid")]),
                                    ("dn_ask", d["f03_obs"][("dn", "ask")]))},
        "f04_observation_counts": {leg: len(d["f04_obs"][leg])
                                   for leg in ("up", "dn")},
        # exact-Decimal pooled sums as integrity anchors for the audit
        "pooled_depth_best_sum": {
            f"{leg}_{side}": str(sum(o[4] for o in
                                     d["f03_obs"][(leg, side)]))
            for (leg, side) in LADDER_FIELDS},
        "pooled_imbalance_best_sum": {
            leg: str(sum(o[4] for o in d["f04_obs"][leg]))
            for leg in ("up", "dn")},
    }
    state["f0304"] = d
    return record, state


def s3_run(root: Path, contract_dir: Path = CONTRACT_DIR) -> dict:
    """The S3 verification record (unchanged from certification)."""
    return _s3_core(root, contract_dir)[0]


# ===========================================================================
# SLICE S4 — F9 target-wallet fill behavior + F10 settlement economics
# (QMS #62 boundaries: every inherited domain, mapping, identity,
# reconciliation, price, PnL-total, and positive-window gate; NO fee
# metrics under v0.7 — fee_usdc parses as a domain-integrity check only).
# No output artifact.
# ===========================================================================

FILLS_RELPATH = "data/dune_0x8dxd_15min_backfill.csv"
LEDGER_RELPATH = "data/overlap_data_complete/true_per_window_ledger.csv"
F10_PNL_TOTAL_M15 = "79163.09"        # frozen v0.4/v0.5 gate, exact
F10_POS_PNL_WINDOWS_M15 = 287         # of 478
FILL_TIME_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})\.000 UTC$")
LOCATION_AGES = (1, 2, 5)             # seconds; primary 2
LOCATION_BINS = ("lt_bid", "eq_bid", "inside", "eq_ask", "gt_ask")


def _fill_epoch(fill_time: str):
    """Exact fill_time gate (YYYY-MM-DD HH:MM:SS.000 UTC, v0.4 verbatim)
    -> UTC epoch seconds, or None if the format does not match."""
    m = FILL_TIME_RE.match(fill_time or "")
    if not m:
        return None
    import datetime
    try:
        dt = datetime.datetime(int(m.group(1)), int(m.group(2)),
                               int(m.group(3)), int(m.group(4)),
                               int(m.group(5)), int(m.group(6)),
                               tzinfo=datetime.timezone.utc)
    except ValueError:
        return None
    return int(dt.timestamp())


def _ttr_segment_from_seconds_left(seconds_left):
    """D7 TTR bucket for FILLS from integer seconds-to-resolution (the
    fill source has no mins_left column — declared reading, QMS #71):
    v0.4 minute edges x 60, strict lower-exclusive, closed at 0."""
    if seconds_left < 0 or seconds_left > DURATION_M15:
        return None
    if seconds_left > 720:
        return "12_15"
    if seconds_left > 540:
        return "9_12"
    if seconds_left > 360:
        return "6_9"
    if seconds_left > 180:
        return "3_6"
    return "0_3"


def load_m15_roster_index(root: Path,
                          roster_relpath: str = ROSTER_RELPATH) -> dict:
    """window_index.csv m15 rows: window_ts <-> question maps (uniqueness
    gated both directions) plus the per-window n_buy/n_sell integers for
    the F9 reconciliation gate."""
    by_window: dict = {}
    by_question: dict = {}
    with open(root / roster_relpath, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["market"] != "m15":
                continue
            w = _exact_int(row["window_ts"], "roster window_ts")
            q = row["question"]
            if w in by_window:
                raise FactsheetRefused(
                    f"F9 roster gate: window_ts {w} duplicated")
            if q in by_question:
                raise FactsheetRefused(
                    f"F9 roster gate: question {q!r} duplicated")
            by_window[w] = {
                "question": q,
                "n_buy": _exact_int(row["n_buy"], "n_buy"),
                "n_sell": _exact_int(row["n_sell"], "n_sell"),
            }
            by_question[q] = w
    return {"by_window": by_window, "by_question": by_question}


def f09_compute(root: Path, roster: dict, tape_side_counts: dict,
                tob_index: dict, tape_fill_usd_sum=None,
                fills_relpath: str = FILLS_RELPATH) -> dict:
    """F9 per the frozen v0.4/v0.5 mapping under v0.6/v0.7/v0.8: domain
    validation first; roster + token-name mapping; identity-tuple
    uniqueness gate; per-window BUY/SELL reconciliation gates against
    BOTH the tape and window_index; canonical price = exact rational
    usdc_amount/shares with the 1e-9 zero-mismatch gate vs
    effective_price; behavioral population = valid mapped BUYs + valid
    mapped MAKER SELLs; the two unfiltered SELL diagnostics pooled; F2
    location bins against the latest strictly-earlier same-leg
    two-sided-valid book row at ages 1/2/5 s. fee_usdc parses only as a
    domain-integrity check (v0.7)."""
    from decimal import Decimal, InvalidOperation
    from fractions import Fraction
    tol = Fraction(1, 10 ** 9)
    by_question = roster["by_question"]
    domain_refused = 0
    unmapped = 0
    identity_seen: set = set()
    mapped_side_counts: Counter = Counter()
    mapped_usdc_sum = Decimal(0)     # ALL valid mapped fills (both sides)
    behavioral = []          # (wts, leg, side, role, shares, usdc, price, ep)
    all_valid_sell = 0
    all_valid_sell_maker = 0
    max_price_diff = Fraction(0)
    n_rows = 0
    with open(root / fills_relpath, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n_rows += 1
            side, role = row["side"], row["role"]
            epoch = _fill_epoch(row["fill_time"])
            ok = (side in ("BUY", "SELL") and role in ("MAKER", "TAKER")
                  and epoch is not None
                  and all(row[c] for c in ("tx_hash", "evt_index",
                                           "order_hash", "token_id")))
            if ok:
                try:
                    shares = Decimal(row["shares"])
                    usdc = Decimal(row["usdc_amount"])
                    fee = Decimal(row["fee_usdc"])
                    effp = Decimal(row["effective_price"])
                except InvalidOperation:
                    ok = False
                else:
                    ok = (shares.is_finite() and shares > 0
                          and usdc.is_finite() and usdc > 0
                          and fee.is_finite() and fee >= 0
                          and effp.is_finite() and 0 < effp < 1)
            if not ok:
                domain_refused += 1
                continue
            ident = (row["tx_hash"], row["evt_index"], row["order_hash"],
                     row["token_id"], side, role)
            if ident in identity_seen:
                raise FactsheetRefused(
                    f"F9 identity gate: duplicate fill identity "
                    f"{row['tx_hash']}/{row['evt_index']}")
            identity_seen.add(ident)
            # the canonical-price zero-mismatch gate covers EVERY
            # domain-valid fill, BEFORE mapping (QMS #71 finding 1 — the
            # frozen audit defines it as a full-population gate)
            price = Fraction(usdc) / Fraction(shares)
            diff = abs(price - Fraction(effp))
            if diff > tol:
                raise FactsheetRefused(
                    f"F9 canonical-price gate: |usdc/shares - "
                    f"effective_price| = {float(diff)} > 1e-9 at "
                    f"{row['tx_hash']}/{row['evt_index']}")
            max_price_diff = max(max_price_diff, diff)
            q = row["question"]
            name = row["token_outcome_name"]
            if q in by_question and name == f"Up-{q}":
                leg = "up"
            elif q in by_question and name == f"Down-{q}":
                leg = "dn"
            else:
                unmapped += 1
                continue
            wts = by_question[q]
            side_l = side.lower()
            mapped_side_counts[(wts, side_l)] += 1
            mapped_usdc_sum += usdc
            if side == "SELL":
                all_valid_sell += 1
                if role == "MAKER":
                    all_valid_sell_maker += 1
            if side == "BUY" or role == "MAKER":
                behavioral.append((wts, leg, side_l, role.lower(),
                                   shares, usdc, price, epoch))
    # per-window BUY/SELL reconciliation gates: mapped counts must equal
    # the tape's fill-row counts AND window_index's n_buy/n_sell, for
    # EVERY roster window (zero-fill windows included)
    for wts, info in roster["by_window"].items():
        for side_l, expect_col in (("buy", "n_buy"), ("sell", "n_sell")):
            mapped_n = mapped_side_counts.get((wts, side_l), 0)
            tape_n = tape_side_counts.get((wts, side_l), 0)
            index_n = info[expect_col]
            if not (mapped_n == tape_n == index_n):
                raise FactsheetRefused(
                    f"F9 reconciliation gate: window {wts} {side_l}: "
                    f"mapped {mapped_n} / tape {tape_n} / "
                    f"window_index {index_n}")
    stray = [k for k in mapped_side_counts if k[0] not in
             roster["by_window"]]
    if stray:
        raise FactsheetRefused(
            f"F9 reconciliation gate: mapped fills in non-roster "
            f"windows {sorted(set(w for w, _ in stray))[:5]}")
    # bind Σ usdc_amount over ALL valid mapped fills to the tape's
    # BUY+SELL usd sum exactly (QMS #71 finding 3)
    if tape_fill_usd_sum is not None and mapped_usdc_sum != tape_fill_usd_sum:
        raise FactsheetRefused(
            f"F9 usd reconciliation gate: mapped usdc sum "
            f"{mapped_usdc_sum} != tape fill usd sum {tape_fill_usd_sum}")

    # behavioral metrics + location classification (per-window state
    # preserved for S5's equal-window primary basis — QMS #71 finding 4)
    import bisect
    obs = []                 # (wts, ttr, leg, side, shares, usdc)
    ttr_refused = 0
    per_window_counts: Counter = Counter()
    per_window_maker_buy: Counter = Counter()
    n_buy_maker = 0
    n_buy = 0
    loc = {age: Counter() for age in LOCATION_AGES}
    loc_pw = {age: Counter() for age in LOCATION_AGES}
    classified_pw = {age: Counter() for age in LOCATION_AGES}
    unclassified = {age: Counter() for age in LOCATION_AGES}
    for wts, leg, side_l, role_l, shares, usdc, price, epoch in behavioral:
        seconds_left = wts + DURATION_M15 - epoch
        ttr = _ttr_segment_from_seconds_left(seconds_left)
        if ttr is None:
            ttr_refused += 1
        obs.append((wts, ttr, leg, side_l, shares, usdc))
        per_window_counts[(wts, side_l)] += 1
        if side_l == "buy":
            n_buy += 1
            n_buy_maker += role_l == "maker"
            if role_l == "maker":
                per_window_maker_buy[wts] += 1
        series = tob_index.get((wts, leg), ())
        # bisect on (epoch,) lands before any row with ts == epoch, so
        # series[pos] is the latest STRICTLY-earlier valid row; if it is
        # older than the age cap, no younger earlier row exists either
        pos = bisect.bisect_left(series, (Decimal(epoch),)) - 1
        for age in LOCATION_AGES:
            if pos < 0 or epoch - series[pos][0] > age:
                unclassified[age][side_l] += 1
                continue
            bid_f, ask_f = (Fraction(series[pos][1], 1000),
                            Fraction(series[pos][2], 1000))
            if price < bid_f:
                b = "lt_bid"
            elif price == bid_f:
                b = "eq_bid"
            elif price < ask_f:
                b = "inside"
            elif price == ask_f:
                b = "eq_ask"
            else:
                b = "gt_ask"
            loc[age][(leg, side_l, b)] += 1
            loc_pw[age][(wts, leg, side_l, b)] += 1
            classified_pw[age][(wts, leg, side_l)] += 1
    return {
        "source_rows": n_rows,
        "f9_domain_refused_count": domain_refused,
        "f9_effprice_ratio_mismatch_count": 0,   # gated: any exceedance
        "f9_unmapped_count": unmapped,           # refuses above
        "mapped_fills": sum(mapped_side_counts.values()),
        "mapped_usdc_sum": mapped_usdc_sum,
        "max_price_diff": float(max_price_diff),
        "behavioral_fills": len(behavioral),
        "behavioral_buy": n_buy,
        "behavioral_maker_buy": n_buy_maker,
        "all_valid_mapped_sell": all_valid_sell,
        "all_valid_mapped_sell_maker": all_valid_sell_maker,
        "ttr_refused_count": ttr_refused,
        "obs": obs,
        "per_window_counts": per_window_counts,
        "per_window_maker_buy": dict(per_window_maker_buy),
        "location_counts": {age: dict(c) for age, c in loc.items()},
        "location_counts_per_window": {age: dict(c)
                                       for age, c in loc_pw.items()},
        "classified_per_window": {age: dict(c)
                                  for age, c in classified_pw.items()},
        "unclassified_counts": {age: dict(c)
                                for age, c in unclassified.items()},
    }


def f10_compute(window_tape_rows: list, root: Path, roster: dict,
                ledger_relpath: str = LEDGER_RELPATH,
                pnl_total_gate: str = F10_PNL_TOTAL_M15,
                pos_gate: int = F10_POS_PNL_WINDOWS_M15) -> dict:
    """F10 with the LEDGER as the authoritative metric source (QMS #71
    ruling on R3 — DATA_AUDIT names the per-window ledger authoritative):
    ledger question uniqueness, exact roster coverage, domains, and the
    frozen pnl_total == $79,163.09 / positive-PnL == 287 gates all run on
    the ledger. The tape's redundant WINDOW rows are an EXACT
    reconciliation GATE: coverage, emptiness pattern, and all five
    values must agree or the build refuses. Empty ratio columns
    (pair_cost/comp_winner/sellback) are undefined SOURCE values,
    counted; pnl and buy_usd are required (QMS #71 R2 as corrected —
    these do not populate undefined_replicates, which is
    bootstrap-specific)."""
    from decimal import Decimal, InvalidOperation

    F10_COLS = ("pnl", "pair_cost", "comp_winner", "sellback", "buy_usd")

    def parse_cols(row, label, undefined_counter=None):
        vals = {}
        for col in F10_COLS:
            raw = row[col]
            if raw == "":
                if col in ("pnl", "buy_usd"):
                    raise FactsheetRefused(
                        f"F10 integrity: empty {col} in {label}")
                vals[col] = None
                if undefined_counter is not None:
                    undefined_counter[col] += 1
                continue
            try:
                v = Decimal(raw)
            except InvalidOperation:
                raise FactsheetRefused(
                    f"F10 integrity: unparseable {col} in {label}")
            if not v.is_finite():
                raise FactsheetRefused(
                    f"F10 integrity: non-finite {col} in {label}")
            vals[col] = v
        return vals

    # the ledger — authoritative metric source
    undefined_counts: Counter = Counter()
    by_question = roster["by_question"]
    per_window = {}
    with open(root / ledger_relpath, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            q = row["question"]
            if q not in by_question:
                raise FactsheetRefused(
                    f"F10 ledger coverage gate: question {q!r} not in "
                    f"the roster")
            wts = by_question[q]
            if wts in per_window:
                raise FactsheetRefused(
                    f"F10 ledger gate: question {q!r} duplicated")
            per_window[wts] = parse_cols(row, f"ledger question {q!r}",
                                         undefined_counts)
    if set(per_window) != set(roster["by_window"]):
        raise FactsheetRefused(
            "F10 ledger coverage gate: ledger does not cover the roster "
            "windows exactly")
    pnl_total = sum(v["pnl"] for v in per_window.values())
    if pnl_total != Decimal(pnl_total_gate):
        raise FactsheetRefused(
            f"F10 pnl_total gate: {pnl_total} != {pnl_total_gate}")
    pos = sum(1 for v in per_window.values() if v["pnl"] > 0)
    if pos != pos_gate:
        raise FactsheetRefused(
            f"F10 positive-PnL gate: {pos} != {pos_gate}")

    # the tape WINDOW rows — exact reconciliation GATE
    seen = set()
    for row in window_tape_rows:
        wts = _exact_int(row["window_ts"], "window_ts")
        if wts in seen:
            raise FactsheetRefused(f"F10: duplicate WINDOW row for {wts}")
        seen.add(wts)
        if wts not in per_window:
            raise FactsheetRefused(
                f"F10 WINDOW reconciliation gate: window {wts} not in "
                f"the ledger")
        tv = parse_cols(row, f"WINDOW row {wts}")
        for col in F10_COLS:
            if tv[col] != per_window[wts][col]:
                raise FactsheetRefused(
                    f"F10 WINDOW reconciliation gate: window {wts} "
                    f"{col}: tape {tv[col]} != ledger "
                    f"{per_window[wts][col]}")
    if seen != set(per_window):
        raise FactsheetRefused(
            "F10 WINDOW reconciliation gate: WINDOW rows do not cover "
            "the roster windows exactly")
    return {"per_window": per_window,
            "pnl_total": str(pnl_total), "positive_pnl_windows": pos,
            "undefined_counts": dict(undefined_counts),
            "window_reconciliation": "exact"}


def _s4_core(root: Path, contract_dir: Path = CONTRACT_DIR) -> tuple:
    """S4 orchestration: the certified S1–S3 pipeline first (all gates),
    then F9 and F10. No project output artifact is written. Returns
    (record, state); state additionally carries the F9/F10 results."""
    from decimal import Decimal
    record, state = _s3_core(root, contract_dir)
    roster = load_m15_roster_index(root)
    f09 = f09_compute(root, roster, state["m15_fill_side_counts"],
                      state["f0304"]["tob_index"],
                      tape_fill_usd_sum=state["m15_fill_usd_sum"])
    f10 = f10_compute(state["m15_window_tape_rows"], root, roster)
    behavioral_usdc_sum = sum(o[5] for o in f09["obs"])
    record["f09"] = {
        k: f09[k] for k in (
            "source_rows", "f9_domain_refused_count",
            "f9_effprice_ratio_mismatch_count", "f9_unmapped_count",
            "mapped_fills", "max_price_diff", "behavioral_fills",
            "behavioral_buy", "behavioral_maker_buy",
            "all_valid_mapped_sell", "all_valid_mapped_sell_maker",
            "ttr_refused_count")}
    record["f09"]["maker_share_pooled"] = (
        f09["behavioral_maker_buy"] / f09["behavioral_buy"]
        if f09["behavioral_buy"] else None)
    record["f09"]["sell_maker_share_unfiltered"] = (
        f09["all_valid_mapped_sell_maker"] / f09["all_valid_mapped_sell"]
        if f09["all_valid_mapped_sell"] else None)
    record["f09"]["taker_sell_phantom_share"] = (
        (f09["all_valid_mapped_sell"] - f09["all_valid_mapped_sell_maker"])
        / f09["all_valid_mapped_sell"]
        if f09["all_valid_mapped_sell"] else None)
    record["f09"]["location_classified_counts"] = {
        str(age): sum(f09["location_counts"][age].values())
        for age in LOCATION_AGES}
    record["f09"]["unclassified_counts"] = {
        str(age): f09["unclassified_counts"][age]
        for age in LOCATION_AGES}
    record["f09"]["behavioral_usdc_sum"] = str(behavioral_usdc_sum)
    record["f09"]["mapped_usdc_sum"] = str(f09["mapped_usdc_sum"])
    record["f09"]["tape_fill_usd_sum"] = str(state["m15_fill_usd_sum"])
    record["f09"]["per_window_state_preserved"] = {
        "maker_buy_windows": len(f09["per_window_maker_buy"]),
        "location_cells_age2":
            len(f09["location_counts_per_window"][2]),
    }
    record["f10"] = {
        "pnl_total": f10["pnl_total"],
        "positive_pnl_windows": f10["positive_pnl_windows"],
        "window_count": len(f10["per_window"]),
        "undefined_counts": f10["undefined_counts"],
        "window_reconciliation": f10["window_reconciliation"],
        "fills_usd_sum_reconciliation": str(f09["mapped_usdc_sum"]),
    }
    state["f09"] = f09
    state["f10"] = f10
    state["roster"] = roster
    return record, state


def s4_run(root: Path, contract_dir: Path = CONTRACT_DIR) -> dict:
    """The S4 verification record (unchanged from certification)."""
    return _s4_core(root, contract_dir)[0]


# ===========================================================================
# SLICE S5 — D8 statistics, full manifest expansion, deterministic
# serialization, outputs/csv/f{NN}_m15.csv + outputs/factsheet_m15.md,
# two-run byte-identical gate (QMS #62 approved design; frozen v0.4/v0.5
# packaging and D8 procedure; v0.6 n-semantics).
# ===========================================================================

B_BOOTSTRAP = 2_000
OUTPUTS_DIRNAME = "outputs"
CSV_COLUMNS_18 = (
    "family", "market", "metric", "segment_axis", "segment", "statistic",
    "basis", "variant", "leg", "side", "unit", "status", "value",
    "n_windows", "n_observations", "undefined_replicates", "ci_lo", "ci_hi")
PK_10 = CSV_COLUMNS_18[:10]
DIST_STATS = ("mean", "p01", "p05", "p25", "p50", "p75", "p95", "p99")
QUANTS = {"p01": 0.01, "p05": 0.05, "p25": 0.25, "p50": 0.50,
          "p75": 0.75, "p95": 0.95, "p99": 0.99}


def d8_seed(market, family, metric, segment_axis, segment, statistic,
            basis, variant, leg, side) -> int:
    """Frozen D8 seed: first 8 bytes (big-endian) of sha256 over the
    canonical compact JSON identity array with the 'factsheet' prefix."""
    payload = json.dumps(
        ["factsheet", market, family, metric, segment_axis, segment,
         statistic, basis, variant, leg, side],
        separators=(",", ":"), ensure_ascii=False)
    return int.from_bytes(
        hashlib.sha256(payload.encode("utf-8")).digest()[:8], "big")


def _hazen_quantile_weighted(sorted_pairs, q: float) -> float:
    """Weighted Hazen quantile (frozen D8 primary operator): plot
    positions (cum_w - w_i/2)/total_w over value-sorted (value, weight)
    pairs, linear interpolation, clamped."""
    total = sum(w for _, w in sorted_pairs)
    if total <= 0:
        raise FactsheetRefused("weighted Hazen over zero total weight")
    pos, vals, cum = [], [], 0.0
    for v, w in sorted_pairs:
        pos.append((cum + w / 2) / total)
        vals.append(v)
        cum += w
    if q <= pos[0]:
        return float(vals[0])
    if q >= pos[-1]:
        return float(vals[-1])
    for i in range(1, len(pos)):
        if q <= pos[i]:
            frac = (q - pos[i - 1]) / (pos[i] - pos[i - 1])
            return float(vals[i - 1] + frac * (vals[i] - vals[i - 1]))
    return float(vals[-1])


def _bootstrap_ci(per_window_values: list, seed: int,
                  b: int = B_BOOTSTRAP) -> tuple:
    """Frozen D8 CI: window-level bootstrap, B replicates of the
    equal-window mean over resampled windows, percentile 2.5/97.5
    (declared reading: the percentile operator is the contract's Hazen
    operator with uniform weights over the replicate values). Returns
    (ci_lo, ci_hi, undefined_replicates)."""
    import random
    w = len(per_window_values)
    rnd = random.Random(seed)
    reps = []
    for _ in range(b):
        s = 0.0
        for _ in range(w):
            s += per_window_values[rnd.randrange(w)]
        reps.append(s / w)
    reps.sort()
    return (_hazen_quantile_uniform(reps, 0.025),
            _hazen_quantile_uniform(reps, 0.975), 0)


def _fmt_value(v) -> str:
    """Frozen number rendering: ints plain; Decimal fixed-point with
    trailing zeros stripped, never exponent; floats shortest round-trip
    repr; negative zero normalized to 0; nonfinite refuses."""
    from decimal import Decimal
    if v is None:
        return ""
    if isinstance(v, bool):
        raise FactsheetRefused("boolean is not a serializable value")
    if isinstance(v, int):
        return str(v)
    if isinstance(v, Decimal):
        if not v.is_finite():
            raise FactsheetRefused(f"nonfinite Decimal value {v}")
        if v == 0:
            return "0"
        s = format(v, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s
    if isinstance(v, float):
        import math
        if not math.isfinite(v):
            raise FactsheetRefused(f"nonfinite float value {v}")
        if v == 0.0:
            return "0"                 # zero policy: -0.0 and 0.0 -> "0"
        return repr(v)
    raise FactsheetRefused(f"unserializable value type {type(v)}")


class RowBuilder:
    """Assembles, gates, and serializes the 18-column output rows."""

    def __init__(self, manifest: dict):
        self.manifest = manifest
        self.stat_sets = manifest["stat_sets"]
        self.rows: dict = {}           # pk tuple -> row dict

    def add(self, family, metric, segment_axis, segment, statistic,
            basis, variant, leg, side, unit, status, value,
            n_windows=None, n_observations=None,
            undefined_replicates=None, ci_lo=None, ci_hi=None):
        pk = (family, "m15", metric, segment_axis, segment, statistic,
              basis, variant, leg, side)
        if pk in self.rows:
            raise FactsheetRefused(f"duplicate primary key {pk}")
        self.rows[pk] = {
            "family": family, "market": "m15", "metric": metric,
            "segment_axis": segment_axis, "segment": segment,
            "statistic": statistic, "basis": basis, "variant": variant,
            "leg": leg, "side": side, "unit": unit, "status": status,
            "value": _fmt_value(value),
            "n_windows": "" if n_windows is None else str(n_windows),
            "n_observations":
                "" if n_observations is None else str(n_observations),
            "undefined_replicates":
                "" if undefined_replicates is None
                else str(undefined_replicates),
            "ci_lo": _fmt_value(ci_lo), "ci_hi": _fmt_value(ci_hi),
        }

    def emit_dist(self, family, metric, segment_axis, segment, variant,
                  leg, side, unit, by_window: dict, bases):
        """All dist statistics x bases for one identity slot. by_window:
        {wts: [float values]} with only non-empty lists."""
        w = len(by_window)
        n_obs = sum(len(v) for v in by_window.values())
        for basis in bases:
            for stat in DIST_STATS:
                if w == 0:
                    self.add(family, metric, segment_axis, segment, stat,
                             basis, variant, leg, side, unit,
                             "undefined", None, 0, 0)
                    continue
                if stat == "mean":
                    if basis == "primary":
                        pw = [sum(v) / len(v) for v in by_window.values()]
                        value = sum(pw) / w
                        seed = d8_seed("m15", family, metric, segment_axis,
                                       segment, stat, basis, variant, leg,
                                       side)
                        lo, hi, undef = _bootstrap_ci(pw, seed)
                        self.add(family, metric, segment_axis, segment,
                                 stat, basis, variant, leg, side, unit,
                                 "ok", value, w, n_obs, undef, lo, hi)
                    else:
                        flat_sum = sum(sum(v) for v in by_window.values())
                        self.add(family, metric, segment_axis, segment,
                                 stat, basis, variant, leg, side, unit,
                                 "ok", flat_sum / n_obs, w, n_obs)
                    continue
                q = QUANTS[stat]
                if basis == "primary":
                    pairs = sorted(
                        (val, 1.0 / (w * len(vals)))
                        for vals in by_window.values() for val in vals)
                    value = _hazen_quantile_weighted(pairs, q)
                else:
                    flat = sorted(val for vals in by_window.values()
                                  for val in vals)
                    value = _hazen_quantile_uniform(flat, q)
                self.add(family, metric, segment_axis, segment, stat,
                         basis, variant, leg, side, unit, "ok", value,
                         w, n_obs)

    def emit_share(self, family, metric, segment_axis, segment, variant,
                   leg, side, unit, by_window: dict, bases,
                   n_obs_override=None):
        """The share statistic x bases for one identity slot. by_window:
        {wts: (num, den)}; windows with den > 0 are the defined set."""
        defined = {wts: (n, d) for wts, (n, d) in by_window.items()
                   if d > 0}
        w = len(defined)
        n_obs = (n_obs_override if n_obs_override is not None
                 else sum(d for _, d in defined.values()))
        for basis in bases:
            if w == 0:
                self.add(family, metric, segment_axis, segment, "share",
                         basis, variant, leg, side, unit, "undefined",
                         None, 0, 0)
                continue
            if basis == "primary":
                pw = [n / d for n, d in defined.values()]
                value = sum(pw) / w
                seed = d8_seed("m15", family, metric, segment_axis,
                               segment, "share", basis, variant, leg, side)
                lo, hi, undef = _bootstrap_ci(pw, seed)
                self.add(family, metric, segment_axis, segment, "share",
                         basis, variant, leg, side, unit, "ok", value,
                         w, n_obs, undef, lo, hi)
            else:
                num = sum(n for n, _ in defined.values())
                den = sum(d for _, d in defined.values())
                self.add(family, metric, segment_axis, segment, "share",
                         basis, variant, leg, side, unit, "ok",
                         num / den, w, n_obs)

    def emit_count(self, family, metric, segment_axis, segment, variant,
                   leg, side, value: int, basis="none"):
        self.add(family, metric, segment_axis, segment, "count", basis,
                 variant, leg, side, "count", "ok", int(value))

    def validate_semantics(self):
        """Independent manifest-semantic reconciliation of EVERY row
        (QMS #73 finding: gates must catch bad outputs independently,
        not benefit from the resolver happening to emit valid ones):
        identity membership, unit, statistic-in-stat-set, status
        vocabulary, value/status consistency, CI-column and
        undefined_replicates placement per the frozen ci_rule."""
        stat_sets = self.manifest["stat_sets"]
        fams = self.manifest["families"]
        for pk, r in self.rows.items():
            family, market, metric = pk[0], pk[1], pk[2]
            md = fams.get(family, {}).get("metrics", {}).get(metric)
            if md is None or market != "m15":
                raise FactsheetRefused(
                    f"semantic gate: unknown identity {pk}")
            if pk[3] not in md["axes"]:
                raise FactsheetRefused(f"semantic gate: axis of {pk}")
            if (pk[5] not in stat_sets[md["stats"]]
                    or pk[6] not in md["bases"]
                    or pk[7] not in md["variants"]
                    or pk[8] not in md["legs"]
                    or pk[9] not in md["sides"]):
                raise FactsheetRefused(
                    f"semantic gate: identity fields of {pk}")
            if r["unit"] != md["unit"]:
                raise FactsheetRefused(
                    f"semantic gate: unit {r['unit']!r} != "
                    f"{md['unit']!r} for {pk}")
            if r["status"] not in ("ok", "ci_unavailable", "undefined"):
                raise FactsheetRefused(
                    f"semantic gate: status {r['status']!r} for {pk}")
            # the serialized identity columns must equal the dictionary
            # primary key (QMS #74: disagreement was accepted before)
            for i, col in enumerate(PK_10):
                if r[col] != pk[i]:
                    raise FactsheetRefused(
                        f"semantic gate: serialized {col}={r[col]!r} "
                        f"disagrees with the primary key {pk}")
            # numeric fields: finite Decimal-compatible values; count
            # fields additionally nonnegative integers
            from decimal import Decimal, InvalidOperation
            for col in ("value", "ci_lo", "ci_hi"):
                s = r[col]
                if s == "":
                    continue
                try:
                    d = Decimal(s)
                except InvalidOperation:
                    raise FactsheetRefused(
                        f"semantic gate: non-numeric {col}={s!r} for {pk}")
                if not d.is_finite():
                    raise FactsheetRefused(
                        f"semantic gate: nonfinite {col}={s!r} for {pk}")
            for col in ("n_windows", "n_observations",
                        "undefined_replicates"):
                s = r[col]
                if s == "" or s.isdigit():
                    continue
                raise FactsheetRefused(
                    f"semantic gate: count field {col}={s!r} is not a "
                    f"nonnegative integer for {pk}")
            # denominator placement (manifest row_semantics): dist and
            # share rows report BOTH counts; scalar and count rows
            # carry neither (no observation population applies here)
            is_dist_or_share = md["stats"] in ("dist", "share")
            if is_dist_or_share:
                if r["n_windows"] == "" or r["n_observations"] == "":
                    raise FactsheetRefused(
                        f"semantic gate: missing n columns on the "
                        f"dist/share row {pk}")
            else:
                if r["n_windows"] != "" or r["n_observations"] != "":
                    raise FactsheetRefused(
                        f"semantic gate: n columns on the scalar/count "
                        f"row {pk}")
            # the complete three-status state machine (frozen
            # undefined_replicates semantics + ci_rule)
            ci_identity = (pk[6] == "primary"
                           and pk[5] in ("mean", "value", "share"))
            if r["status"] == "undefined":
                if (r["value"] != "" or r["ci_lo"] != ""
                        or r["ci_hi"] != ""
                        or r["undefined_replicates"] != ""):
                    raise FactsheetRefused(
                        f"semantic gate: undefined row carries values "
                        f"for {pk}")
            elif r["status"] == "ci_unavailable":
                if not ci_identity:
                    raise FactsheetRefused(
                        f"semantic gate: ci_unavailable on the "
                        f"CI-ineligible identity {pk}")
                if (r["value"] == "" or r["ci_lo"] != ""
                        or r["ci_hi"] != ""
                        or not r["undefined_replicates"].isdigit()
                        or int(r["undefined_replicates"]) <= 0):
                    raise FactsheetRefused(
                        f"semantic gate: malformed ci_unavailable row "
                        f"{pk}")
            else:                       # ok
                if r["value"] == "":
                    raise FactsheetRefused(
                        f"semantic gate: ok row with empty value {pk}")
                if ci_identity:
                    if (r["ci_lo"] == "" or r["ci_hi"] == ""
                            or r["undefined_replicates"] != "0"):
                        raise FactsheetRefused(
                            f"semantic gate: ok CI-eligible row without "
                            f"complete CI columns {pk}")
                else:
                    if (r["ci_lo"] != "" or r["ci_hi"] != ""
                            or r["undefined_replicates"] != ""):
                        raise FactsheetRefused(
                            f"semantic gate: CI columns on the "
                            f"CI-ineligible row {pk}")

    def gate_and_serialize(self, expected_rule_rows=None) -> bytes:
        """The closed-axis bidirectional gate, rule-axis gates, the
        independent manifest-semantic reconciliation, PK uniqueness
        (enforced at add), bytewise sort, and RFC 4180 / UTF-8 / LF
        serialization per family. When expected_rule_rows is given
        (an independently derived PK set), the emitted rule rows must
        equal it bidirectionally — deleting a genuinely supported rule
        row refuses."""
        self.validate_semantics()
        expected = set(expand_closed_identities(self.manifest))
        have = set(self.rows)
        closed_missing = expected - have
        if closed_missing:
            raise FactsheetRefused(
                f"closed-axis gate: {len(closed_missing)} expansion rows "
                f"missing, e.g. {sorted(closed_missing)[:3]}")
        extras = have - expected
        rule_axes = RULE_AXES
        for pk in extras:
            if pk[3] not in rule_axes:
                raise FactsheetRefused(
                    f"closed-axis gate: unexpected non-rule row {pk}")
        # rule-axis domain checks
        for pk in extras:
            axis, segment = pk[3], pk[4]
            if axis == "spread_bin":
                ok = (len(segment) == 5 and segment[1] == "."
                      and segment.replace(".", "").isdigit()
                      and "0.000" <= segment <= "0.998")
            else:                       # prob_transition
                parts = segment.split("__")
                ok = (len(parts) == 2 and parts[0] in PROB_SEGMENTS
                      and parts[1] in PROB_SEGMENTS
                      and parts[0] != parts[1])
            if not ok:
                raise FactsheetRefused(
                    f"rule-axis gate: segment {segment!r} outside the "
                    f"{axis} domain")
        if expected_rule_rows is not None and extras != expected_rule_rows:
            missing = expected_rule_rows - extras
            surplus = extras - expected_rule_rows
            raise FactsheetRefused(
                f"rule-support gate: emitted rule rows differ from the "
                f"independently derived support ({len(missing)} missing, "
                f"{len(surplus)} surplus; e.g. "
                f"{(sorted(missing) + sorted(surplus))[:2]})")
        by_family: dict = {}
        for pk in sorted(self.rows,
                         key=lambda k: tuple(s.encode("utf-8") for s in k)):
            by_family.setdefault(pk[0], []).append(self.rows[pk])
        blobs = {}
        for fam, rows in by_family.items():
            import io
            buf = io.StringIO()
            wtr = csv.writer(buf, lineterminator="\n")
            wtr.writerow(CSV_COLUMNS_18)
            for r in rows:
                wtr.writerow([r[c] for c in CSV_COLUMNS_18])
            blobs[fam] = buf.getvalue().encode("utf-8")
        return blobs


def expected_rule_rows(state: dict, manifest: dict) -> set:
    """The rule-axis support derived INDEPENDENTLY of the emit path
    (QMS #73 finding: support-completeness must be reconciled, not
    assumed): every rule-row primary key that the source structures
    support, straight from the data."""
    fams = manifest["families"]
    out = set()
    for leg in fams["f02"]["metrics"]["spread_value_share"]["legs"]:
        for basis in fams["f02"]["metrics"]["spread_value_share"]["bases"]:
            for mills in state["f0102"]["spread_hist"][leg]:
                out.add(("f02", "m15", "spread_value_share", "spread_bin",
                         f"{mills / 1000:.3f}", "share", basis, "none",
                         leg, "none"))
    m6 = fams["f06"]["metrics"]["spread_state_time_share"]
    for leg in m6["legs"]:
        dim = "up_spread" if leg == "up" else "dn_spread"
        for variant in m6["variants"]:
            cap = int(variant[3:])
            support = {s for pw in state["f06"]["per_window"].values()
                       for s in pw["state_time"][cap][dim]}
            for basis in m6["bases"]:
                for mills in support:
                    out.add(("f06", "m15", "spread_state_time_share",
                             "spread_bin", f"{mills / 1000:.3f}", "share",
                             basis, variant, leg, "none"))
    for seg_key in state["f06"]["prob_transition_counts"]:
        a, b = seg_key.split("->")
        out.add(("f06", "m15", "prob_transition_count",
                 "prob_transition", f"{a}__{b}", "count", "pooled",
                 "none", "none", "none"))
    return out


def _axis_filter(obs_iter, axis, segment):
    """Filter (wts, value, ttr, prob, ter) observation tuples for one
    segment of one axis; axis 'all' keeps everything."""
    if axis == "all":
        return [(o[0], o[1]) for o in obs_iter]
    idx = {"ttr": 2, "prob": 3, "vol_tercile": 4}[axis]
    return [(o[0], o[1]) for o in obs_iter if o[idx] == segment]


def _group(pairs):
    """[(wts, value)] -> {wts: [values]} (non-empty lists only)."""
    d: dict = {}
    for wts, v in pairs:
        d.setdefault(wts, []).append(v)
    return d


def build_all_rows(state: dict, manifest: dict) -> "RowBuilder":
    """Resolve EVERY manifest identity (closed + rule-axis) from the
    certified S2–S4 structures. Iterates the manifest's own metric
    definitions so the emitted closed set matches the expansion by
    construction; the bidirectional gate still verifies it."""
    from decimal import Decimal
    rb = RowBuilder(manifest)
    axes_def = manifest["segment_axes"]
    fams = manifest["families"]
    f0102, f05, f06, f07 = (state["f0102"], state["f05"], state["f06"],
                            state["f07"])
    f0304, f09, f10 = state["f0304"], state["f09"], state["f10"]

    def segs(axis):
        ad = axes_def[axis]
        return (ad["segments"]["m15"]
                if ad["kind"] == "closed_per_market" else ad["segments"])

    def md(fam, metric):
        return fams[fam]["metrics"][metric]

    # ---- f01 spread + f02 threshold shares (tape spread observations)
    spread_obs = {leg: [(o[0], o[1] / 1000.0, o[2], o[3], o[4])
                        for o in f0102["obs"][leg]] for leg in ("up", "dn")}
    m = md("f01", "spread")
    for leg in m["legs"]:
        for axis in m["axes"]:
            for segment in segs(axis):
                rb.emit_dist("f01", "spread", axis, segment, "none", leg,
                             "none", m["unit"],
                             _group(_axis_filter(spread_obs[leg], axis,
                                                 segment)), m["bases"])
    thresholds = {"spread_eq_0p001_share": lambda s: s == 0.001,
                  "spread_eq_0p010_share": lambda s: abs(s - 0.010) < 1e-12,
                  "spread_le_0p010_share": lambda s: s <= 0.0100000001,
                  "spread_le_0p020_share": lambda s: s <= 0.0200000001}
    for metric, pred in thresholds.items():
        m = md("f02", metric)
        for leg in m["legs"]:
            for axis in m["axes"]:
                for segment in segs(axis):
                    pairs = _axis_filter(spread_obs[leg], axis, segment)
                    bw: dict = {}
                    for wts, s in pairs:
                        n, d = bw.get(wts, (0, 0))
                        bw[wts] = (n + pred(s), d + 1)
                    rb.emit_share("f02", metric, axis, segment, "none",
                                  leg, "none", m["unit"], bw, m["bases"])
    # f02 all_prices_on_0p01_grid_share from the (window, ttr) grid cells
    m = md("f02", "all_prices_on_0p01_grid_share")
    for axis in m["axes"]:
        for segment in segs(axis):
            bw = {}
            for (wts, ttr), (n, on) in f0102["grid_counts"].items():
                if axis == "ttr" and ttr != segment:
                    continue
                pn, pd = bw.get(wts, (0, 0))
                bw[wts] = (pn + on, pd + n)
            rb.emit_share("f02", "all_prices_on_0p01_grid_share", axis,
                          segment, "none", "none", "none", m["unit"], bw,
                          m["bases"])
    # f02 spread_value_share — rule axis, support-complete
    m = md("f02", "spread_value_share")
    for leg in m["legs"]:
        support = sorted(f0102["spread_hist"][leg])
        for mills in support:
            segment = f"{mills / 1000:.3f}"
            bw = {}
            for wts, s, *_ in spread_obs[leg]:
                n, d = bw.get(wts, (0, 0))
                bw[wts] = (n + (abs(s - mills / 1000.0) < 1e-12), d + 1)
            rb.emit_share("f02", "spread_value_share", "spread_bin",
                          segment, "none", leg, "none", m["unit"], bw,
                          m["bases"])

    # ---- f03 depth / f04 imbalance (obs: wts, ttr, prob, ter, best,
    #      w1, w3, w5, total)
    depth_variants = {"d0p01": 5, "d0p03": 6, "d0p05": 7}
    for metric, col in (("depth_best", 4), ("captured_ladder_total", 8)):
        m = md("f03", metric)
        for leg in m["legs"]:
            for side in m["sides"]:
                obs = [(o[0], float(o[col]), o[1], o[2], o[3])
                       for o in f0304["f03_obs"][(leg, side)]]
                for axis in m["axes"]:
                    for segment in segs(axis):
                        rb.emit_dist("f03", metric, axis, segment, "none",
                                     leg, side, m["unit"],
                                     _group(_axis_filter(obs, axis,
                                                         segment)),
                                     m["bases"])
    m = md("f03", "depth_within")
    for variant, col in depth_variants.items():
        for leg in m["legs"]:
            for side in m["sides"]:
                obs = [(o[0], float(o[col]), o[1], o[2], o[3])
                       for o in f0304["f03_obs"][(leg, side)]]
                for axis in m["axes"]:
                    for segment in segs(axis):
                        rb.emit_dist("f03", "depth_within", axis, segment,
                                     variant, leg, side, m["unit"],
                                     _group(_axis_filter(obs, axis,
                                                         segment)),
                                     m["bases"])
    for metric, col in (("imbalance_best", 4), ("imbalance_within_0p03", 5)):
        m = md("f04", metric)
        for leg in m["legs"]:
            obs = [(o[0], float(o[col]), o[1], o[2], o[3])
                   for o in f0304["f04_obs"][leg]]
            for axis in m["axes"]:
                for segment in segs(axis):
                    rb.emit_dist("f04", metric, axis, segment, "none",
                                 leg, "none", m["unit"],
                                 _group(_axis_filter(obs, axis, segment)),
                                 m["bases"])

    # ---- f05 (per-window structures; vol_tercile via f07 terciles)
    ter_of = f07["tercile_by_window"]
    pw05 = f05["per_window"]

    def f05_windows(axis, segment):
        return [w for w in pw05
                if axis == "all" or ter_of.get(w) == segment]

    for metric, key in (("coverage_first_gap_s", "coverage_first_gap_s"),
                        ("coverage_last_gap_s", "coverage_last_gap_s"),
                        ("coverage_post_end_overrun_s",
                         "coverage_post_end_overrun_s"),
                        ("observed_span_s", "observed_span_s")):
        m = md("f05", metric)
        bw = {w: [float(pw05[w][key])] for w in pw05}
        rb.emit_dist("f05", metric, "all", "all", "none", "none", "none",
                     m["unit"], bw, m["bases"])
    m = md("f05", "updates_per_min")
    for axis in m["axes"]:
        for segment in segs(axis):
            bw = {w: [pw05[w]["updates_per_min"]]
                  for w in f05_windows(axis, segment)
                  if pw05[w]["updates_per_min"] is not None}
            rb.emit_dist("f05", "updates_per_min", axis, segment, "none",
                         "none", "none", m["unit"], bw, m["bases"])
    m = md("f05", "gap")
    for axis in m["axes"]:
        for segment in segs(axis):
            bw = {w: [float(g) for g in pw05[w]["gaps"]]
                  for w in f05_windows(axis, segment) if pw05[w]["gaps"]}
            rb.emit_dist("f05", "gap", axis, segment, "none", "none",
                         "none", m["unit"], bw, m["bases"])
    for metric, kind in (("gap_exceed_count", "dist"),
                         ("gap_exceed_rate_per_min", "dist"),
                         ("gap_exceed_fraction", "share"),
                         ("stale_time_share", "share")):
        m = md("f05", metric)
        for variant in m["variants"]:
            t = int(variant[3:])
            if kind == "dist":
                key = (f"gap_exceed_count_thr{t}" if "count" in metric
                       else f"gap_exceed_rate_per_min_thr{t}")
                bw = {w: [float(pw05[w][key])] for w in pw05
                      if pw05[w][key] is not None}
                rb.emit_dist("f05", metric, "all", "all", variant, "none",
                             "none", m["unit"], bw, m["bases"])
            elif metric == "gap_exceed_fraction":
                bw = {w: (pw05[w][f"gap_exceed_count_thr{t}"],
                          len(pw05[w]["gaps"])) for w in pw05}
                rb.emit_share("f05", metric, "all", "all", variant, "none",
                              "none", m["unit"], bw, m["bases"])
            else:
                # duration-weighted share: n_observations must be the
                # contributing inter-snapshot INTERVAL count, not span
                # seconds (frozen v0.5 semantics; QMS #73 finding — F6
                # already did this, F5 did not)
                bw = {w: (sum(max(0, g - t) for g in pw05[w]["gaps"]),
                          pw05[w]["observed_span_s"]) for w in pw05}
                n_int = sum(len(pw05[w]["gaps"]) for w in pw05
                            if pw05[w]["observed_span_s"] > 0)
                rb.emit_share("f05", metric, "all", "all", variant, "none",
                              "none", m["unit"], bw, m["bases"],
                              n_obs_override=n_int)

    # ---- f06 (per-window state times; n_observations = contributing
    #      inter-snapshot interval count per the frozen v0.5 semantics)
    pw06 = f06["per_window"]
    intervals_of = {w: pw05[w]["n_snapshots"] - 1 for w in pw05}

    def f06_share(metric, axis_segments, variant, leg, num_fn):
        m6 = md("f06", metric)
        cap = int(variant[3:])
        for segment in axis_segments:
            bw, n_int = {}, 0
            for w, pw in pw06.items():
                span = pw["span_s"]
                if span <= 0:
                    continue
                bw[w] = (num_fn(pw, cap, segment), span)
                n_int += intervals_of.get(w, 0)
            rb.emit_share("f06", metric,
                          m6["axes"][0], segment, variant, leg, "none",
                          m6["unit"], bw, m6["bases"],
                          n_obs_override=n_int)

    m = md("f06", "prob_time_share")
    for variant in m["variants"]:
        f06_share("prob_time_share", segs("prob"), variant, "none",
                  lambda pw, cap, seg:
                  pw["state_time"][cap]["prob"].get(seg, 0))
    m = md("f06", "unobserved_invalid_share")
    for variant in m["variants"]:
        for leg in m["legs"]:
            dim = "up_spread" if leg == "up" else "dn_spread"
            f06_share("unobserved_invalid_share", ["all"], variant, leg,
                      lambda pw, cap, seg, d=dim: pw["invalid_time"][cap][d])
    m = md("f06", "unobserved_stale_share")
    for variant in m["variants"]:
        f06_share("unobserved_stale_share", ["all"], variant, "none",
                  lambda pw, cap, seg: pw["stale_time"][cap])
    m = md("f06", "spread_state_time_share")
    for leg in m["legs"]:
        dim = "up_spread" if leg == "up" else "dn_spread"
        for variant in m["variants"]:
            cap = int(variant[3:])
            sup_v = sorted({s for pw in pw06.values()
                            for s in pw["state_time"][cap][dim]})
            for mills in sup_v:
                segment = f"{mills / 1000:.3f}"
                bw, n_int = {}, 0
                for w, pw in pw06.items():
                    if pw["span_s"] <= 0:
                        continue
                    bw[w] = (pw["state_time"][cap][dim].get(mills, 0),
                             pw["span_s"])
                    n_int += intervals_of.get(w, 0)
                rb.emit_share("f06", "spread_state_time_share",
                              "spread_bin", segment, variant, leg, "none",
                              m["unit"], bw, m["bases"],
                              n_obs_override=n_int)
    for seg_key, count in f06["prob_transition_counts"].items():
        a, b = seg_key.split("->")
        rb.emit_count("f06", "prob_transition_count", "prob_transition",
                      f"{a}__{b}", "none", "none", "none", count,
                      basis="pooled")

    # ---- f07
    m = md("f07", "rv_1s")
    rb.emit_dist("f07", "rv_1s", "all", "all", "none", "none", "none",
                 m["unit"], {w: [rv] for w, rv in
                             f07["rv_by_window"].items()}, m["bases"])
    for metric, val in (("tercile_lo", f07["tercile_lo"]),
                        ("tercile_hi", f07["tercile_hi"])):
        rb.add("f07", metric, "all", "all", "value", "none", "none",
               "none", "none", md("f07", metric)["unit"], "ok", val)
    for segment in segs("vol_tercile"):
        rb.emit_count("f07", "tercile_window_count", "vol_tercile",
                      segment, "none", "none", "none",
                      f07["tercile_window_counts"].get(segment, 0))
    for axis in md("f07", "regime_cross_count")["axes"]:
        for segment in segs(axis):
            for variant in md("f07", "regime_cross_count")["variants"]:
                rb.emit_count(
                    "f07", "regime_cross_count", axis, segment, variant,
                    "none", "none",
                    f07["regime_cross_counts"][axis].get(
                        f"{variant}|{segment}", 0))
    rb.emit_count("f07", "regime_rows_not_in_roster_count", "all", "all",
                  "none", "none", "none",
                  f07["regime_recon"]["regime_rows_not_in_roster_count"])
    rb.emit_count("f07", "roster_windows_without_regime_count", "all",
                  "all", "none", "none", "none",
                  f07["regime_recon"]["roster_windows_without_regime_count"])

    # ---- f08 counts and diagnostics
    d1, tape = state["d1"], state["m15_tape"]
    cls = state["ana_d5_class_counts"]
    four = state["ana_d5_counts"]
    simple = {
        "tape_row_count": tape["m15_tape_rows"],
        "snapshot_count": d1["full_dedup_snapshots"],
        "dup_key_count": d1["duplicate_keys"],
        "excess_row_count": d1["excess_rows"],
        "pre_start_row_count": d1["pre_start_rows"],
        "post_end_row_count": d1["post_end_rows"],
        "post_end_window_count": d1["post_end_windows"],
        "analytical_snapshot_count": d1["analytical_snapshots"],
        "input_files_present_count": 11,
        "d7_out_of_range_count": f0102["d7_out_of_range_count"],
        "updates_per_min_undefined_window_count":
            f05["updates_per_min_undefined_window_count"],
        "neither_leg_valid_count": four["neither_leg_valid_count"],
        "not_both_legs_valid_count": four["not_both_legs_valid_count"],
        "depth_window_recon_missing_count":
            f0304["depth_window_recon_missing_count"],
        "f9_domain_refused_count": f09["f9_domain_refused_count"],
        "f9_effprice_ratio_mismatch_count":
            f09["f9_effprice_ratio_mismatch_count"],
        "f9_unmapped_count": f09["f9_unmapped_count"],
    }
    for metric, val in simple.items():
        rb.emit_count("f08", metric, "all", "all", "none", "none", "none",
                      val)
    for metric, key in (("d5_integrity_refused_count",
                         "d5_integrity_refused_count"),
                        ("d5_missing_count", "d5_missing_count"),
                        ("d5_boundary_count", "d5_boundary_count"),
                        ("d5_crossed_count", "d5_crossed_count"),
                        ("d5_two_sided_valid_count",
                         "d5_two_sided_valid_count"),
                        ("leg_invalid_count", "leg_invalid_count")):
        for leg in ("up", "dn"):
            rb.emit_count("f08", metric, "all", "all", "none", leg,
                          "none", cls[leg][key])
    for leg in ("up", "dn"):
        for side in ("bid", "ask"):
            sc = f0304["ladder_status_counts"][f"{leg}_{side}"]
            rb.emit_count("f08", "ladder_invalid_count", "all", "all",
                          "none", leg, side, sc.get("invalid", 0))
            rb.emit_count("f08", "best_mismatch_count", "all", "all",
                          "none", leg, side, sc.get("mismatch", 0))
            rb.add("f08", "depth_nonempty_share", "all", "all", "share",
                   "pooled", "none", leg, side, "fraction", "ok",
                   f0304["depth_nonempty_share"][f"{leg}_{side}"],
                   f0304["eligible_window_count"],
                   f0304["eligible_rows"])
        rb.emit_count("f08", "crossed_ladder_pair_count", "all", "all",
                      "none", leg, "none",
                      f0304["crossed_ladder_pair_count"][leg])
    for variant in ("age1", "age2", "age5"):
        age = int(variant[3:])
        for side in ("buy", "sell"):
            rb.emit_count("f08", "f9_unclassified_count", "all", "all",
                          variant, "none", side,
                          f09["unclassified_counts"][age].get(side, 0))

    # ---- f09
    fill_obs = f09["obs"]        # (wts, ttr, leg, side, shares, usdc)
    for metric, col in (("fill_shares", 4), ("fill_usdc", 5)):
        m = md("f09", metric)
        for leg in m["legs"]:
            for side in m["sides"]:
                obs = [(o[0], float(o[col]), o[1], None, None)
                       for o in fill_obs if o[2] == leg and o[3] == side]
                for axis in m["axes"]:
                    for segment in segs(axis):
                        rb.emit_dist("f09", metric, axis, segment, "none",
                                     leg, side, m["unit"],
                                     _group(_axis_filter(obs, axis,
                                                         segment)),
                                     m["bases"])
    m = md("f09", "fills_per_window")
    roster_w = list(state["roster"]["by_window"])
    for side in m["sides"]:
        bw = {w: [float(f09["per_window_counts"].get((w, side), 0))]
              for w in roster_w}
        rb.emit_dist("f09", "fills_per_window", "all", "all", "none",
                     "none", side, m["unit"], bw, m["bases"])
    m = md("f09", "maker_share")
    bw = {w: (f09["per_window_maker_buy"].get(w, 0), n)
          for (w, s), n in f09["per_window_counts"].items() if s == "buy"}
    rb.emit_share("f09", "maker_share", "all", "all", "none", "none",
                  "buy", m["unit"], bw, m["bases"])
    m = md("f09", "side_share")
    for side in m["sides"]:
        bw = {}
        for (w, s), n in f09["per_window_counts"].items():
            num, den = bw.get(w, (0, 0))
            bw[w] = (num + (n if s == side else 0), den + n)
        rb.emit_share("f09", "side_share", "all", "all", "none", "none",
                      side, m["unit"], bw, m["bases"])
    # n_windows for the two pooled SELL diagnostics = windows with at
    # least one valid mapped SELL (QMS #73 finding: two roster windows
    # have n_sell = 0 and must not be counted eligible)
    sell_windows = sum(1 for info in state["roster"]["by_window"].values()
                       if info["n_sell"] > 0)
    rb.add("f09", "sell_maker_share_unfiltered", "all", "all", "share",
           "pooled", "none", "none", "sell", "fraction", "ok",
           f09["all_valid_mapped_sell_maker"]
           / f09["all_valid_mapped_sell"], sell_windows,
           f09["all_valid_mapped_sell"])
    rb.add("f09", "taker_sell_phantom_share", "all", "all", "share",
           "pooled", "none", "none", "sell", "fraction", "ok",
           (f09["all_valid_mapped_sell"]
            - f09["all_valid_mapped_sell_maker"])
           / f09["all_valid_mapped_sell"], sell_windows,
           f09["all_valid_mapped_sell"])
    m = md("f09", "location_share")
    for variant in m["variants"]:
        age = int(variant[3:])
        pooled_loc = f09["location_counts"][age]
        pw_loc = f09["location_counts_per_window"][age]
        pw_cls = f09["classified_per_window"][age]
        for leg in m["legs"]:
            for side in m["sides"]:
                for segment in segs("location_bin"):
                    bw = {}
                    for (w, lg, sd), den in pw_cls.items():
                        if lg != leg or sd != side:
                            continue
                        bw[w] = (pw_loc.get((w, leg, side, segment), 0),
                                 den)
                    rb.emit_share("f09", "location_share", "location_bin",
                                  segment, variant, leg, side, m["unit"],
                                  bw, m["bases"])

    # ---- f10 (ledger-authoritative per-window values)
    pw10 = f10["per_window"]
    for metric in ("pnl", "pair_cost", "comp_winner", "sellback",
                   "buy_usd"):
        m = md("f10", metric)
        bw = {w: [float(v[metric])] for w, v in pw10.items()
              if v[metric] is not None}
        rb.emit_dist("f10", metric, "all", "all", "none", "none", "none",
                     m["unit"], bw, m["bases"])
    rb.add("f10", "pnl_total", "all", "all", "value", "none", "none",
           "none", "none", "usd", "ok", Decimal(f10["pnl_total"]))
    m = md("f10", "pos_pnl_rate")
    bw = {w: (1 if v["pnl"] > 0 else 0, 1) for w, v in pw10.items()}
    rb.emit_share("f10", "pos_pnl_rate", "all", "all", "none", "none",
                  "none", m["unit"], bw, m["bases"])
    rb.add("f10", "fills_usd_sum_reconciliation", "all", "all", "value",
           "pooled", "none", "none", "none", "usd", "ok",
           f09["mapped_usdc_sum"])
    return rb


def _row_value(rows: dict, family, metric, segment_axis, segment,
               statistic, basis, variant="none", leg="none",
               side="none") -> str:
    """Fetch one serialized row value for the report — every quoted
    number in the report is a certified CSV row value (QMS #62
    clarification 6)."""
    pk = (family, "m15", metric, segment_axis, segment, statistic, basis,
          variant, leg, side)
    return rows[pk]["value"]


def build_report(rows: dict) -> str:
    """outputs/factsheet_m15.md — every number is quoted verbatim from
    an emitted CSV row (deterministic; no timestamps)."""
    v = lambda *a, **k: _row_value(rows, *a, **k)
    lines = [
        "# Market Factsheet — Polymarket BTC Up/Down 15-minute (m15)",
        "",
        "**Provenance.** Deterministic output of `build_factsheet.py"
        " --root <POLYBOT_ROOT> --market m15` under measurement contract"
        " v0.8: every input is pinned by sha256 in"
        " `input_identity_manifest.json` and verified before parsing;"
        " every run-time gate refuses on mismatch; two independent"
        " statistics passes must serialize byte-identically before"
        " anything is written. The data is the March 2026 overlap"
        " dataset (478-window roster) — a single month of one venue's"
        " one market, describing the study wallet's era; nothing here"
        " is a forecast.",
        "",
        "**Scope of quotation.** Every statistic quoted below is fetched"
        " verbatim, by primary key, from `outputs/csv/f{NN}_m15.csv` at"
        " report generation; the surrounding prose (procedure names,"
        " thresholds, section descriptions) is structural description,"
        " not certified measurement. Statistics follow the frozen D8"
        " procedure: `primary` = equal-weight mixture of window"
        " distributions (weighted Hazen quantiles; window-level"
        " bootstrap CIs, B=2,000); `pooled` = unweighted, labeled.",
        "",
        "## F1 — Spread",
        "",
        f"- Primary median quoted spread: UP {v('f01','spread','all','all','p50','primary',leg='up')},"
        f" DN {v('f01','spread','all','all','p50','primary',leg='dn')}"
        f" (means {v('f01','spread','all','all','mean','primary',leg='up')} /"
        f" {v('f01','spread','all','all','mean','primary',leg='dn')}).",
        "",
        "## F2 — Tick and grid",
        "",
        f"- Share of two-sided-valid UP quotes with spread = $0.010:"
        f" {v('f02','spread_eq_0p010_share','all','all','share','primary',leg='up')}"
        f" (pooled {v('f02','spread_eq_0p010_share','all','all','share','pooled',leg='up')});"
        f" spread <= $0.010:"
        f" {v('f02','spread_le_0p010_share','all','all','share','primary',leg='up')}.",
        f"- Share of both-legs-valid snapshots with all four quotes on"
        f" the $0.01 grid:"
        f" {v('f02','all_prices_on_0p01_grid_share','all','all','share','primary')}"
        f" (pooled {v('f02','all_prices_on_0p01_grid_share','all','all','share','pooled')}).",
        "",
        "## F3/F4 — Depth and imbalance",
        "",
        f"- Primary median size at best: UP bid"
        f" {v('f03','depth_best','all','all','p50','primary',leg='up',side='bid')},"
        f" UP ask {v('f03','depth_best','all','all','p50','primary',leg='up',side='ask')},"
        f" DN bid {v('f03','depth_best','all','all','p50','primary',leg='dn',side='bid')},"
        f" DN ask {v('f03','depth_best','all','all','p50','primary',leg='dn',side='ask')} shares.",
        f"- Primary median cumulative depth within $0.03 of best (UP bid):"
        f" {v('f03','depth_within','all','all','p50','primary',variant='d0p03',leg='up',side='bid')} shares.",
        f"- Primary mean book imbalance at best (UP):"
        f" {v('f04','imbalance_best','all','all','mean','primary',leg='up')}.",
        "",
        "## F5 — Update intensity and coverage",
        "",
        f"- Primary mean updates/min:"
        f" {v('f05','updates_per_min','all','all','mean','primary')}"
        f" (median {v('f05','updates_per_min','all','all','p50','primary')}).",
        f"- Primary mean inter-snapshot gap:"
        f" {v('f05','gap','all','all','mean','primary')} s"
        f" (p99 {v('f05','gap','all','all','p99','primary')} s).",
        f"- Stale-time share at the 5 s threshold:"
        f" {v('f05','stale_time_share','all','all','share','primary',variant='thr5')}.",
        "",
        "## F6 — Time in state",
        "",
        f"- Probability-state time share at cap 5 s, p40_60:"
        f" {v('f06','prob_time_share','prob','p40_60','share','primary',variant='cap5')};"
        f" p95_100: {v('f06','prob_time_share','prob','p95_100','share','primary',variant='cap5')}.",
        f"- Unobserved-stale share at cap 5 s:"
        f" {v('f06','unobserved_stale_share','all','all','share','primary',variant='cap5')};"
        f" unobserved-invalid (UP):"
        f" {v('f06','unobserved_invalid_share','all','all','share','primary',variant='cap5',leg='up')}.",
        "",
        "## F7 — BTC volatility regimes",
        "",
        f"- Primary mean 1 s realized volatility:"
        f" {v('f07','rv_1s','all','all','mean','primary')}"
        f" (tercile cuts {v('f07','tercile_lo','all','all','value','none')} /"
        f" {v('f07','tercile_hi','all','all','value','none')}; window counts"
        f" {v('f07','tercile_window_count','vol_tercile','ter1','count','none')}/"
        f"{v('f07','tercile_window_count','vol_tercile','ter2','count','none')}/"
        f"{v('f07','tercile_window_count','vol_tercile','ter3','count','none')}).",
        "",
        "## F8 — Run-time gates (all enforced at build)",
        "",
        f"- Analytical snapshots {v('f08','analytical_snapshot_count','all','all','count','none')}"
        f" of {v('f08','snapshot_count','all','all','count','none')} deduped"
        f" (tape rows {v('f08','tape_row_count','all','all','count','none')}).",
        f"- Per-leg invalid (UP/DN):"
        f" {v('f08','leg_invalid_count','all','all','count','none',leg='up')} /"
        f" {v('f08','leg_invalid_count','all','all','count','none',leg='dn')}"
        f" — every invalid analytical leg is class `missing`"
        f" ({v('f08','d5_missing_count','all','all','count','none',leg='up')} /"
        f" {v('f08','d5_missing_count','all','all','count','none',leg='dn')}).",
        f"- Depth: zero invalid ladders (e.g. UP bid"
        f" {v('f08','ladder_invalid_count','all','all','count','none',leg='up',side='bid')}),"
        f" best-mismatches UP bid"
        f" {v('f08','best_mismatch_count','all','all','count','none',leg='up',side='bid')} /"
        f" UP ask {v('f08','best_mismatch_count','all','all','count','none',leg='up',side='ask')} /"
        f" DN bid {v('f08','best_mismatch_count','all','all','count','none',leg='dn',side='bid')} /"
        f" DN ask {v('f08','best_mismatch_count','all','all','count','none',leg='dn',side='ask')};"
        f" roster windows without book rows:"
        f" {v('f08','depth_window_recon_missing_count','all','all','count','none')}.",
        f"- F9: domain refusals {v('f08','f9_domain_refused_count','all','all','count','none')};"
        f" effective-price mismatches {v('f08','f9_effprice_ratio_mismatch_count','all','all','count','none')};"
        f" unmapped (beyond the overlap roster)"
        f" {v('f08','f9_unmapped_count','all','all','count','none')}.",
        "",
        "## F9 — Target-wallet fill behavior",
        "",
        f"- Maker share of behavioral buys:"
        f" {v('f09','maker_share','all','all','share','primary',side='buy')}"
        f" (pooled {v('f09','maker_share','all','all','share','pooled',side='buy')}).",
        f"- Behavioral side shares (buy/sell):"
        f" {v('f09','side_share','all','all','share','pooled',side='buy')} /"
        f" {v('f09','side_share','all','all','share','pooled',side='sell')}.",
        f"- Unfiltered SELL diagnostics: maker share"
        f" {v('f09','sell_maker_share_unfiltered','all','all','share','pooled',side='sell')},"
        f" phantom-taker share"
        f" {v('f09','taker_sell_phantom_share','all','all','share','pooled',side='sell')}.",
        f"- Location at the 2 s age cap (UP buys): at-bid share"
        f" {v('f09','location_share','location_bin','eq_bid','share','pooled',variant='age2',leg='up',side='buy')},"
        f" inside-spread"
        f" {v('f09','location_share','location_bin','inside','share','pooled',variant='age2',leg='up',side='buy')}.",
        "",
        "## F10 — Settlement-aware wallet economics",
        "",
        f"- Total PnL {v('f10','pnl_total','all','all','value','none')} USD"
        f" (gated exact); positive-PnL window rate"
        f" {v('f10','pos_pnl_rate','all','all','share','primary')}.",
        f"- Primary mean per-window PnL"
        f" {v('f10','pnl','all','all','mean','primary')} USD; pair cost"
        f" median {v('f10','pair_cost','all','all','p50','primary')}.",
        f"- Fill-USD reconciliation (one labeled pooled scalar):"
        f" {v('f10','fills_usd_sum_reconciliation','all','all','value','pooled')} USD.",
        "",
        "## Scope and interpretation boundaries (binding)",
        "",
        "- **Snapshot basis.** All F1–F6 book measurements are computed"
        " from throttled book SNAPSHOTS at roughly one-second effective"
        " cadence — not from an order-by-order book reconstruction."
        " Sub-second dynamics, queue positions, and intra-second events"
        " are outside what this data can support.",
        "- **Historical, not evidence.** Every result here is a"
        " historical description of March 2026 — a hypothesis source"
        " and calibration input, never confirmatory economic evidence"
        " for any strategy, and never a forecast.",
        "- **What F10 is and is not.** F10 is target-wallet,"
        " ledger-authoritative settlement and cash-flow accounting."
        " It does not attribute PnL between spread capture and"
        " directional exposure, and it is neither market-making"
        " expected value nor evidence of strategy profitability.",
        "- All F9/F10 results are target-wallet behavior and economics,"
        " never venue-wide flow; no sub-second timing is claimed; no"
        " fee metric exists (contract v0.7 struck them).",
        "",
    ]
    return "\n".join(lines)


def s5_run(root: Path, contract_dir: Path = CONTRACT_DIR,
           write: bool = True) -> dict:
    """S5 orchestration: the certified S1–S4 pipeline (every gate), then
    the full row build TWICE (independent statistic + bootstrap passes;
    byte-identical serialization gate), the output CSVs, and the
    report."""
    record, state = _s4_core(root, contract_dir)
    manifest, _ = load_manifests(contract_dir)
    rule_support = expected_rule_rows(state, manifest)
    rb1 = build_all_rows(state, manifest)
    blobs1 = rb1.gate_and_serialize(expected_rule_rows=rule_support)
    rb2 = build_all_rows(state, manifest)
    blobs2 = rb2.gate_and_serialize(expected_rule_rows=rule_support)
    if blobs1 != blobs2:
        raise FactsheetRefused(
            "two-run gate: independent builds are not byte-identical")
    report = build_report(rb1.rows)
    if build_report(rb2.rows) != report:
        raise FactsheetRefused("two-run gate: reports differ")
    out_dir = Path(__file__).resolve().parent / OUTPUTS_DIRNAME
    if write:
        (out_dir / "csv").mkdir(parents=True, exist_ok=True)
        for fam, blob in sorted(blobs1.items()):
            with open(out_dir / "csv" / f"{fam}_m15.csv", "wb") as fh:
                fh.write(blob)
        with open(out_dir / "factsheet_m15.md", "w", encoding="utf-8",
                  newline="\n") as fh:
            fh.write(report)
        (out_dir / "volatile").mkdir(parents=True, exist_ok=True)
        import datetime
        with open(out_dir / "volatile" / "run_provenance.txt", "w",
                  encoding="utf-8") as fh:
            fh.write(f"built_utc={datetime.datetime.now(datetime.timezone.utc).isoformat()}\n"
                     f"python={os.sys.version.split()[0]}\n")
    record["f_outputs"] = {
        "total_rows": len(rb1.rows),
        "rows_per_family": {fam: blob.decode('utf-8').count('\n') - 1
                            for fam, blob in sorted(blobs1.items())},
        "csv_sha256": {fam: hashlib.sha256(blob).hexdigest()
                       for fam, blob in sorted(blobs1.items())},
        "report_sha256": hashlib.sha256(
            report.encode("utf-8")).hexdigest(),
        "two_run_gate": "byte-identical",
        "written": bool(write),
    }
    return record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    ap.add_argument("--market", default="m15")
    ap.add_argument("--stage", default="s5",
                    choices=["s1", "s2", "s3", "s4", "s5"])
    args = ap.parse_args()
    if args.market != "m15":
        raise SystemExit(
            f"--market {args.market} is out of scope under the v0.8 "
            "m15-only override — refusing")
    runner = {"s1": s1_run, "s2": s2_run, "s3": s3_run,
              "s4": s4_run, "s5": s5_run}[args.stage]
    record = runner(Path(args.root))
    print(json.dumps(record, indent=2, sort_keys=True))
    if args.stage == "s5":
        print("\nS5: deterministic outputs written under outputs/ "
              "(two-run byte-identical gate enforced in-process).")
    else:
        print(f"\n{args.stage.upper()} verification record only — no "
              "project output artifact was written.")


if __name__ == "__main__":
    main()
