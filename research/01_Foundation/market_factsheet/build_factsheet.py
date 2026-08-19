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

S1 EMITS NOTHING TO DISK (no partial CSVs, no partial gate outputs — the
no-partial-output convention). Run as a script it prints the S1
verification record. Outputs, report, and navigation updates arrive only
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

# --- frozen tape headline gates (DATA_AUDIT §2, carried by v0.4 F8) ---------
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


# ---------------------------------------------------------------------------
# Contract loading and closed-identity expansion
# ---------------------------------------------------------------------------

def load_manifests(contract_dir: Path = CONTRACT_DIR) -> tuple[dict, dict]:
    out = json.loads((contract_dir / "output_identifier_manifest.json")
                     .read_text(encoding="utf-8"))
    inp = json.loads((contract_dir / "input_identity_manifest.json")
                     .read_text(encoding="utf-8"))
    for name, m in (("output", out), ("input", inp)):
        if m.get("spec_version") != "v0_8":
            raise FactsheetRefused(
                f"{name} manifest spec_version {m.get('spec_version')!r} != v0_8")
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
    input is parsed or ingested anywhere in the build. All mismatches are
    collected and reported together; any failure refuses the build."""
    entries = inp_manifest if isinstance(inp_manifest, list) \
        else inp_manifest["inputs"]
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
        elif hashlib.sha256(raw).hexdigest() != ent["sha256"]:
            failures.append(f"{ent['path']}: sha256 mismatch")
    if failures:
        raise FactsheetRefused("input identity gate: " + "; ".join(failures))
    return len(entries)


# ---------------------------------------------------------------------------
# D1 — tape ingestion, last-wins dedup, analytical population, frozen gates
# ---------------------------------------------------------------------------

def d1_ingest(root: Path, tape_relpath: str = TAPE_RELPATH,
              headline_gates: dict = TAPE_HEADLINE_GATES,
              d1_gates: dict = D1_GATES_M15) -> dict:
    """Single streaming pass over the tape. Headline counts cover the whole
    tape (all markets — ingestion gates); dedup and the analytical
    population are m15-only under the v0.8 override. Every gate defaults
    to its frozen production value; fixture tests may pass their own
    expected values, but a gate always runs."""
    counts = {"data_rows": 0, "book_rows": 0, "buy_rows": 0,
              "sell_rows": 0, "window_rows": 0}
    m15_window_rows, m5_window_rows = set(), set()
    m15_book_rows = 0
    key_counts: Counter = Counter()
    last_by_key: dict[tuple[int, int], dict] = {}
    with gzip.open(root / tape_relpath, "rt", encoding="utf-8",
                   newline="") as fh:
        for row in csv.DictReader(fh):
            counts["data_rows"] += 1
            et = row["etype"]
            if et == "BOOK":
                counts["book_rows"] += 1
                if row["market"] == "m15":
                    m15_book_rows += 1
                    key = (int(row["window_ts"]), int(float(row["ts_unix"])))
                    key_counts[key] += 1
                    last_by_key[key] = row     # last row in file order wins
            elif et == "BUY":
                counts["buy_rows"] += 1
            elif et == "SELL":
                counts["sell_rows"] += 1
            elif et == "WINDOW":
                counts["window_rows"] += 1
                (m15_window_rows if row["market"] == "m15"
                 else m5_window_rows).add(int(row["window_ts"]))
    observed_headline = {**counts, "m15_windows": len(m15_window_rows),
                         "m5_windows": len(m5_window_rows)}
    for k, expect in headline_gates.items():
        if observed_headline[k] != expect:
            raise FactsheetRefused(
                f"tape headline gate {k}: {observed_headline[k]} != {expect}")

    full_dedup = len(last_by_key)
    duplicate_keys = sum(1 for c in key_counts.values() if c > 1)
    excess_rows = m15_book_rows - full_dedup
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
    return {"headline": observed_headline, "d1": observed,
            "analytical_rows": analytical,
            "m15_book_window_set": {k[0] for k in last_by_key}}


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
# S1 orchestration (no disk output; returns the verification record)
# ---------------------------------------------------------------------------

def s1_run(root: Path, contract_dir: Path = CONTRACT_DIR) -> dict:
    out_manifest, inp_manifest = load_manifests(contract_dir)
    identities = expand_closed_identities(out_manifest)
    n_inputs = verify_inputs(inp_manifest, root)   # ALL pins before ANY parse
    d1 = d1_ingest(root)
    d2 = d2_exclusion(root, d1["m15_book_window_set"])
    return {
        "closed_identity_count": len(identities),
        "f08_computable_now": {
            "input_files_present_count": n_inputs,
            "tape_row_count": d1["headline"]["data_rows"],
            "dup_key_count": d1["d1"]["duplicate_keys"],
            "analytical_snapshot_count": d1["d1"]["analytical_snapshots"],
            "pre_start_row_count": d1["d1"]["pre_start_rows"],
            "post_end_row_count": d1["d1"]["post_end_rows"],
            "post_end_window_count": d1["d1"]["post_end_windows"],
        },
        "tape_headline": d1["headline"],
        "d1_gates": d1["d1"],
        "d2_excluded_window_count": len(d2),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.environ.get("POLYBOT_ROOT"))
    ap.add_argument("--market", default="m15")
    args = ap.parse_args()
    if args.market != "m15":
        raise SystemExit(
            f"--market {args.market} is out of scope under the v0.8 "
            "m15-only override — refusing")
    record = s1_run(Path(args.root))
    print(json.dumps(record, indent=2, sort_keys=True))
    print("\nS1 verification record only — no files were written "
          "(no partial outputs before S5).")


if __name__ == "__main__":
    main()
