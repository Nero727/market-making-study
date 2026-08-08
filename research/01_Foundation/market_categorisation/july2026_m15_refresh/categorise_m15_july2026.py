"""July-2026 m15 refresh of the market categorisation (drift check).

Revision 3 — applies the six QMS #29 findings: corrected edge-window
session counts (n_sessions_contributing = 3 on the restart-spanning
windows, the momentary stub being the third contributor) plus an ENFORCED
single-session primary invariant; the taxonomy pin verified on EVERY call
over canonical-LF bytes (post-load mutation refused, unchanged CRLF
checkout accepted); the loader duration asserted equal to the imported
DURATION before processing; creator-docstring, report-interpretation, and
TASKS-qualification corrections. On top of revision 2's seven QMS #28
findings: the PRIMARY population is the windows whose full lifetime lies
inside ONE capture session (2,363); the eight session-edge windows are
quarantined into a separately labelled diagnostics population and never
enter the drift comparison; the committed input-tape manifest is verified
at runtime BEFORE any analysis, refusing on any mismatch; the line census
names what was scanned vs retained vs joined.

PROVENANCE, stated precisely (finding 2): imported UNCHANGED from the
QMS #10-approved ../categorise_markets.py (blob verified against a pinned
sha256 before import): prob_band, tie_safe_crossings, window_features,
categorise, DURATION, PROB_LABELS — i.e. the probability partition, the
crossing rule, the 60 s carry semantics, the decision rule, every
threshold, and the label precedence. NEWLY IMPLEMENTED HERE (audited in
this module, not inherited): the recorder_v2 event parsing, the
event-second snapshot construction (last event in a second wins), the
in-window filter (window_ts <= int(t) <= window_ts + 900; int() of a
positive epoch = floor, so a fractional second belongs to the second it
started in), the two-sided-validity/midpoint bridge, the session census
and the primary/edge population split, the BIN join, and the
volatility-tercile bridge.

No winner label exists on this tape; the March label-consistency check has
no July counterpart.

Usage:
    python categorise_m15_july2026.py [--raw-dir "G:/Meine Ablage/recorder_v2_raw"]
Outputs (next to this script):
    outputs/windows_categorised_m15_july.csv   - PRIMARY population only
    outputs/edge_window_diagnostics.csv        - the session-edge windows
    outputs/summary_july_m15.json              - headline numbers (primary)
    outputs/capture_census.json                - sessions, gaps, populations
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MARCH_PATH = HERE.parent / "categorise_markets.py"
MANIFEST_PATH = HERE / "outputs" / "input_tape_manifest.json"

# The QMS #10-approved taxonomy blob (byte-equal to 59adaa1's copy; verified
# by Sol in QMS #28). Import refuses if the file on disk differs.
EXPECTED_TAXONOMY_SHA256 = \
    "d4e295b063346ced2df542d8981ed0a4d9d1d8924f5a3714b3c7949c63a55ac3"

MARKET = "m15"
DUR = 900
SLUG_TOKEN = b'"slug":"btc-updown-15m-'
UP_TOKEN = b'"leg":"UP"'
BIN_TOKEN = b'"src":"BIN"'
FNAME_RE = re.compile(r"recorder_(\d+)_(\d{8})\.jsonl\.gz$")

_march = None


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_lf(p: Path) -> str:
    """Canonical-LF sha256 — the declared git-blob identity convention.
    CRLF is normalized before hashing, so an unchanged CRLF checkout of the
    approved module is accepted while any content change is refused
    (QMS #29 finding 2)."""
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def taxonomy(path: Path = MARCH_PATH,
             expected_sha: str = EXPECTED_TAXONOMY_SHA256):
    """Hash-gate the March module ON EVERY CALL (canonical-LF bytes), and
    only THEN return the cached import — a cache returned before hashing
    would accept a post-load mutation of the file (QMS #29 finding 2)."""
    global _march
    actual = sha256_lf(path)
    if actual != expected_sha:
        sys.exit(f"REFUSED: taxonomy module {path.name} canonical-LF sha256 "
                 f"{actual} != pinned {expected_sha}")
    if _march is None:
        spec = importlib.util.spec_from_file_location("categorise_markets", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _march = mod
    return _march


def verify_input_tape(raw_dir: Path, manifest_path: Path = MANIFEST_PATH) -> dict:
    """Verify the on-disk tape against the COMMITTED manifest: exact
    recorder-file set, byte sizes, and sha256 values. Refuses on missing,
    extra, or changed files. Distinct from manifest CREATION
    (make_input_manifest.py). Scope = recorder_*.jsonl.gz + the producer's
    MANIFEST.txt, exactly as pinned."""
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    pinned = {e["name"]: e for e in man["files"]}
    on_disk = {p.name for p in raw_dir.glob("recorder_*.jsonl.gz")}
    on_disk |= {"MANIFEST.txt"} if (raw_dir / "MANIFEST.txt").exists() else set()

    problems = []
    missing = sorted(set(pinned) - on_disk)
    extra = sorted(on_disk - set(pinned))
    problems += [f"missing pinned file: {n}" for n in missing]
    problems += [f"extra unpinned file: {n}" for n in extra]
    for name, e in sorted(pinned.items()):
        if name in missing:
            continue
        p = raw_dir / name
        size = p.stat().st_size
        if size != e["bytes"]:
            problems.append(f"size mismatch {name}: {size} != {e['bytes']}")
            continue
        h = sha256_file(p)
        if h != e["sha256"]:
            problems.append(f"sha256 mismatch {name}: {h} != {e['sha256']}")
    if problems:
        sys.exit("REFUSED: input tape does not match the committed manifest "
                 f"({len(problems)} problem(s)):\n  " + "\n  ".join(problems))
    return man


def two_sided_mid(bid, ask):
    """The audited validity rule (March load_snapshots step): both sides
    present, bid > 0, ask < 1, bid <= ask -> (mid, spread); else NaN."""
    if bid is None or ask is None:
        return math.nan, math.nan
    if bid > 0 and ask < 1 and bid <= ask:
        return (bid + ask) / 2, ask - bid
    return math.nan, math.nan


def stream_tape(raw_dir: Path):
    """One pass over every recorder file, chronological (name sort =
    session id then day; session ids increase with time).

    Census semantics (QMS #28 finding 4): `*_decoded` counts JSON-decoded
    events among byte-token-matched candidate lines — NOT events used in
    features; lines without the m15-UP or BIN tokens are never decoded, so
    `malformed_relevant_candidate_lines` covers candidates only.

    Returns books {wts: {sec: (t, bid, ask)}}, window_sessions {wts: set},
    btc {sec: (t, px)}, sessions {sid: [first_t, last_t]}, counters.
    """
    books: dict[int, dict[int, tuple]] = {}
    window_sessions: dict[int, set] = {}
    btc: dict[int, tuple] = {}
    sessions: dict[int, list] = {}
    n_lines = n_book = n_bin = n_bad = n_outside = 0

    files = sorted(raw_dir.glob("recorder_*.jsonl.gz"))
    if not files:
        sys.exit(f"no recorder_*.jsonl.gz under {raw_dir}")
    for f in files:
        session = int(FNAME_RE.search(f.name).group(1))
        print(f"  reading {f.name} ...", flush=True)
        with gzip.open(f, "rb") as fh:
            for line in fh:
                n_lines += 1
                is_book = SLUG_TOKEN in line and UP_TOKEN in line
                is_bin = (not is_book) and BIN_TOKEN in line
                if not (is_book or is_bin):
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    n_bad += 1
                    continue
                t = ev["t"]
                span = sessions.setdefault(session, [t, t])
                span[0], span[1] = min(span[0], t), max(span[1], t)
                sec = int(t)
                if is_bin:
                    n_bin += 1
                    prev = btc.get(sec)
                    if prev is None or t >= prev[0]:
                        btc[sec] = (t, ev["px"])
                    continue
                n_book += 1
                wts = ev["wts"]
                # in-window rule: window_ts <= int(t) <= window_ts + DUR
                if not (wts <= sec <= wts + DUR):
                    n_outside += 1
                    continue
                w = books.setdefault(wts, {})
                prev = w.get(sec)
                if prev is None or t >= prev[0]:
                    w[sec] = (t, ev.get("bid"), ev.get("ask"))
                window_sessions.setdefault(wts, set()).add(session)
    counters = {
        "lines_scanned": n_lines,
        "m15_up_book_events_decoded": n_book,
        "bin_events_decoded": n_bin,
        "malformed_relevant_candidate_lines": n_bad,
        "outside_window_book_events_dropped": n_outside,
    }
    return books, window_sessions, btc, sessions, counters


def expected_windows(sessions: dict) -> set:
    """Windows whose FULL [wts, wts+DUR] lifetime lies inside one observed
    session span — the ruled primary population (QMS #28 finding 1)."""
    exp = set()
    for lo, hi in sessions.values():
        w0 = math.ceil(lo / DUR) * DUR
        while w0 + DUR <= hi:
            exp.add(w0)
            w0 += DUR
    return exp


def window_frame(secs: dict, btc: dict) -> tuple[pd.DataFrame, int]:
    """Shape one window's per-second events into the exact frame the
    audited window_features() expects (ts/mid/spread/btc, sorted by ts).
    Also returns how many retained seconds joined a same-second BIN price."""
    ts = np.array(sorted(secs), dtype=np.int64)
    mids, spreads = zip(*(two_sided_mid(secs[s][1], secs[s][2]) for s in ts))
    px = [btc[s][1] if s in btc else math.nan for s in ts]
    joined = sum(1 for s in ts if s in btc)
    return pd.DataFrame({"ts": ts, "mid": mids, "spread": spreads,
                         "btc": px}), joined


def categorise_windows(books, window_sessions, btc, expected) -> tuple:
    """Audited features + labels for every window with data, split into the
    PRIMARY population (fully inside one session) and the session-EDGE
    diagnostics population. Vol terciles are computed on the primary only."""
    march = taxonomy()
    rows, bin_joined = [], 0
    for wts in sorted(books):
        g, joined = window_frame(books[wts], btc)
        bin_joined += joined
        row = march.window_features(g, MARKET, wts)
        row["n_sessions_contributing"] = len(window_sessions[wts])
        rows.append(row)
    win = pd.DataFrame(rows)
    win["category"] = win.apply(march.categorise, axis=1)
    win["implied_winner"] = np.select(
        [win.final_mid > 0.5, win.final_mid < 0.5], ["UP", "DOWN"],
        default="TIED")

    primary = win[win.window_ts.isin(expected)].copy()
    edge = win[~win.window_ts.isin(expected)].copy()

    # Primary membership REQUIRES single-session contribution (QMS #29
    # finding 1): expected-ness alone would silently admit a stitched
    # window if session spans ever overlapped.
    stitched = primary[primary.n_sessions_contributing != 1]
    if len(stitched):
        sys.exit(f"REFUSED: {len(stitched)} expected-full-session window(s) "
                 "received events from more than one session (overlapping "
                 f"captures): {sorted(int(w) for w in stitched.window_ts)}")

    primary["vol_tercile"] = ""
    sel = primary.btc_vol_1s.notna()
    if sel.any():
        q1, q2 = primary.loc[sel, "btc_vol_1s"].quantile([1 / 3, 2 / 3])
        primary.loc[sel, "vol_tercile"] = np.select(
            [primary.loc[sel, "btc_vol_1s"] <= q1,
             primary.loc[sel, "btc_vol_1s"] <= q2],
            ["low", "mid"], default="high")
    return primary, edge, bin_joined


def run_analysis(raw_dir: Path, manifest_path: Path = MANIFEST_PATH,
                 march_path: Path = MARCH_PATH,
                 expected_sha: str = EXPECTED_TAXONOMY_SHA256) -> dict:
    """The full pipeline: verify pins -> stream -> census -> split ->
    features/labels. Returns everything main() writes, for testability."""
    verify_input_tape(raw_dir, manifest_path)
    march = taxonomy(march_path, expected_sha)
    if DUR != march.DURATION[MARKET]:
        sys.exit(f"REFUSED: loader DUR {DUR} != imported "
                 f"DURATION[{MARKET!r}] {march.DURATION[MARKET]}")

    print("step 1: streaming the recorder tape (m15 UP books + BIN) ...")
    books, window_sessions, btc, sessions, counters = stream_tape(raw_dir)
    counters["snapshot_seconds_retained"] = sum(len(v) for v in books.values())
    counters["bin_price_seconds_captured"] = len(btc)
    counters["semantics_note"] = (
        "*_decoded = JSON-decoded events among byte-token-matched candidate "
        "lines, NOT events used in features; snapshot_seconds_retained and "
        "snapshot_seconds_bin_joined count PER-WINDOW seconds - under the "
        "inclusive in-window rule a boundary second belongs to two adjacent "
        "windows, so bin_joined can exceed bin_price_seconds_captured "
        "(distinct wall-clock seconds)")

    expected = expected_windows(sessions)
    present = set(books)
    missing = sorted(expected - present)

    print("step 2: audited per-window features + labels ...")
    primary, edge, joined = categorise_windows(
        books, window_sessions, btc, expected)
    counters["snapshot_seconds_bin_joined"] = joined

    dec = primary.decision_frac.dropna()
    march = taxonomy()
    summary = {
        "population_rule": "PRIMARY = windows whose full [wts, wts+900] lies "
                           "inside one capture session (QMS #28 ruling); "
                           "session-edge windows are diagnostics only",
        "windows_primary": int(len(primary)),
        "windows_edge_diagnostics": int(len(edge)),
        "windows_with_no_data": len(missing),
        "categories": primary.category.value_counts().to_dict(),
        "category_pct": (primary.category.value_counts(normalize=True) * 100)
        .round(1).to_dict(),
        "middle_heavy_windows": int(primary.middle_heavy.sum()),
        "middle_heavy_decomposition":
            primary[primary.middle_heavy].category.value_counts().to_dict(),
        "median_coverage": round(float(primary.coverage.median()), 3),
        "median_valid_state_share":
            round(float(primary.valid_state_share_of_window.median()), 3),
        "median_updates_per_min":
            round(float(primary.updates_per_min.median()), 1),
        "median_spread": float(primary.median_spread.median()),
        "decision_defined_windows": int(len(dec)),
        "median_decision_frac": round(float(dec.median()), 3) if len(dec) else None,
        "mean_crossings_05": round(float(primary.crossings_05.mean()), 2),
        "time_share_means_pct": {
            lbl: round(float(primary[f"time_share_{lbl}"].mean()) * 100, 1)
            for lbl in march.PROB_LABELS},
        "category_by_vol": {
            t: primary[primary.vol_tercile == t].category.value_counts().to_dict()
            for t in ("low", "mid", "high")},
        "implied_winner_counts": primary.implied_winner.value_counts().to_dict(),
        "line_census": counters,
        "pins_verified": {"input_tape_manifest": True,
                          "taxonomy_sha256": expected_sha},
    }
    census = {
        "sessions": {str(s): {"first_t": lo, "last_t": hi,
                              "span_hours": round((hi - lo) / 3600, 2)}
                     for s, (lo, hi) in sorted(sessions.items())},
        "expected_full_session_windows": len(expected),
        "primary_windows_with_data": int(len(primary)),
        "edge_windows_with_data": int(len(edge)),
        "missing_window_ts": missing,
        "edge_window_ts": sorted(int(w) for w in edge.window_ts),
    }
    return {"summary": summary, "census": census,
            "primary": primary, "edge": edge}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default=r"G:\Meine Ablage\recorder_v2_raw")
    args = ap.parse_args()

    print("step 0: verifying input-tape manifest + taxonomy pin ...")
    res = run_analysis(Path(args.raw_dir))

    out_dir = HERE / "outputs"
    out_dir.mkdir(exist_ok=True)
    res["primary"].to_csv(out_dir / "windows_categorised_m15_july.csv",
                          index=False)
    res["edge"].to_csv(out_dir / "edge_window_diagnostics.csv", index=False)
    with open(out_dir / "summary_july_m15.json", "w", encoding="utf-8") as fh:
        json.dump(res["summary"], fh, indent=2)
    with open(out_dir / "capture_census.json", "w", encoding="utf-8") as fh:
        json.dump(res["census"], fh, indent=2)

    s = res["summary"]
    print(f"\n=== m15 July 2026 PRIMARY: {s['windows_primary']} windows "
          f"({s['windows_edge_diagnostics']} edge diagnostics, "
          f"{s['windows_with_no_data']} missing) ===")
    print("categories :", s["categories"])
    print("category % :", s["category_pct"])
    print("middle-heavy:", s["middle_heavy_windows"],
          s["middle_heavy_decomposition"])
    print("median coverage:", s["median_coverage"],
          "| valid-state share:", s["median_valid_state_share"],
          "| updates/min:", s["median_updates_per_min"],
          "| median spread:", s["median_spread"])
    print(f"decision defined in {s['decision_defined_windows']},"
          f" median point {s['median_decision_frac']}"
          f" | mean tie-safe crossings {s['mean_crossings_05']}")
    print("avg time share per band %:", s["time_share_means_pct"])
    print("category by vol tercile:", s["category_by_vol"])
    print("line census:", s["line_census"])
    print("\nwrote", out_dir / "summary_july_m15.json")


if __name__ == "__main__":
    main()
