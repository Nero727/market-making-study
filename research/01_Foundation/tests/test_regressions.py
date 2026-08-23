"""Regression tests for the unit-testable code/output findings of the audit
rounds (QMS #5-family, #8, #11, #12; spread & depth #23-#26; July refresh
#28). Report- and documentation-level findings from those rounds are not
representable here and are NOT claimed.

Each test names the audit finding it guards. The audited scripts are
imported AS THEY ARE (no refactoring); inline logic is exercised through
synthetic fixture files laid out like the real data root.

Run:  pytest research/01_Foundation/tests/test_regressions.py -q
      (or: python test_regressions.py)
"""

from __future__ import annotations

import csv
import gzip
import importlib.util
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).parent


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, HERE.parent / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


cat = _load("cat", "market_categorisation/categorise_markets.py")
struct = _load("struct", "market_structure/characterise_market_structure.py")
parts = _load("parts", "market_structure/participants_check.py")
july = _load("july",
             "market_categorisation/july2026_m15_refresh/categorise_m15_july2026.py")
mim = _load("mim",
            "market_categorisation/july2026_m15_refresh/make_input_manifest.py")

FILL_FIELDS = ["fill_time", "block_number", "evt_index", "tx_hash", "order_hash",
               "role", "counterparty", "side", "token_id", "maker_asset_id",
               "taker_asset_id", "maker_amount", "taker_amount", "shares",
               "usdc_amount", "effective_price", "fee_usdc",
               "token_outcome_name", "question", "event_market_name"]


def make_fill(role, side, cp, shares="10", usdc="5", fee="0.1"):
    row = {k: "x" for k in FILL_FIELDS}
    row.update(role=role, side=side, counterparty=cp, shares=shares,
               usdc_amount=usdc, fee_usdc=fee,
               fill_time="2026-03-02 14:31:21.000 UTC", effective_price="0.5")
    return row


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FILL_FIELDS)
        w.writeheader()
        w.writerows(rows)


def make_root(tmp_path: Path, book_rows: list[dict]) -> Path:
    """A synthetic data root with a tiny gzipped tape at the real relative path."""
    tape = tmp_path / cat.TAPE
    tape.parent.mkdir(parents=True, exist_ok=True)
    cols = ["market", "window_ts", "etype", "ts_unix",
            "up_bid", "up_ask", "dn_bid", "dn_ask", "btc"]
    with gzip.open(tape, "wt", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in book_rows:
            w.writerow({c: r.get(c, "") for c in cols})
    return tmp_path


def book(ts, market="m5", window_ts=1000, ub=0.49, ua=0.51, db=0.49, da=0.51, btc=""):
    return dict(market=market, window_ts=window_ts, etype="BOOK", ts_unix=ts,
                up_bid=ub, up_ask=ua, dn_bid=db, dn_ask=da, btc=btc)


def snap(ts, mid=0.5, spread=0.02, btc=np.nan):
    """A row in the DERIVED form that window_features() actually receives
    (load_snapshots adds ts/mid/spread; raw columns are not read there)."""
    return {"ts": ts, "mid": mid, "spread": spread, "btc": btc}


# ---------------------------------------------------------------------------
# QMS #8 finding 1 — touches of exactly 0.5 are not side changes
# ---------------------------------------------------------------------------

def test_touch_of_half_is_not_a_crossing():
    assert cat.tie_safe_crossings(np.array([0.6, 0.5, 0.6])) == 0
    assert cat.tie_safe_crossings(np.array([0.4, 0.5, 0.6])) == 1
    assert cat.tie_safe_crossings(np.array([0.6, 0.4, 0.6, 0.4])) == 3
    assert cat.tie_safe_crossings(np.array([0.5, 0.5])) == 0


# ---------------------------------------------------------------------------
# QMS #8 finding 2 — explicit non-overlapping probability partition
# ---------------------------------------------------------------------------

def test_prob_band_boundaries():
    m = np.array([0.20, 0.21, 0.399, 0.40, 0.50, 0.60, 0.601, 0.799, 0.80])
    assert list(cat.prob_band(m)) == [0, 1, 1, 2, 2, 2, 3, 3, 4]


# ---------------------------------------------------------------------------
# QMS #8 finding 3 — final snapshot carries toward window end, capped
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("last_ts,expect", [(1300, 0.0), (1270, 30.0), (1100, 60.0)])
def test_final_snapshot_carry(last_ts, expect):
    g = pd.DataFrame([snap(last_ts)])
    out = cat.window_features(g, "m5", 1000)   # m5 window end = 1300
    assert out["valid_state_time_s"] == expect


# ---------------------------------------------------------------------------
# QMS #8 finding 4 — THIN_DATA gates on USABLE snapshots, not raw rows
# ---------------------------------------------------------------------------

def test_thin_gate_counts_usable_not_raw():
    rows = [snap(1000 + i, mid=np.nan, spread=np.nan) for i in range(40)]  # unusable
    rows += [snap(1050 + i) for i in range(5)]                             # usable
    g = pd.DataFrame(rows)
    out = cat.window_features(g, "m5", 1000)
    assert out["n_snapshots"] == 45 and out["n_usable_snapshots"] == 5
    assert cat.categorise(pd.Series(out)) == "THIN_DATA"


# ---------------------------------------------------------------------------
# QMS #5-family — dedup keep-last per second; nominal window bounds
# (pre-start dropped, post-end dropped, end-exact kept)
# ---------------------------------------------------------------------------

def test_dedup_and_nominal_window_bounds(tmp_path):
    rows = [
        book(999),                       # pre-start -> dropped
        book(1000, ub=0.30, ua=0.32),    # same-second duplicate, first
        book(1000, ub=0.40, ua=0.42),    # keep-LAST wins
        book(1300),                      # exactly at end -> kept (inclusive)
        book(1301),                      # post-end -> dropped
    ]
    b = cat.load_snapshots(make_root(tmp_path, rows))
    assert sorted(b.ts.tolist()) == [1000, 1300]   # exact retained set
    kept = b[b.ts == 1000].iloc[0]
    assert kept.up_bid == 0.40 and kept.up_ask == 0.42


# ---------------------------------------------------------------------------
# QMS #11 finding 3 — parity thresholds in exact grid units, no float noise
# ---------------------------------------------------------------------------

def test_parity_exact_grid_inclusive(tmp_path):
    rows = [
        # sum = 2.020 -> |s-2000| = 20 -> inside <=0.01 (inclusive), outside <=0.001
        book(1000, ub=0.50, ua=0.52, db=0.49, da=0.51),
        # sum = 2.021 -> 21 -> outside <=0.01
        book(1001, ub=0.50, ua=0.52, db=0.49, da=0.511),
        # sum = 2.000 -> 0 -> inside both
        book(1002, ub=0.49, ua=0.51, db=0.49, da=0.51),
    ]
    out = struct.tape_section(make_root(tmp_path, rows))["m5"]
    p = out["parity_quote_centre"]
    # the script rounds shares to 4 decimals; assert those exact values
    assert p["share_abs_le_0.01"] == round(2 / 3, 4)
    assert p["share_abs_le_0.001"] == round(1 / 3, 4)


# ---------------------------------------------------------------------------
# QMS #11 finding 1 / #12 finding 1 — phantom TAKER-SELL rows are excluded
# from the analytical population (participants AND the fill-grid claim)
# ---------------------------------------------------------------------------

def test_phantom_rows_excluded_from_participants(tmp_path):
    f = tmp_path / "fills.csv"
    write_csv(f, [
        make_fill("TAKER", "BUY", "cpA", usdc="5"),     # counterparty MADE
        make_fill("MAKER", "SELL", "cpB", usdc="5"),    # wallet made
        # phantom with a DISTINCTIVE huge value: any leak into value-based
        # statistics is loud (QMS #20 finding 3)
        make_fill("TAKER", "SELL", "cpC", usdc="1000000"),
    ])
    out = parts.market_section(f)
    assert out["raw_rows_in_file"] == 3
    assert out["phantom_taker_sell_rows_excluded"] == 1
    assert out["analytical_rows"] == 2
    assert out["distinct_counterparties"] == 2          # cpC invisible
    assert out["counterparty_addresses_acting_as_maker"] == 1
    assert out["wallet_maker_share_of_analytical"] == 0.5
    # value-based statistics must exclude the phantom's $1,000,000 too
    assert out["analytical_usdc"] == "10"
    assert out["volume_share_top"][1] == 0.5   # int key in-memory (str only in JSON)
    assert out["usdc_volume_where_counterparty_was_maker"] == 5.0


def test_phantom_rows_excluded_from_analytical_grid(tmp_path):
    root = tmp_path
    for rel in struct.FILLS.values():
        write_csv(root / rel, [
            make_fill("MAKER", "BUY", "cpA", shares="10", usdc="5"),      # 0.50 on grid
            # MAKER SELL must REMAIN analytical (a regression dropping all
            # SELLs would otherwise pass; QMS #20 finding 2)
            make_fill("MAKER", "SELL", "cpB", shares="10", usdc="3"),     # 0.30 on grid
            make_fill("TAKER", "SELL", "cpC", shares="3", usdc="1"),      # off-grid phantom
        ])
    out = struct.fills_section(root)["m15"]
    assert out["analytical_rows"] == 2
    assert out["exact_price_grid_analytical"] == {"0.01": 2}
    assert out["analytical_share_on_0.01_grid"] == 1.0
    assert out["exact_price_grid_raw_export_composition_only"]["finer_than_0.001"] == 1


# ---------------------------------------------------------------------------
# QMS #12 finding 2 direction-of-evidence guard — wallet-taker rows are the
# ONLY source of counterparty-maker volume
# ---------------------------------------------------------------------------

def test_counterparty_maker_volume_only_from_wallet_taker_rows(tmp_path):
    f = tmp_path / "fills.csv"
    write_csv(f, [
        make_fill("MAKER", "BUY", "cpA", usdc="100"),   # wallet made: NOT cp-maker volume
        make_fill("TAKER", "BUY", "cpB", usdc="7"),     # cp made: counts
    ])
    out = parts.market_section(f)
    assert out["usdc_volume_where_counterparty_was_maker"] == 7.0
    assert out["counterparty_addresses_acting_as_maker"] == 1


# ---------------------------------------------------------------------------
# QMS #8 finding 5 — band shares use VALID-STATE CARRIED TIME as denominator,
# and middle_heavy derives from that share
# ---------------------------------------------------------------------------

def test_band_share_denominator_is_valid_state_time():
    # holds: 5 s (to next snap) + final carry min(1300-1005, 60) = 60 -> 65 s
    g = pd.DataFrame([snap(1000, mid=0.5), snap(1005, mid=0.8)])
    out = cat.window_features(g, "m5", 1000)
    assert out["valid_state_time_s"] == 65.0
    assert out["time_share_0.40-0.60"] == pytest.approx(5 / 65)
    assert out["middle_heavy"] is False
    # holds: min(290, 60) = 60 (middle) + final min(1300-1290, 60) = 10 -> 70 s
    g2 = pd.DataFrame([snap(1000, mid=0.5), snap(1290, mid=0.8)])
    out2 = cat.window_features(g2, "m5", 1000)
    assert out2["valid_state_time_s"] == 70.0
    assert out2["time_share_0.40-0.60"] == pytest.approx(60 / 70)
    assert out2["middle_heavy"] is True


# ---------------------------------------------------------------------------
# QMS #8 finding 6 — the decision point is the first terminal observation
# AFTER the last observed middle-band state
# ---------------------------------------------------------------------------

def test_decision_only_after_last_observed_middle():
    # terminal, back to middle, terminal again -> decision at the LAST terminal
    g = pd.DataFrame([snap(1000, mid=0.85), snap(1100, mid=0.5), snap(1200, mid=0.85)])
    out = cat.window_features(g, "m5", 1000)
    assert out["decision_frac"] == pytest.approx(200 / 300)
    # ends in the middle -> no decision point exists
    g2 = pd.DataFrame([snap(1000, mid=0.85), snap(1100, mid=0.5)])
    assert np.isnan(cat.window_features(g2, "m5", 1000)["decision_frac"])
    # never in the middle -> decided at the first terminal observation
    g3 = pd.DataFrame([snap(1000, mid=0.85), snap(1100, mid=0.9)])
    assert cat.window_features(g3, "m5", 1000)["decision_frac"] == 0.0


# ---------------------------------------------------------------------------
# QMS #11 finding 2 — segmented-session facts, not a continuity claim
# ---------------------------------------------------------------------------

def test_session_sample_segmentation(tmp_path):
    rows = [book(1000, window_ts=1000), book(4900, window_ts=4900)]
    out = struct.tape_section(make_root(tmp_path, rows))["m5"]
    s = out["session_sample"]
    assert s["windows_observed"] == 2
    assert s["nominal_windows_in_span"] == 14      # (4900-1000)//300 + 1
    assert s["window_coverage_of_span"] == round(2 / 14, 4)
    assert s["max_gap_hours"] == 1.0               # 3900 s start-gap - 300 s window
    assert s["distinct_utc_dates"] == 1
    assert s["utc_hour_bins_with_activity"] == 2   # ts 1000 -> 00h, 4900 -> 01h


# ---------------------------------------------------------------------------
# QMS #11 finding 4 — executable pair sums are measured, not inferred
# ---------------------------------------------------------------------------

def test_executable_pair_sums(tmp_path):
    rows = [
        book(1000, ub=0.50, ua=0.52, db=0.49, da=0.51),    # asks 1.03, bids 0.99
        book(1001, ub=0.50, ua=0.52, db=0.49, da=0.511),   # asks 1.031, bids 0.99
        book(1002, ub=0.49, ua=0.51, db=0.49, da=0.51),    # asks 1.02, bids 0.98
    ]
    out = struct.tape_section(make_root(tmp_path, rows))["m5"]
    assert out["executable_pair_sums"]["median_ask_sum"] == pytest.approx(1.03)
    assert out["executable_pair_sums"]["median_bid_sum"] == pytest.approx(0.99)


# ---------------------------------------------------------------------------
# QMS #11 finding 5 — no fee-named statistic anywhere in structure outputs
# ---------------------------------------------------------------------------

def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)


def test_no_fee_named_keys_in_structure_outputs(tmp_path):
    rows = [book(1000)]
    root = make_root(tmp_path, rows)
    for rel in struct.FILLS.values():
        write_csv(root / rel, [make_fill("MAKER", "BUY", "cpA", shares="10", usdc="5")])
    report = {
        "book": struct.tape_section(root),
        "fills": struct.fills_section(root),
        "participants": parts.market_section(root / struct.FILLS["m15"]),
    }
    assert not [k for k in _keys(report) if "fee" in str(k).lower()]


# ===========================================================================
# Spread & depth module (task 5) — QMS #23 findings
# ===========================================================================

sd = _load("sd", "spread_depth/spread_depth_study.py")


def test_seven_band_boundaries():
    """QMS #23 f1 — the CONTROLLING v0.7 seven-band partition."""
    m = np.array([0.0, 0.049, 0.05, 0.199, 0.20, 0.399, 0.40,
                  0.60, 0.80, 0.95, 1.0])
    assert list(sd.prob_band7(m)) == [0, 0, 1, 1, 2, 2, 3, 4, 5, 6, 6]


def test_exact_price_parsing():
    """QMS #23 f3 — exact Decimal price validation refuses, never passes."""
    assert sd.price_milli("0.5") == 500
    assert sd.price_milli("0") == 0 and sd.price_milli("1") == 1000
    assert sd.price_milli("0.5000000005") is None      # off the 0.001 grid
    assert sd.price_milli("abc") is None               # unparseable
    assert sd.price_milli("1.001") is None             # out of domain
    assert sd.price_milli(float("nan")) is None


def test_ladder_exact_validation_refuses_never_raises():
    """QMS #23 f3 — malformed/nonfinite/off-grid ladders are refused."""
    ok, lv = sd.parse_ladder('[[0.5, 5], [0.49, 3]]', "bid", 500)
    assert ok == "ok" and lv == [(500, 5.0), (490, 3.0)]
    assert sd.parse_ladder('[["0.5", 5]]', "bid", 500)[0] == "invalid"   # str price
    assert sd.parse_ladder('[[0.5, NaN]]', "bid", 500)[0] == "invalid"
    assert sd.parse_ladder('[[0.5, Infinity]]', "bid", 500)[0] == "invalid"
    assert sd.parse_ladder('[[0.5000000005, 5]]', "bid", 500)[0] == "invalid"
    assert sd.parse_ladder('[[0.5, 5], [0.5, 3]]', "bid", 500)[0] == "invalid"
    assert sd.parse_ladder('[[0.5, 5], [0.51, 3]]', "bid", 500)[0] == "invalid"
    assert sd.parse_ladder('[[0.49, 5]]', "bid", 500)[0] == "top_mismatch"
    assert sd.parse_ladder("", "bid", 500)[0] == "missing"


def test_ladder_side_independent_retention(tmp_path):
    """QMS #23 f4 — a failing ask keeps the valid bid in the bid population."""
    import csv as _csv
    p = tmp_path / sd.M15_BOOK
    p.parent.mkdir(parents=True, exist_ok=True)
    cols = ["timestamp", "m15_window_ts", "m15_mins_left",
            "m15_up_bid", "m15_up_ask", "m15_up_depth_bids", "m15_up_depth_asks"]
    rows = [
        {"timestamp": 1000.5, "m15_window_ts": 1000, "m15_mins_left": 10,
         "m15_up_bid": "0.49", "m15_up_ask": "0.51",
         "m15_up_depth_bids": "[[0.49, 7]]", "m15_up_depth_asks": "[[0.51, 9]]"},
        {"timestamp": 1001.5, "m15_window_ts": 1000, "m15_mins_left": 10,
         "m15_up_bid": "0.49", "m15_up_ask": "0.51",
         "m15_up_depth_bids": "[[0.49, 8]]", "m15_up_depth_asks": "broken"},
    ]
    with gzip.open(p, "wt", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    out = sd.depth_section(tmp_path)["m15"]
    lv = out["ladder_validation"]
    assert lv["bid_valid"] == 2 and lv["ask_valid"] == 1
    assert lv["both_valid"] == 1 and lv["ask_invalid"] == 1
    assert out["bid_side"]["best_bid_size"]["n_observations"] == 2
    assert out["ask_side"]["best_ask_size"]["n_observations"] == 1


def make_spread_root(tmp_path: Path, rows: list[dict]) -> Path:
    """Synthetic tape (with mins_left) for spread_section tests."""
    tape = tmp_path / sd.TAPE
    tape.parent.mkdir(parents=True, exist_ok=True)
    cols = ["market", "window_ts", "etype", "ts_unix", "mins_left",
            "up_bid", "up_ask", "dn_bid", "dn_ask"]
    with gzip.open(tape, "wt", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    return tmp_path


def spread_row(ts, mins_left, ub="0.49", ua="0.51", db="0.49", da="0.51"):
    return dict(market="m5", window_ts=1000, etype="BOOK", ts_unix=ts,
                mins_left=mins_left, up_bid=ub, up_ask=ua, dn_bid=db, dn_ask=da)


def test_ttr_refusal_and_label_reconciliation_emitted(tmp_path):
    """QMS #23 f5 — out-of-range TTR and missing labels are counted.
    The second row has MISSING dn prices, forcing the mixed-dtype path that
    once defeated integer presence checks (pandas None->NaN coercion)."""
    root = make_spread_root(tmp_path, [
        spread_row(1000, mins_left=7.0),
        spread_row(1001, mins_left=2.0, db="", da=""),
    ])
    out = sd.spread_section(root)["m5"]
    assert out["up_leg"]["valid_rows"] == 2
    assert out["up_leg"]["ttr_out_of_range_refused"] == 1   # the 7-min row
    assert out["up_leg"]["label_join"]["windows_without_label"] == 1
    assert out["dn_leg"]["valid_rows"] == 1
    assert out["dn_leg"]["refusals"]["missing"] == 1


def test_dn_spread_segmented_by_up_mid(tmp_path):
    """QMS #23 f1 — probability is ALWAYS the UP-leg mid, for both legs."""
    root = make_spread_root(tmp_path, [
        spread_row(1000, mins_left=2.5, ub="0.96", ua="0.98",
                   db="0.02", da="0.04")])   # up mid 0.97; dn mid 0.03
    out = sd.spread_section(root)["m5"]
    assert list(out["dn_leg"]["by_prob_upmid"].keys()) == ["p95_100"]
    assert list(out["up_leg"]["by_prob_upmid"].keys()) == ["p95_100"]


# ---------------------------------------------------------------------------
# QMS #24 findings — probability-state exclusion, top-refusal counting,
# denominators on every grouped statistic
# ---------------------------------------------------------------------------

def test_dn_valid_up_invalid_excluded_from_prob_bands(tmp_path):
    """QMS #24 f1 — no probability state without a valid UP leg; excluded
    rows are counted, never defaulted into a band."""
    root = make_spread_root(tmp_path, [
        spread_row(1000, mins_left=2.0, ub="", ua="",       # UP missing,
                   db="0.02", da="0.04"),                   # DN valid
        spread_row(1001, mins_left=2.0),                    # both valid
    ])
    dn = sd.spread_section(root)["m5"]["dn_leg"]
    assert dn["valid_rows"] == 2
    assert dn["prob_state_excluded"] == {"rows_up_invalid": 1, "windows": 1}
    assert list(dn["by_prob_upmid"].keys()) == ["p40_60"]   # only row 2
    assert dn["by_prob_upmid"]["p40_60"]["n_observations"] == 1


def test_depth_missing_top_rows_counted_before_exclusion(tmp_path):
    """QMS #24 f2 — depth rows without a top-of-book are counted, not
    silently discarded."""
    import csv as _csv
    p = tmp_path / sd.M15_BOOK
    p.parent.mkdir(parents=True, exist_ok=True)
    cols = ["timestamp", "m15_window_ts", "m15_mins_left",
            "m15_up_bid", "m15_up_ask", "m15_up_depth_bids", "m15_up_depth_asks"]
    rows = [
        {"timestamp": 1000.5, "m15_window_ts": 1000, "m15_mins_left": 10,
         "m15_up_bid": "0.49", "m15_up_ask": "0.51",
         "m15_up_depth_bids": "[[0.49, 7]]", "m15_up_depth_asks": "[[0.51, 9]]"},
        {"timestamp": 1001.5, "m15_window_ts": 1000, "m15_mins_left": 10,
         "m15_up_bid": "0.49", "m15_up_ask": "",       # missing top
         "m15_up_depth_bids": "[[0.49, 8]]", "m15_up_depth_asks": ""},
    ]
    with gzip.open(p, "wt", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    out = sd.depth_section(tmp_path)["m15"]
    tv = out["top_of_book_validity"]
    assert tv["source_rows_dedup_in_window"] == 2
    assert tv["missing"] == 1 and tv["missing_windows"] == 1
    assert tv["valid_top"] == 1
    assert out["analytical_rows_valid_top"] == 1


def test_grouped_stats_carry_denominators(tmp_path):
    """QMS #24 f3 + QMS #25 findings 1-2 — every grouped statistic carries
    both denominators and its basis; shares carry pooled + primary; the
    per-window auxiliary objects carry n_observations == n_windows on every
    emitted market/leg; depth best-size bands carry both denominators and
    both bases on BOTH sides."""
    root = make_spread_root(tmp_path, [
        spread_row(1000, mins_left=2.0),
        # a valid m15 window too, so the auxiliary loop below covers the
        # full production population (QMS #26 finding):
        dict(market="m15", window_ts=2000, etype="BOOK", ts_unix=2000,
             mins_left=10.0, up_bid="0.49", up_ask="0.51",
             dn_bid="0.49", dn_ask="0.51"),
    ])
    section = sd.spread_section(root)
    up = section["m5"]["up_leg"]
    for key in ("share_spread_eq_0.001", "share_spread_eq_0.010",
                "share_spread_le_0.010", "share_spread_gt_0.020"):
        s = up[key]
        assert {"n_windows", "n_observations", "pooled", "primary"} <= set(s)
    for group in ("by_ttr", "by_prob_upmid"):
        for v in up[group].values():
            assert {"n_windows", "n_observations"} <= set(v)
    off = section["m5"]["offcent_quote_share"]
    assert {"n_windows", "n_observations", "pooled", "primary"} \
        <= set(off["up_leg_valid_rows"])
    # QMS #25 finding 1 — the per-window auxiliary distributions on all
    # FOUR production objects, with the visited set asserted (QMS #26):
    visited = set()
    for mkt, mkt_section in section.items():
        for leg in ("up_leg", "dn_leg"):
            aux = mkt_section[leg]["per_window_median_spread_auxiliary"]
            assert {"n_windows", "n_observations"} <= set(aux)
            assert aux["n_observations"] == aux["n_windows"]
            visited.add((mkt, leg[:2]))
    assert visited == {("m5", "up"), ("m5", "dn"),
                       ("m15", "up"), ("m15", "dn")}
    # QMS #25 finding 2 — depth best-size bands (fixture row: UP mid 0.50
    # -> band p40_60) carry both denominators and both bases on both sides:
    import csv as _csv
    p = tmp_path / sd.M15_BOOK
    p.parent.mkdir(parents=True, exist_ok=True)
    cols = ["timestamp", "m15_window_ts", "m15_mins_left",
            "m15_up_bid", "m15_up_ask", "m15_up_depth_bids", "m15_up_depth_asks"]
    rows = [{"timestamp": 1000.5, "m15_window_ts": 1000, "m15_mins_left": 10,
             "m15_up_bid": "0.49", "m15_up_ask": "0.51",
             "m15_up_depth_bids": "[[0.49, 7]]",
             "m15_up_depth_asks": "[[0.51, 9]]"}]
    with gzip.open(p, "wt", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    band = sd.depth_section(tmp_path)["m15"]["both_valid"] \
        ["best_sizes_by_prob_upmid"]["p40_60"]
    for side in ("bid", "ask"):
        assert {"n_windows", "n_observations",
                "primary_p50", "pooled_p50"} <= set(band[side])


# ---------------------------------------------------------------------------
# QMS #28 findings — the July-refresh loader: filtering, bounds, validity,
# session-population split, census semantics, and runtime pin enforcement
# ---------------------------------------------------------------------------

def _jline(obj: dict) -> bytes:
    import json as _json
    return (_json.dumps(obj, separators=(",", ":")) + "\n").encode()


def _book(t, wts, leg="UP", bid=0.49, ask=0.51, span="15m"):
    return _jline({"t": t, "src": "PM_BOOK", "slug": f"btc-updown-{span}-{wts}",
                   "wts": wts, "span": 15, "leg": leg, "bid": bid, "ask": ask})


def _bin(t, px=64000.0):
    return _jline({"t": t, "src": "BIN", "px": px})


def make_tape(dirpath: Path, session: int, day: str, lines: list[bytes]) -> Path:
    dirpath.mkdir(parents=True, exist_ok=True)
    p = dirpath / f"recorder_{session}_{day}.jsonl.gz"
    with gzip.open(p, "wb") as fh:
        fh.write(b"".join(lines))
    return p


def test_july_filtering_and_last_event_wins(tmp_path):
    """QMS #28 f7a — only m15-UP book lines and BIN lines are decoded; the
    LAST event within a second wins."""
    make_tape(tmp_path, 111, "20260701", [
        _book(1800.2, 1800),                       # same second...
        _book(1800.7, 1800, bid=0.48, ask=0.52),   # ...later event wins
        _book(1800.3, 1800, leg="DN"),             # DN leg: never decoded
        _book(1800.4, 1800, span="5m"),            # m5 slug: never decoded
        _bin(1800.3, px=100.0),
    ])
    books, wsess, btc, sessions, c = july.stream_tape(tmp_path)
    assert books[1800][1800] == (1800.7, 0.48, 0.52)
    assert c["m15_up_book_events_decoded"] == 2
    assert c["bin_events_decoded"] == 1
    assert btc[1800] == (1800.3, 100.0)
    assert wsess[1800] == {111}


def test_july_inclusive_window_bounds_fractional_seconds(tmp_path):
    """QMS #28 f7b — in-window rule wts <= int(t) <= wts+900; a fractional
    second belongs to the second it started in (floor of a positive t)."""
    make_tape(tmp_path, 111, "20260701", [
        _book(1799.9, 1800),   # sec 1799 -> outside
        _book(1800.0, 1800),   # sec 1800 -> in
        _book(2700.9, 1800),   # sec 2700 == wts+900 -> in (inclusive end)
        _book(2701.0, 1800),   # sec 2701 -> outside
    ])
    books, _, _, _, c = july.stream_tape(tmp_path)
    assert set(books[1800]) == {1800, 2700}
    assert c["outside_window_book_events_dropped"] == 2


def test_july_validity_and_mid_construction():
    """QMS #28 f7c — missing/zero-bid/one-ask/crossed tops give NaN state;
    a valid top gives the exact mid and spread."""
    nan = float("nan")
    for bad in [(None, 0.51), (0.49, None), (0.0, 0.51), (0.49, 1.0),
                (0.52, 0.48)]:
        m, s = july.two_sided_mid(*bad)
        assert m != m and s != s          # NaN
    m, s = july.two_sided_mid(0.49, 0.51)
    assert m == (0.49 + 0.51) / 2 and s == 0.51 - 0.49


def test_july_frame_sorted_and_bin_second_alignment():
    """QMS #28 f7d — the window frame is ts-sorted and BTC joins only on
    the exact second; joined seconds are counted."""
    secs = {1802: (1802.5, 0.49, 0.51), 1800: (1800.5, 0.49, 0.51)}
    btc = {1800: (1800.1, 100.0)}
    g, joined = july.window_frame(secs, btc)
    assert list(g.ts) == [1800, 1802]
    assert g.btc.tolist()[0] == 100.0 and g.btc.tolist()[1] != g.btc.tolist()[1]
    assert joined == 1


def test_july_primary_excludes_session_edge_windows(tmp_path):
    """QMS #28 f1/f7e — windows not fully inside ONE session are excluded
    from the primary population; a restart-spanning window is diagnostics
    with its contributing-session count recorded."""
    make_tape(tmp_path, 111, "20260701", [
        _bin(899.0),                                  # session span start
        *[_book(905.0 + i, 900) for i in range(3)],   # window 900: primary
        _book(1810.0, 1800),                          # window 1800 in s1
        _bin(2699.0),                                 # s1 span end
    ])
    make_tape(tmp_path, 222, "20260701", [
        _bin(2400.0),                                 # s2 overlaps w1800
        _book(2450.0, 1800),                          # window 1800 in s2 too
        _book(3700.0, 3600),                          # window 3600: primary
        _bin(4600.0),                                 # s2 span end
    ])
    books, wsess, btc, sessions, _ = july.stream_tape(tmp_path)
    expected = july.expected_windows(sessions)
    assert expected == {900, 2700, 3600}
    primary, edge, _ = july.categorise_windows(books, wsess, btc, expected)
    assert set(primary.window_ts) == {900, 3600}
    assert set(edge.window_ts) == {1800}
    assert int(edge.n_sessions_contributing.iloc[0]) == 2


def test_july_malformed_candidate_counter(tmp_path):
    """QMS #28 f4/f7f — the malformed counter covers byte-token-matched
    candidate lines ONLY; non-candidate garbage is never decoded."""
    make_tape(tmp_path, 111, "20260701", [
        b'{"slug":"btc-updown-15m-900","leg":"UP" BROKEN\n',  # candidate, bad
        b"garbage{{{ not a candidate\n",                       # never decoded
        _book(905.0, 900),
    ])
    _, _, _, _, c = july.stream_tape(tmp_path)
    assert c["lines_scanned"] == 3
    assert c["malformed_relevant_candidate_lines"] == 1
    assert c["m15_up_book_events_decoded"] == 1


def test_july_manifest_mismatch_refusal(tmp_path):
    """QMS #28 f3/f7g — the analysis refuses missing, extra, and changed
    input files against the COMMITTED manifest; creation refuses silent
    overwrite."""
    raw = tmp_path / "raw"
    make_tape(raw, 111, "20260701", [_book(905.0, 900)])
    (raw / "MANIFEST.txt").write_text("producer stub\n", encoding="utf-8")
    man = tmp_path / "manifest.json"
    mim.main(["--raw-dir", str(raw), "--out", str(man)])
    july.verify_input_tape(raw, man)                       # passes as pinned
    with pytest.raises(SystemExit, match="exists"):        # creator guard
        mim.main(["--raw-dir", str(raw), "--out", str(man)])

    extra = make_tape(raw, 999, "20260101", [_bin(1.0)])   # extra file
    with pytest.raises(SystemExit, match="extra"):
        july.verify_input_tape(raw, man)
    extra.unlink()

    changed = raw / "recorder_111_20260701.jsonl.gz"
    with gzip.open(changed, "wb") as fh:                   # same name, new bytes
        fh.write(_book(906.0, 900))
    with pytest.raises(SystemExit, match="mismatch"):
        july.verify_input_tape(raw, man)

    changed.unlink()                                       # now missing
    with pytest.raises(SystemExit, match="missing"):
        july.verify_input_tape(raw, man)


def test_july_taxonomy_hash_refusal():
    """QMS #28 f3/f7h — a March-module blob that does not match the pinned
    sha256 is refused before import."""
    july._march = None
    try:
        with pytest.raises(SystemExit, match="taxonomy"):
            july.taxonomy(expected_sha="0" * 64)
        mod = july.taxonomy()          # the real pin loads the real module
        assert hasattr(mod, "window_features")
    finally:
        july._march = None


def test_july_taxonomy_post_load_mutation_refused(tmp_path):
    """QMS #29 f2 — the pin is enforced on EVERY call: mutating the module
    file after a successful load must be refused despite the cache."""
    copy = tmp_path / "categorise_markets.py"
    copy.write_bytes((HERE.parent
                      / "market_categorisation/categorise_markets.py")
                     .read_bytes())
    july._march = None
    try:
        assert hasattr(july.taxonomy(path=copy), "window_features")
        with open(copy, "ab") as fh:
            fh.write(b"\n# tampered after load\n")
        with pytest.raises(SystemExit, match="taxonomy"):
            july.taxonomy(path=copy)
    finally:
        july._march = None


def test_july_taxonomy_crlf_checkout_accepted(tmp_path):
    """QMS #29 f2 — the pin is over canonical-LF content: an unchanged
    CRLF checkout of the approved module must be ACCEPTED."""
    src = (HERE.parent / "market_categorisation/categorise_markets.py")
    lf = src.read_bytes().replace(b"\r\n", b"\n")
    crlf = tmp_path / "categorise_markets.py"
    crlf.write_bytes(lf.replace(b"\n", b"\r\n"))
    july._march = None
    try:
        assert hasattr(july.taxonomy(path=crlf), "window_features")
    finally:
        july._march = None


def test_july_duration_mismatch_refused(tmp_path):
    """QMS #30 f2 — a taxonomy whose DURATION['m15'] differs from the
    loader's DUR must be refused by run_analysis BEFORE any processing,
    even when its hash pin matches (temp copy pinned by its own LF hash)."""
    raw = tmp_path / "raw"
    make_tape(raw, 111, "20260701",
              [_bin(899.0), _book(905.0, 900), _bin(1801.0)])
    (raw / "MANIFEST.txt").write_text("producer stub\n", encoding="utf-8")
    man = tmp_path / "manifest.json"
    mim.main(["--raw-dir", str(raw), "--out", str(man)])

    src = (HERE.parent / "market_categorisation/categorise_markets.py")
    original = src.read_bytes().replace(b"\r\n", b"\n")
    mutated = original.replace(b'"m15": 900', b'"m15": 901')
    assert mutated != original and b'"m15": 901' in mutated   # mutation real
    bad = tmp_path / "categorise_markets.py"
    bad.write_bytes(mutated)

    july._march = None
    try:
        with pytest.raises(SystemExit, match="DURATION"):
            july.run_analysis(raw, manifest_path=man, march_path=bad,
                              expected_sha=july.sha256_lf(bad))
    finally:
        july._march = None


def test_july_primary_refuses_overlapping_sessions(tmp_path):
    """QMS #29 f1 — an expected full-session window that received events
    from MORE than one session (overlapping captures) must refuse, never
    silently join the primary population."""
    make_tape(tmp_path, 111, "20260701",
              [_bin(899.0), _book(905.0, 900), _bin(1801.0)])
    make_tape(tmp_path, 222, "20260701",
              [_bin(898.0), _book(910.0, 900), _bin(1802.0)])
    books, wsess, btc, sessions, _ = july.stream_tape(tmp_path)
    expected = july.expected_windows(sessions)
    assert 900 in expected and wsess[900] == {111, 222}
    with pytest.raises(SystemExit, match="more than one session"):
        july.categorise_windows(books, wsess, btc, expected)


def test_july_end_to_end_fixture_deterministic(tmp_path):
    """QMS #28 f7i — a tiny synthetic tape produces deterministic census
    and category outputs through the full verified pipeline."""
    raw = tmp_path / "raw"
    make_tape(raw, 111, "20260701",
              [_bin(899.0)]
              + [_book(905.0 + i, 900) for i in range(36)]
              + [_bin(1801.0)])
    (raw / "MANIFEST.txt").write_text("producer stub\n", encoding="utf-8")
    man = tmp_path / "manifest.json"
    mim.main(["--raw-dir", str(raw), "--out", str(man)])

    res1 = july.run_analysis(raw, manifest_path=man)
    res2 = july.run_analysis(raw, manifest_path=man)
    s = res1["summary"]
    assert s["windows_primary"] == 1
    assert s["windows_edge_diagnostics"] == 0
    assert s["windows_with_no_data"] == 0
    assert s["categories"] == {"CONTESTED": 1}     # constant 0.50 mid, 36 usable
    assert s["line_census"]["lines_scanned"] == 38
    assert s["line_census"]["m15_up_book_events_decoded"] == 36
    assert s["line_census"]["bin_events_decoded"] == 2
    assert s["line_census"]["malformed_relevant_candidate_lines"] == 0
    assert s["line_census"]["snapshot_seconds_retained"] == 36
    assert s["line_census"]["snapshot_seconds_bin_joined"] == 0
    assert res1["summary"] == res2["summary"]
    assert res1["census"] == res2["census"]


# --- session-continuity amendment (task 2 rev. 3, QMS #39 arc) --------------

cont = _load("cont", "market_structure/session_continuity_from_census.py")


def test_continuity_derivation_matches_committed_summary():
    """The committed summary JSON is exactly what the pinned certified
    census derives to — pin verified, gates passed, no typed numbers."""
    derived = cont.derive(cont.load_census())
    committed = (HERE.parent / "market_structure" / "outputs"
                 / "session_continuity_summary.json").read_text(encoding="utf-8")
    import json
    assert derived == json.loads(committed)
    # the report's narrowed continuity claim rests on exactly these facts
    assert derived["n_missing_windows"] == 0
    assert derived["n_full_session_windows"] == 2363
    # QMS #39 f1: the wall span is NOT fully observed — the slot
    # classification must partition it and disclose the unobserved slots
    assert (derived["n_calendar_slots_in_wall_span"]
            == derived["n_full_session_windows"]
            + derived["n_gap_straddling_edge_windows"]
            + derived["n_unobserved_full_slots"])
    assert derived["n_unobserved_full_slots"] == len(derived["unobserved_slot_ts"]) == 8
    # QMS #39 f3: 8 session-edge windows = 6 gap-straddling + 2 outer-boundary
    assert derived["n_session_edge_windows"] == 8
    assert derived["n_gap_straddling_edge_windows"] == 6
    assert derived["n_outer_boundary_edge_windows"] == 2


def test_continuity_refuses_tampered_census(tmp_path):
    """Any byte change refuses at the pin; a structurally inconsistent
    census (parsed level) refuses at the gates — never a silent summary."""
    import json
    real = (HERE.parent / "market_categorisation" / "july2026_m15_refresh"
            / "outputs" / "capture_census.json")
    # (a) byte tamper -> pin refusal
    tampered = tmp_path / "capture_census.json"
    tampered.write_bytes(real.read_bytes().replace(b"2363", b"2362", 1))
    with pytest.raises(cont.CensusRefused, match="sha256"):
        cont.load_census(tampered)
    # (b) parsed-level tampers -> structural-gate refusals
    base = json.loads(real.read_bytes().decode("utf-8"))
    broken = json.loads(json.dumps(base))
    broken["missing_window_ts"] = [1783300000]
    with pytest.raises(cont.CensusRefused, match="missing_window_ts"):
        cont.derive(broken)
    broken = json.loads(json.dumps(base))
    broken["primary_windows_with_data"] = 2362
    with pytest.raises(cont.CensusRefused, match="!= with-data"):
        cont.derive(broken)
    broken = json.loads(json.dumps(base))
    next(iter(broken["sessions"].values()))["span_hours"] = 99.0
    with pytest.raises(cont.CensusRefused, match="disagrees"):
        cont.derive(broken)
    # (c) QMS #39 f3: the edge-set reconciliation is a two-sided set gate —
    # a MISSING census edge timestamp and an EXTRA one must both refuse
    broken = json.loads(json.dumps(base))
    broken["edge_window_ts"] = broken["edge_window_ts"][:-1]
    broken["edge_windows_with_data"] = 7
    with pytest.raises(cont.CensusRefused, match="edge set mismatch"):
        cont.derive(broken)
    broken = json.loads(json.dumps(base))
    broken["edge_window_ts"] = broken["edge_window_ts"] + [1784000700]
    broken["edge_windows_with_data"] = 9
    with pytest.raises(cont.CensusRefused, match="edge set mismatch"):
        cont.derive(broken)
    # tampering the census's expected count away from the reconstruction
    broken = json.loads(json.dumps(base))
    broken["expected_full_session_windows"] = 2362
    broken["primary_windows_with_data"] = 2362
    with pytest.raises(cont.CensusRefused, match="reconstructed full-session"):
        cont.derive(broken)


# --- offcent-by-band extension (task 5 rev. 5, QMS #48 ruling) --------------


def m15_spread_row(ts, mins_left, ub, ua):
    return dict(market="m15", window_ts=9000, etype="BOOK", ts_unix=ts,
                mins_left=mins_left, up_bid=ub, up_ask=ua,
                dn_bid="0.49", dn_ask="0.51")


def test_offcent_by_band_extension(tmp_path):
    """QMS #48 — the m15-only conditional block: band-boundary assignment,
    invalid-price exclusion, dedup + nominal-window filtering, empty-band
    emission, positive counts, the reverse conditional's equal-window
    primary (distinct from pooled), determinism, and m5 absence."""
    rows = [
        m15_spread_row(9001, 10.0, "0.981", "0.982"),   # band 6; offcent; 1-mill spread
        m15_spread_row(9001, 10.0, "0.981", "0.982"),   # duplicate ts -> deduped
        m15_spread_row(9002, 10.0, "0.04", "0.06"),     # mid 0.05 -> band p05_20 (boundary)
        m15_spread_row(9003, 10.0, "0.455", "0.465"),   # band 3; offcent; cent spread
        m15_spread_row(9004, 10.0, "x", "0.5"),         # invalid price -> refused
        m15_spread_row(9950, 0.1, "0.49", "0.51"),      # outside [9000, 9900] -> filtered
        dict(market="m15", window_ts=9900, etype="BOOK", ts_unix=9901,
             mins_left=14.0, up_bid="0.019", up_ask="0.02",
             dn_bid="0.98", dn_ask="0.99"),             # band 0; offcent; 1-mill spread
        spread_row(1000, mins_left=2.0),                # an m5 row too
    ]
    section = sd.spread_section(make_spread_root(tmp_path, rows))
    assert "offcent_by_prob_upmid" not in section["m5"]
    blk = section["m15"]["offcent_by_prob_upmid"]
    b = blk["bands"]
    # population: 4 valid rows (dedup, invalid, out-of-window all excluded)
    assert sum(e["n_observations"] for e in b.values()) == 4
    assert [e["n_observations"] for e in b.values()] == [1, 1, 0, 1, 0, 0, 1]
    # boundary: mid exactly 0.05 lands in p05_20, not p00_05
    assert b["p05_20"]["n_observations"] == 1 and b["p05_20"]["offcent"]["count"] == 0
    # empty bands are emitted with zero counts
    assert b["p20_40"] == {"n_windows": 0, "n_observations": 0,
                           "offcent": {"count": 0, "pooled": None, "primary": None},
                           "spread_eq_0.001": {"count": 0, "pooled": None,
                                               "primary": None}}
    assert b["p00_05"]["offcent"]["count"] == 1
    assert b["p95_100"]["spread_eq_0.001"]["count"] == 1
    rc = blk["reverse_conditional_extreme_bands"]
    # offcent positives: band6 + band3 (window 9000) and band0 (window 9900)
    # pooled = 2/3; primary = mean(window tail shares 1/2 and 1/1) = 0.75
    assert rc["offcent"] == {"positives_total": 3,
                             "positives_in_extreme_bands": 2,
                             "windows_with_positive": 2,
                             "pooled": 0.6667, "primary": 0.75}
    assert rc["spread_eq_0.001"] == {"positives_total": 2,
                                     "positives_in_extreme_bands": 2,
                                     "windows_with_positive": 2,
                                     "pooled": 1.0, "primary": 1.0}
    # determinism: a second run over the same fixture is identical
    assert sd.spread_section(make_spread_root(tmp_path / "again", rows)) == section


# --- March fee-schedule amendment (task 2 rev. 4, QMS #41 design / #42) -----

fee = _load("fee", "market_structure/parse_march_fee_docs.py")


def test_fee_docs_derivation_matches_committed():
    """The committed schedule JSON is exactly what the five pinned archived
    payloads derive to, and the load-bearing facts hold."""
    import json
    derived = fee.derive()
    committed = json.loads((HERE.parent / "market_structure" / "outputs"
                            / "march_fee_schedule.json").read_text(encoding="utf-8"))
    assert derived == committed
    s = derived["march_documented_schedule"]
    assert s["formula"] == "fee = C × p × feeRate × (p × (1 - p))^exponent"
    assert s["parameters"]["crypto"] == {"fee_rate": "0.25", "exponent": "2",
                                         "maker_rebate": "20%"}
    assert len(s["crypto_fee_table"]) == 21
    assert s["semantic_equality_mar5_mar11"] is True
    assert s["exact_peak_pct"] == "1.5625" and s["displayed_peak_pct"] == "1.56"
    assert "Enabled on 15-minute crypto markets" in \
        derived["changelog_pins"]["jan5_activation_entry"]
    assert derived["changelog_pins"]["mar30_v2_entry"].startswith(
        "Mar 30, 2026 Fee Structure V2")
    v2 = derived["v2_projection_20260401"]
    assert v2["formula"] == "fee = C × feeRate × p × (1 - p)"
    assert len(v2["categories"]) == 11
    assert v2["categories"][0] == {"category": "Crypto", "taker_fee_rate": "0.072",
                                   "maker_fee_rate": "0", "maker_rebate": "20%"}


def test_fee_docs_refuses_tampered_sources(tmp_path):
    """Every source's byte identity and the provenance manifest are gated —
    one flipped byte in ANY of the five payloads refuses, as does a
    provenance edit."""
    import json
    import shutil
    src = HERE.parent / "market_structure" / "sources" / "wayback"
    for name, meta in fee.SOURCES.items():
        d = tmp_path / name
        shutil.copytree(src, d)
        f = d / meta["file"]
        b = bytearray(f.read_bytes())
        b[len(b) // 2] ^= 0xFF
        f.write_bytes(bytes(b))
        with pytest.raises(fee.FeeDocsRefused):
            fee.derive(d)
    d = tmp_path / "prov"
    shutil.copytree(src, d)
    prov = json.loads((d / "provenance.json").read_text(encoding="utf-8"))
    prov["fees_20260305"]["cdx_digest"] = "A" * 32
    (d / "provenance.json").write_text(json.dumps(prov), encoding="utf-8")
    with pytest.raises(fee.FeeDocsRefused, match="provenance"):
        fee.derive(d)


def test_fee_docs_structural_gates():
    """Parsed-level tampers refuse: parameter change, REBATE change,
    precision-statement change, peak-statement change, table-cell change,
    missing row, duplicate row (QMS #42 finding 1)."""
    import copy
    good = fee.extract_fee_page(fee.load_source("fees_20260311"))
    fee.gate_fee_schedule(copy.deepcopy(good))     # the untampered page passes
    bad = copy.deepcopy(good)
    bad["parameters"]["crypto"]["fee_rate"] = "0.26"
    with pytest.raises(fee.FeeDocsRefused, match="parameters"):
        fee.gate_fee_schedule(bad)
    bad = copy.deepcopy(good)
    bad["parameters"]["crypto"]["maker_rebate"] = "99%"
    with pytest.raises(fee.FeeDocsRefused, match="parameters"):
        fee.gate_fee_schedule(bad)
    bad = copy.deepcopy(good)
    bad["precision_statement"]["rounding_decimal_places"] = "9"
    with pytest.raises(fee.FeeDocsRefused, match="precision"):
        fee.gate_fee_schedule(bad)
    bad = copy.deepcopy(good)
    bad["max_rate_statement"]["displayed_peak_pct"] = "1.57"
    with pytest.raises(fee.FeeDocsRefused, match="maximum"):
        fee.gate_fee_schedule(bad)
    bad = copy.deepcopy(good)
    bad["crypto_fee_table"][10]["fee_usd"] = "0.79"
    with pytest.raises(fee.FeeDocsRefused, match="fee cell"):
        fee.gate_fee_schedule(bad)
    bad = copy.deepcopy(good)
    del bad["crypto_fee_table"][0]
    with pytest.raises(fee.FeeDocsRefused, match="roster"):
        fee.gate_fee_schedule(bad)
    bad = copy.deepcopy(good)
    bad["crypto_fee_table"].append(bad["crypto_fee_table"][-1])
    with pytest.raises(fee.FeeDocsRefused, match="duplicate"):
        fee.gate_fee_schedule(bad)


def test_fee_docs_v2_projection_gates():
    """The V2 gate enforces the formula AND every ordered category row —
    formula tamper, non-Crypto row tamper, row-order swap, and row
    deletion all refuse (QMS #42 finding 2)."""
    import copy
    good = fee.extract_v2_page(fee.load_source("fees_20260401"))
    fee.gate_v2_projection(copy.deepcopy(good))    # the untampered page passes
    bad = copy.deepcopy(good)
    bad["formula"] = "fee = C × feeRate × p"
    with pytest.raises(fee.FeeDocsRefused, match="V2 formula"):
        fee.gate_v2_projection(bad)
    bad = copy.deepcopy(good)
    bad["categories"][1]["taker_fee_rate"] = "0.04"     # Sports
    with pytest.raises(fee.FeeDocsRefused, match="category table"):
        fee.gate_v2_projection(bad)
    bad = copy.deepcopy(good)
    bad["categories"][2], bad["categories"][3] = bad["categories"][3], bad["categories"][2]
    with pytest.raises(fee.FeeDocsRefused, match="category table"):
        fee.gate_v2_projection(bad)
    bad = copy.deepcopy(good)
    del bad["categories"][-1]                            # Geopolitics
    with pytest.raises(fee.FeeDocsRefused, match="category table"):
        fee.gate_v2_projection(bad)


# --- MM-feasibility claim ledger (task 6, QMS #52/#53 design) ---------------

feas = _load("feas", "mm_feasibility/verify_feasibility_claims.py")
POLYBOT_ROOT = Path(os.environ.get("POLYBOT_ROOT",
                                   str(HERE.parent.parent.parent.parent)))


def test_feasibility_ledger_matches_committed():
    """The committed claim ledger is exactly what the pinned sources derive
    to; the load-bearing facts hold; and the ledger implements its declared
    schema (QMS #54 finding 1): basis + denominators on spread/depth
    numerics, verbatim kind for formula/prose, derived synthesis
    populations (finding 2)."""
    import json
    derived = feas.build_ledger(POLYBOT_ROOT)
    committed = json.loads((HERE.parent / "mm_feasibility" / "outputs"
                            / "feasibility_claim_ledger.json"
                            ).read_text(encoding="utf-8"))
    assert derived == committed
    by_id = {c["claim_id"]: c for c in derived["claims"]}
    assert len(derived["claims"]) == 56
    # QMS #55 finding 1: required structured denominators
    assert by_id["SUBCENT_REVERSE_POOLED"]["n_windows"] == 187
    assert by_id["SUBCENT_REVERSE_POOLED"]["n_observations"] == 16806
    assert by_id["WALLET_MAKER_SHARE"]["n_observations"] == 368937
    assert by_id["WALLET_PNL"]["n_windows"] == 478
    assert by_id["WALLET_PNL_POSITIVE"]["n_windows"] == 478
    assert by_id["DECISION_MEDIAN_JULY"]["n_observations"] == \
        by_id["DECISION_MEDIAN_JULY"]["n_windows"] == 2345
    assert by_id["WALLET_PNL"]["value"] == "79163.09"
    assert by_id["WALLET_PNL_ROWS"]["value"] == 478
    assert by_id["WALLET_PNL_POSITIVE"]["value"] == 287
    assert by_id["WALLET_MAKER_SHARE"]["population"] == \
        "MARCH_WALLET_ANALYTICAL_FILLS_368937"
    assert by_id["WALLET_MAKER_SHARE"]["n_windows"] is None
    assert by_id["SUBCENT_REVERSE_POOLED"]["value"] == 0.9374
    # schema: spread/depth numerics carry basis AND both denominators
    for cid in ("SPREAD_MEDIAN_POOLED", "SPREAD_TAIL_GT2C",
                "DEPTH_WITHIN1C_MEDIAN", "DEPTH_BAND_P4060"):
        e = by_id[cid]
        assert e["basis"] in ("pooled", "equal_window_primary")
        assert isinstance(e["n_windows"], int)
        assert isinstance(e["n_observations"], int)
    assert by_id["PARITY_WITHIN_1C"]["n_observations"] == 343682
    assert by_id["WHIPSAW_PCT_JULY"]["n_windows"] == 2363
    # formula/prose are verbatim, never numeric
    assert by_id["FEE_MARCH_FORMULA"]["kind"] == "verbatim"
    assert by_id["FEE_V2_MAKER_SENTENCE"]["kind"] == "verbatim"
    # synthesis populations DERIVE from dependencies: same-population
    # synthesis is NOT cross-population
    assert by_id["SYN_DEPTH_U_SHAPE"]["population"] == "MARCH_DEPTH_SOURCE_489"
    assert len(by_id["SYN_DEPTH_U_SHAPE"]["depends_on_claim_ids"]) == 7
    assert by_id["SYN_CHURN_INVENTORY_RISK"]["population"] == \
        "JULY_FULL_SESSION_2363"
    assert "QUEUE_POSITION_OPEN" in \
        by_id["SYN_QUEUES_AMBIGUOUS"]["depends_on_claim_ids"]
    # the manifest gate is real: the emitted gate block carries the parsed
    # manifest entry for the wallet ledger
    ent = derived["wallet_ledger_gate"]["manifest_entry"]
    assert ent["path"] == "data/overlap_data_complete/true_per_window_ledger.csv"
    assert ent["bytes"] == 59412


def test_feasibility_refuses_tampered_inputs(tmp_path):
    """EVERY pinned in-repo source (all twelve, the manifest included) and
    the out-of-repo wallet ledger refuse on a single flipped byte
    (QMS #54 finding 7: the loop covers every source, not one)."""
    import shutil
    # (a) wallet-ledger tamper via a fake root
    fake_root = tmp_path / "root"
    dst = fake_root / "data" / "overlap_data_complete"
    dst.mkdir(parents=True)
    real = POLYBOT_ROOT / "data" / "overlap_data_complete" / \
        "true_per_window_ledger.csv"
    b = bytearray(real.read_bytes())
    b[len(b) // 2] ^= 0xFF
    (dst / "true_per_window_ledger.csv").write_bytes(bytes(b))
    with pytest.raises(feas.ClaimRefused, match="sha256|bytes"):
        feas.build_ledger(fake_root)
    # (b) EVERY in-repo source: mirror the repo subset, tamper ONE source
    # per iteration, expect refusal each time
    repo = HERE.parent.parent.parent
    for tampered_name in feas.SOURCES:
        mirror = tmp_path / f"repo_{tampered_name}"
        for meta in feas.SOURCES.values():
            p = mirror / meta["path"]
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(repo / meta["path"], p)
        f = mirror / feas.SOURCES[tampered_name]["path"]
        bb = bytearray(f.read_bytes())
        bb[len(bb) // 2] ^= 0xFF
        f.write_bytes(bytes(bb))
        with pytest.raises(feas.ClaimRefused, match="sha256"):
            feas.build_ledger(POLYBOT_ROOT, repo_dir=mirror)


def test_feasibility_claim_structure_gates():
    """Structure gates refuse: duplicate ids, synthesis without/with-unknown
    dependencies, non-atomic empirical claims, value mismatch, POPULATION
    tamper (definition cardinality), and STATUS tamper (QMS #54 findings
    2 and 3)."""
    import copy
    base = copy.deepcopy(feas.CLAIMS)
    bad = copy.deepcopy(base)
    bad.append(dict(bad[0]))
    with pytest.raises(feas.ClaimRefused, match="duplicate"):
        feas.gate_claims(bad)
    bad = copy.deepcopy(base)
    syn = next(c for c in bad if c["kind"] == "synthesis")
    syn["depends_on_claim_ids"] = []
    with pytest.raises(feas.ClaimRefused, match="without dependencies"):
        feas.gate_claims(bad)
    bad = copy.deepcopy(base)
    syn = next(c for c in bad if c["kind"] == "synthesis")
    syn["depends_on_claim_ids"] = ["NO_SUCH_CLAIM"]
    with pytest.raises(feas.ClaimRefused, match="unknown dependencies"):
        feas.gate_claims(bad)
    bad = copy.deepcopy(base)
    num = next(c for c in bad if c["kind"] == "numeric")
    num["depends_on_claim_ids"] = ["STRUCT_CLOB"]
    with pytest.raises(feas.ClaimRefused, match="atomic"):
        feas.gate_claims(bad)
    bad = copy.deepcopy(base)
    next(c for c in bad if c["id"] == "WHIPSAW_PCT_JULY")["expect"] = 99.9
    with pytest.raises(feas.ClaimRefused, match="WHIPSAW_PCT_JULY"):
        feas.build_ledger(POLYBOT_ROOT, claims=bad)
    # STATUS tamper on an anchored claim refuses (reconciliation gate)
    bad = copy.deepcopy(base)
    next(c for c in bad if c["id"] == "STRUCT_CLOB")["status"] = "measured"
    with pytest.raises(feas.ClaimRefused, match="STRUCT_CLOB"):
        feas.build_ledger(POLYBOT_ROOT, claims=bad)
    # STATUS tamper on a JSON-sourced claim refuses (source-derived gate)
    bad = copy.deepcopy(base)
    next(c for c in bad if c["id"] == "FEE_MARCH_PEAK")["status"] = "measured"
    with pytest.raises(feas.ClaimRefused, match="FEE_MARCH_PEAK"):
        feas.build_ledger(POLYBOT_ROOT, claims=bad)
    # POPULATION-definition tamper refuses (cardinality reconciliation)
    orig = feas.POPULATION_DEFINITIONS["JULY_FULL_SESSION_2363"]
    try:
        feas.POPULATION_DEFINITIONS["JULY_FULL_SESSION_2363"] = \
            (orig[0], orig[1], 2362)
        with pytest.raises(feas.ClaimRefused, match="JULY_FULL_SESSION_2363"):
            feas.build_ledger(POLYBOT_ROOT)
    finally:
        feas.POPULATION_DEFINITIONS["JULY_FULL_SESSION_2363"] = orig
    # a claim whose locator has no population rule refuses
    bad = copy.deepcopy(base)
    c = next(c for c in bad if c["id"] == "SESSION_FULL_WINDOWS")
    c["source"], c["locator"] = "structure_summary", "book_venue_wide/m5/snapshots"
    c["expect"] = 349320
    with pytest.raises(feas.ClaimRefused, match="no population rule"):
        feas.build_ledger(POLYBOT_ROOT, claims=bad)
    # QMS #55 f1: prose recast as kind=numeric refuses (quantitative gate)
    bad = copy.deepcopy(base)
    c = next(c for c in bad if c["id"] == "FEE_MARCH_FORMULA")
    c["kind"], c["basis"], c["rounding"] = "numeric", "n/a", "verbatim"
    with pytest.raises(feas.ClaimRefused, match="quantitative"):
        feas.build_ledger(POLYBOT_ROOT, claims=bad)
    # QMS #55 f1: an out-of-enum basis refuses
    bad = copy.deepcopy(base)
    next(c for c in bad if c["id"] == "SPREAD_MEDIAN_POOLED")["basis"] = "banana"
    with pytest.raises(feas.ClaimRefused, match="basis"):
        feas.build_ledger(POLYBOT_ROOT, claims=bad)
    # QMS #55 f2: the exact participants->July reroute refuses (caught by
    # the frozen-expected-mapping gate, with the definition-closure gate as
    # second defense)
    idx = feas.LOCATOR_POPULATION_RULES.index(
        ("participants_summary", "m15/", "MARCH_WALLET_ANALYTICAL_FILLS_368937"))
    try:
        feas.LOCATOR_POPULATION_RULES[idx] = \
            ("participants_summary", "m15/", "JULY_FULL_SESSION_2363")
        with pytest.raises(feas.ClaimRefused, match="route"):
            feas.build_ledger(POLYBOT_ROOT)
    finally:
        feas.LOCATOR_POPULATION_RULES[idx] = \
            ("participants_summary", "m15/", "MARCH_WALLET_ANALYTICAL_FILLS_368937")
    # QMS #56 f1: a NON-definition JSON route mutation refuses (the full
    # table is bound to the frozen expected mapping)
    idx = feas.LOCATOR_POPULATION_RULES.index(
        ("march_fee_schedule", "", "DOCUMENTED_SOURCE"))
    try:
        feas.LOCATOR_POPULATION_RULES[idx] = \
            ("march_fee_schedule", "", "JULY_FULL_SESSION_2363")
        with pytest.raises(feas.ClaimRefused, match="frozen expected"):
            feas.build_ledger(POLYBOT_ROOT)
    finally:
        feas.LOCATOR_POPULATION_RULES[idx] = \
            ("march_fee_schedule", "", "DOCUMENTED_SOURCE")
    # QMS #56 f1: an ANCHORED-population mutation refuses
    try:
        feas.ANCHORED_POPULATIONS["FEE_MARCH_TAKER_ONLY"] = \
            "JULY_FULL_SESSION_2363"
        with pytest.raises(feas.ClaimRefused, match="frozen expected"):
            feas.build_ledger(POLYBOT_ROOT)
    finally:
        feas.ANCHORED_POPULATIONS["FEE_MARCH_TAKER_ONLY"] = "DOCUMENTED_SOURCE"


# --- factsheet builder, slice S1 (task 4; QMS #62 approved design) ----------

bf = _load("bf", "market_factsheet/build_factsheet.py")


def test_factsheet_s1_manifest_expander():
    """The closed-identity expansion of the REAL v0.8 manifest reproduces
    the QMS #37-verified 8,116-tuple set, unique, m15-only."""
    out_manifest, _ = bf.load_manifests()
    ids = bf.expand_closed_identities(out_manifest)
    assert len(ids) == 8116 == len(set(ids))
    assert all(t[1] == "m15" for t in ids)
    assert ("f01", "m15", "spread", "all", "all", "p50",
            "primary", "none", "up", "none") in set(ids)


def test_factsheet_s1_input_verification(tmp_path):
    """All 11 pins are checked before any parse; a byte tamper and a
    missing file both refuse with the failing path named; the manifest
    must carry exactly the 11 frozen distinct paths."""
    import hashlib as h
    root = tmp_path / "root"
    ents = []
    for i, rel in enumerate(sorted(bf.EXPECTED_INPUT_PATHS)):
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        body = f"file{i}\n".encode()
        f.write_bytes(body)
        ents.append({"path": rel, "bytes": len(body),
                     "sha256": h.sha256(body).hexdigest()})
    man = {"inputs": ents}
    assert bf.verify_inputs(man, root) == 11
    victim = root / ents[3]["path"]
    victim.write_bytes(b"tampered!\n")
    with pytest.raises(bf.FactsheetRefused,
                       match=ents[3]["path"].split("/")[-1]):
        bf.verify_inputs(man, root)
    victim.unlink()
    with pytest.raises(bf.FactsheetRefused, match="missing"):
        bf.verify_inputs(man, root)


def _factsheet_root(tmp_path):
    """A synthetic root with a tiny tape + roster for D1/D2 fixtures."""
    root = tmp_path / "root"
    (root / "data" / "overlap_data_complete").mkdir(parents=True)
    cols = ["market", "window_ts", "etype", "ts_unix", "up_bid", "up_ask",
            "dn_bid", "dn_ask", "btc", "usd"]
    rows = [
        dict(market="m15", window_ts=9000, etype="BOOK", ts_unix=9001),
        dict(market="m15", window_ts=9000, etype="BOOK", ts_unix=9001),
        dict(market="m15", window_ts=9000, etype="BOOK", ts_unix=8999),
        dict(market="m15", window_ts=9000, etype="BOOK", ts_unix=9931),
        dict(market="m15", window_ts=9000, etype="BOOK", ts_unix=9002),
        dict(market="m5", window_ts=5000, etype="BOOK", ts_unix=5001),
        dict(market="m15", window_ts=9000, etype="BUY", ts_unix=9003,
             usd="10.5"),
        dict(market="m15", window_ts=9000, etype="SELL", ts_unix=9004,
             usd="5.25"),
        dict(market="m15", window_ts=9000, etype="WINDOW", ts_unix=9900),
        dict(market="m15", window_ts=9900, etype="WINDOW", ts_unix=10800),
        dict(market="m5", window_ts=5000, etype="WINDOW", ts_unix=5300),
    ]
    with gzip.open(root / "data" / "overlap_data_complete"
                   / "event_tape_full.csv.gz", "wt", encoding="utf-8",
                   newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})
    with open(root / "data" / "overlap_data_complete" / "window_index.csv",
              "w", encoding="utf-8", newline="") as fh:
        fh.write("market,window_ts\nm15,9000\nm15,9900\nm5,5000\n")
    return root


FIXTURE_HEADLINE = {"data_rows": 11, "book_rows": 6, "buy_rows": 1,
                    "sell_rows": 1, "window_rows": 3, "m15_windows": 2,
                    "m5_windows": 1}
FIXTURE_M15 = {"m15_book_rows": 5, "m15_buy_rows": 1, "m15_sell_rows": 1,
               "m15_window_rows": 2, "m15_tape_rows": 9}
FIXTURE_D1 = {"full_dedup_snapshots": 4, "duplicate_keys": 1,
              "excess_rows": 1, "pre_start_rows": 1, "post_end_rows": 1,
              "post_end_windows": 1, "post_end_max_lateness_s": 31,
              "analytical_snapshots": 2}


def test_factsheet_s1_d1_d2_fixture(tmp_path):
    """D1 dedup/population semantics and the D2 re-derived equality gate,
    on a synthetic root: last-wins dedup, duplicate-key vs excess-row
    distinction, pre/post classification, and the zero-BOOK derivation."""
    root = _factsheet_root(tmp_path)
    d1 = bf.d1_ingest(root, headline_gates=FIXTURE_HEADLINE,
                      d1_gates=FIXTURE_D1, m15_gates=FIXTURE_M15)
    assert d1["d1"] == FIXTURE_D1
    # S4 additive extras: per-window fill side counts + exact usd sum
    from decimal import Decimal
    assert d1["m15_fill_side_counts"] == {(9000, "buy"): 1,
                                          (9000, "sell"): 1}
    assert d1["m15_fill_usd_sum"] == Decimal("15.75")
    assert len(d1["m15_window_tape_rows"]) == 2
    # D2: window 9900 has no BOOK rows -> derived {9900}
    derived = bf.d2_exclusion(root, d1["m15_book_window_set"],
                              frozen=frozenset({9900}))
    assert derived == frozenset({9900})
    # equality both directions: frozen-has-extra (derived missing it)…
    with pytest.raises(bf.FactsheetRefused, match=r"missing \[9901\]"):
        bf.d2_exclusion(root, d1["m15_book_window_set"],
                        frozen=frozenset({9900, 9901}))
    # …and derived-has-extra (frozen missing it) — QMS #63 finding 5a
    with pytest.raises(bf.FactsheetRefused, match=r"extra \[9900\]"):
        bf.d2_exclusion(root, d1["m15_book_window_set"],
                        frozen=frozenset())
    # a wrong D1 gate refuses
    bad = dict(FIXTURE_D1, analytical_snapshots=3)
    with pytest.raises(bf.FactsheetRefused, match="analytical_snapshots"):
        bf.d1_ingest(root, headline_gates=FIXTURE_HEADLINE, d1_gates=bad,
                     m15_gates=FIXTURE_M15)
    # a wrong headline gate refuses
    badh = dict(FIXTURE_HEADLINE, book_rows=7)
    with pytest.raises(bf.FactsheetRefused, match="book_rows"):
        bf.d1_ingest(root, headline_gates=badh, d1_gates=FIXTURE_D1,
                     m15_gates=FIXTURE_M15)
    # a wrong per-market m15 gate refuses (QMS #63 finding 1)
    badm = dict(FIXTURE_M15, m15_tape_rows=10)
    with pytest.raises(bf.FactsheetRefused, match="m15_tape_rows"):
        bf.d1_ingest(root, headline_gates=FIXTURE_HEADLINE,
                     d1_gates=FIXTURE_D1, m15_gates=badm)


def test_factsheet_s1_completeness_and_schema_gates(tmp_path):
    """QMS #63 findings 2 and 3: the input manifest must carry exactly the
    11 frozen distinct paths (a same-path-repeated manifest refuses; a
    one-entry manifest refuses); size and hash are checked independently;
    the normative manifest schema (artifact, normative flag, ordered
    columns and primary key) is gated."""
    import copy
    import json
    # completeness: eleven duplicates of one real path refuse
    real_path = "data/overlap_data_complete/window_index.csv"
    dup = {"inputs": [{"path": real_path, "bytes": 1, "sha256": "0" * 64}
                      for _ in range(11)]}
    with pytest.raises(bf.FactsheetRefused, match="completeness"):
        bf.verify_inputs(dup, tmp_path)
    one = {"inputs": [{"path": real_path, "bytes": 1, "sha256": "0" * 64}]}
    with pytest.raises(bf.FactsheetRefused, match="completeness"):
        bf.verify_inputs(one, tmp_path)
    # size AND hash reported independently on the same file
    import hashlib as h
    root = tmp_path / "r"
    for rel in bf.EXPECTED_INPUT_PATHS:
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    man = {"inputs": [{"path": rel, "bytes": 2, "sha256": "0" * 64}
                      for rel in sorted(bf.EXPECTED_INPUT_PATHS)]}
    try:
        bf.verify_inputs(man, root)
        assert False, "should have refused"
    except bf.FactsheetRefused as e:
        msg = str(e)
        assert "bytes != 2" in msg and "sha256 mismatch" in msg
    # manifest schema gates on tampered copies of the real manifests
    out_m, inp_m = bf.load_manifests()
    cdir = tmp_path / "contract"
    cdir.mkdir()
    def write_pair(o, i):
        (cdir / "output_identifier_manifest.json").write_text(
            json.dumps(o), encoding="utf-8")
        (cdir / "input_identity_manifest.json").write_text(
            json.dumps(i), encoding="utf-8")
    bad = copy.deepcopy(out_m); bad["artifact"] = "wrong"
    write_pair(bad, inp_m)
    with pytest.raises(bf.FactsheetRefused, match="artifact"):
        bf.load_manifests(cdir)
    bad = copy.deepcopy(out_m); bad["normative"] = False
    write_pair(bad, inp_m)
    with pytest.raises(bf.FactsheetRefused, match="normative"):
        bf.load_manifests(cdir)
    bad = copy.deepcopy(out_m); bad["primary_key"] =         list(reversed(bad["primary_key"]))
    write_pair(bad, inp_m)
    with pytest.raises(bf.FactsheetRefused, match="primary_key"):
        bf.load_manifests(cdir)
    bad = copy.deepcopy(out_m); bad["csv_columns"] = bad["csv_columns"][:-1]
    write_pair(bad, inp_m)
    with pytest.raises(bf.FactsheetRefused, match="csv_columns"):
        bf.load_manifests(cdir)
    # exact integral parsing: fractional ts refuses
    with pytest.raises(bf.FactsheetRefused, match="non-integral"):
        bf._exact_int("9001.5", "ts_unix")
    assert bf._exact_int("9001", "ts_unix") == 9001
    assert bf._exact_int("9001.0", "ts_unix") == 9001


# --- factsheet slice S2: D5 / f07 / f01-f02 / f05 / f06 ---------------------


def test_factsheet_s2_d5_and_f06_fixture():
    """D5 precedence on all five classes; F6 interval attribution,
    exact-integer sum-to-one, and transition counting on hand-computed
    values (window 9000: ts 9001,9002,9004,9010; caps incl. primary 5)."""
    mk = lambda ts, ub, ua, db, da: {
        "window_ts": "9000", "ts_unix": str(ts), "up_bid": ub, "up_ask": ua,
        "dn_bid": db, "dn_ask": da, "btc": "", "mins_left": "10"}
    rows = [
        mk(9001, "0.49", "0.51", "0.49", "0.51"),   # both valid
        mk(9002, "0.49", "0.50", "", ""),           # dn missing
        mk(9004, "0.98", "0.985", "0.02", "0.01"),  # dn crossed
        mk(9010, "x", "0.5", "0.0", "0.5"),         # up refused, dn boundary
    ]
    d5 = bf.d5_classify(rows)
    assert d5["counts"] == {"up_invalid": 1, "dn_invalid": 3,
                            "neither_leg_valid_count": 1,
                            "not_both_legs_valid_count": 3}
    classes = [(u, d) for _, u, _, _, d, _, _ in d5["states"]]
    assert classes == [("valid", "valid"), ("valid", "missing"),
                       ("valid", "crossed"),
                       ("integrity_refused", "boundary")]
    # full per-leg class partition (QMS #66 finding 1)
    assert d5["class_counts"]["up"] == {
        "d5_integrity_refused_count": 1, "d5_missing_count": 0,
        "d5_boundary_count": 0, "d5_crossed_count": 0,
        "d5_two_sided_valid_count": 3, "leg_invalid_count": 1}
    assert d5["class_counts"]["dn"] == {
        "d5_integrity_refused_count": 0, "d5_missing_count": 1,
        "d5_boundary_count": 1, "d5_crossed_count": 1,
        "d5_two_sided_valid_count": 1, "leg_invalid_count": 3}
    # bid = ask is valid at spread 0 (v0.5 D5 class 5)
    assert bf.classify_leg("0.5", "0.5") == ("valid", 500, 500)
    f06 = bf.f06_compute(d5["states"], gates=d5["counts"])
    # cap 5: prob p40_60 = 1+2 = 3 s; p95_100 = 5 s; stale = 1 s;
    # dn-spread invalid = 2+5 = 7 s; exactly one prob transition
    assert f06["time_in_state"][5]["prob"] == {"p40_60": 3, "p95_100": 5}
    assert f06["invalid_time"][5]["dn_spread"] == 7
    assert f06["stale_time"][5] == 1
    assert f06["total_observed_span_s"] == 9
    assert f06["prob_transition_counts"] == {"p40_60->p95_100": 1}
    # cap 1: every interval head is 1 s; stale = (1-1)+(2-1)+(6-1) = 6
    assert f06["stale_time"][1] == 6
    # per-window preservation for the S5 primary basis (QMS #66 finding 5)
    w = f06["per_window"][9000]
    assert w["span_s"] == 9
    assert w["state_time"][5]["prob"] == {"p40_60": 3, "p95_100": 5}
    assert w["state_time"][5]["up_spread"] == {20: 1, 10: 2, 5: 5}
    assert w["invalid_time"][5]["dn_spread"] == 7
    assert w["stale_time"][5] == 1 and w["stale_time"][1] == 6
    # a wrong invalid-driver gate refuses
    bad = dict(d5["counts"], up_invalid=2)
    with pytest.raises(bf.FactsheetRefused, match="up_invalid"):
        bf.f06_compute(d5["states"], gates=bad)


def test_factsheet_s2_f05_fixture():
    """F5 per-window arithmetic on hand-computed values: updates/min,
    coverage (incl. post-end overrun from the raw stream), gap exceedance
    and stale share at thr5; the undefined-count gate."""
    rows = [{"window_ts": "9000", "ts_unix": str(t)} for t in
            (9001, 9002, 9004, 9010)]
    f05 = bf.f05_compute({9000: rows}, {9000: 9905}, undefined_gate=0)
    w = f05["per_window"][9000]
    assert w["n_snapshots"] == 4 and w["observed_span_s"] == 9
    assert w["gaps"] == [1, 2, 6]
    assert w["updates_per_min"] == 20.0            # 3 / (9/60)
    assert w["coverage_first_gap_s"] == 1
    assert w["coverage_last_gap_s"] == 890         # (9000+900) - 9010
    assert w["coverage_post_end_overrun_s"] == 5   # 9905 - 9900
    assert w["gap_exceed_count_thr5"] == 1
    assert abs(w["gap_exceed_fraction_thr5"] - 1 / 3) < 1e-12
    assert abs(w["stale_time_share_thr5"] - 1 / 9) < 1e-12
    # a single-snapshot window is undefined and gated
    with pytest.raises(bf.FactsheetRefused, match="undefined"):
        bf.f05_compute({9000: rows[:1]}, {}, undefined_gate=0)
    f05b = bf.f05_compute({9000: rows[:1]}, {}, undefined_gate=1)
    assert f05b["updates_per_min_undefined_window_count"] == 1


def test_factsheet_s2_f07_and_f0102_fixture(tmp_path):
    """F7 retention (>=30 one-second returns), Hazen-uniform tercile cuts
    with boundaries->lower, regime reconciliation gates; f01/f02 shares,
    sub-grid share, and TTR tagging on the same synthetic root."""
    root = tmp_path / "root"
    (root / "data" / "overlap_data_complete").mkdir(parents=True)
    (root / "v10").mkdir()
    with open(root / "data" / "overlap_data_complete" / "window_index.csv",
              "w", encoding="utf-8", newline="") as fh:
        fh.write("market,window_ts,question\nm15,9000,Q1\nm15,9900,Q2\n")
    with open(root / "v10" / "window_regime9_2026-06-21.csv", "w",
              encoding="utf-8", newline="") as fh:
        fh.write("window_ts,question,early,late,bracket\n"
                 "9900,Q2,Trend,Range,Trend->Range\n"
                 "7777,QX,Trend,Trend,Trend->Trend\n")
    w2 = [{"window_ts": "9900", "ts_unix": str(9901 + i),
           "up_bid": "0.49", "up_ask": "0.51", "dn_bid": "0.49",
           "dn_ask": "0.51", "btc": str(100.0 + i * 0.01),
           "mins_left": "14"} for i in range(31)]
    by_window = {9900: w2}
    f07 = bf.f07_compute(by_window, root, retention_gate=1)
    assert f07["tercile_window_counts"] == {"ter1": 1}
    assert f07["tercile_lo"] == f07["tercile_hi"] == \
        list(f07["rv_by_window"].values())[0]
    assert f07["regime_recon"] == {
        "regime_rows_not_in_roster_count": 1,
        "roster_windows_without_regime_count": 1}
    # three SEPARATE cross-tabs with manifest encodings (QMS #66 finding 3)
    assert f07["regime_cross_counts"] == {
        "regime_early": {"ter1|trend": 1},
        "regime_late": {"ter1|range": 1},
        "regime_bracket": {"ter1|trend__range": 1}}
    # retention gate refuses when wrong
    with pytest.raises(bf.FactsheetRefused, match="retention"):
        bf.f07_compute(by_window, root, retention_gate=2)
    # non-positive non-empty btc refuses (QMS #66 R2)
    corrupt = [dict(r) for r in w2]
    corrupt[5]["btc"] = "0"
    with pytest.raises(bf.FactsheetRefused, match="btc integrity"):
        bf.f07_compute({9900: corrupt}, root, retention_gate=1)
    # an ISOLATED malformed btc (no 1 s neighbor) also refuses (finding 4)
    isolated = [dict(r) for r in w2] + [{
        "window_ts": "9900", "ts_unix": "9950", "up_bid": "0.49",
        "up_ask": "0.51", "dn_bid": "0.49", "dn_ask": "0.51",
        "btc": "abc", "mins_left": "14"}]
    with pytest.raises(bf.FactsheetRefused, match="btc integrity"):
        bf.f07_compute({9900: isolated}, root, retention_gate=1)
    # f01/f02 over window 9900's valid rows plus one off-grid row
    extra = {"window_ts": "9900", "ts_unix": "9950", "up_bid": "0.981",
             "up_ask": "0.982", "dn_bid": "", "dn_ask": "",
             "btc": "", "mins_left": "16"}      # ttr out of range -> refused
    d5 = bf.d5_classify(w2 + [extra])
    f = bf.f0102_observations(d5["states"], f07["tercile_by_window"])
    assert f["shares"]["up"]["n_valid_rows"] == 32
    assert f["shares"]["up"]["spread_eq_0p010_share"] == 0
    assert abs(f["shares"]["up"]["spread_eq_0p001_share"] - 1 / 32) < 1e-12
    assert f["shares"]["dn"]["n_valid_rows"] == 31
    assert f["both_valid_rows"] == 31 and f["on_grid_rows"] == 31
    # legless D7 diagnostic: the mins_left=16 row counts ONCE (finding 2)
    assert f["d7_out_of_range_count"] == 1
    # the grid indicator keeps window + TTR identity (finding 6)
    assert f["grid_counts"] == {(9900, "12_15"): [31, 31]}
    assert f["spread_hist"]["up"] == {20: 31, 1: 1}
    # every 9900 observation carries its tercile tag
    assert all(o[4] == "ter1" for o in f["obs"]["dn"])


def test_factsheet_s2_hazen_discriminates():
    """The ratified Hazen operator (plot positions (i-0.5)/n) on [1,2,3,4]
    gives 11/6 and 19/6 at q = 1/3, 2/3 — values NumPy's default type-7
    operator ((n-1)q interpolation) would report as exactly 2 and 3."""
    lo = bf._hazen_quantile_uniform([1, 2, 3, 4], 1 / 3)
    hi = bf._hazen_quantile_uniform([1, 2, 3, 4], 2 / 3)
    assert abs(lo - 11 / 6) < 1e-12 and lo != 2.0
    assert abs(hi - 19 / 6) < 1e-12 and hi != 3.0
    # clamping at the extreme plot positions
    assert bf._hazen_quantile_uniform([1, 2, 3, 4], 0.0) == 1.0
    assert bf._hazen_quantile_uniform([1, 2, 3, 4], 1.0) == 4.0


def test_factsheet_s2_regime_gates(tmp_path):
    """F7 regime-file refusals: duplicate window_ts, question mismatch,
    and out-of-domain regime values all refuse."""
    roots = []

    def build_root(regime_body, roster_body="m15,9900,Q2\n"):
        root = tmp_path / f"root{len(roots)}"
        roots.append(root)
        (root / "data" / "overlap_data_complete").mkdir(parents=True)
        (root / "v10").mkdir()
        with open(root / "data" / "overlap_data_complete"
                  / "window_index.csv", "w", encoding="utf-8",
                  newline="") as fh:
            fh.write("market,window_ts,question\n" + roster_body)
        with open(root / "v10" / "window_regime9_2026-06-21.csv", "w",
                  encoding="utf-8", newline="") as fh:
            fh.write("window_ts,question,early,late,bracket\n" + regime_body)
        return root
    w2 = [{"window_ts": "9900", "ts_unix": str(9901 + i),
           "up_bid": "0.49", "up_ask": "0.51", "dn_bid": "0.49",
           "dn_ask": "0.51", "btc": str(100.0 + i * 0.01),
           "mins_left": "14"} for i in range(31)]
    ok = "9900,Q2,Whip,Trend,Whip->Trend\n"
    f07 = bf.f07_compute({9900: w2}, build_root(ok), retention_gate=1)
    assert f07["regime_cross_counts"]["regime_early"] == {"ter1|whip": 1}
    assert f07["regime_cross_counts"]["regime_bracket"] == \
        {"ter1|whip__trend": 1}
    with pytest.raises(bf.FactsheetRefused, match="regime uniqueness"):
        bf.f07_compute({9900: w2}, build_root(ok + ok), retention_gate=1)
    with pytest.raises(bf.FactsheetRefused, match="roster uniqueness"):
        bf.f07_compute({9900: w2},
                       build_root(ok, roster_body="m15,9900,Q2\nm15,9900,Q2\n"),
                       retention_gate=1)
    with pytest.raises(bf.FactsheetRefused, match="question gate"):
        bf.f07_compute({9900: w2},
                       build_root("9900,QX,Whip,Trend,Whip->Trend\n"),
                       retention_gate=1)
    # each regime field independently domain-gated on a contributing row
    with pytest.raises(bf.FactsheetRefused, match="regime_early"):
        bf.f07_compute({9900: w2},
                       build_root("9900,Q2,Chop,Trend,Whip->Trend\n"),
                       retention_gate=1)
    with pytest.raises(bf.FactsheetRefused, match="regime_late"):
        bf.f07_compute({9900: w2},
                       build_root("9900,Q2,Whip,Chop,Whip->Trend\n"),
                       retention_gate=1)
    with pytest.raises(bf.FactsheetRefused, match="regime_bracket"):
        bf.f07_compute({9900: w2},
                       build_root("9900,Q2,Whip,Trend,Whip->Chop\n"),
                       retention_gate=1)
    # QMS #67 finding 1: the gate is population-independent — an unknown
    # value refuses on an OUT-OF-ROSTER regime row ...
    with pytest.raises(bf.FactsheetRefused, match="regime_early"):
        bf.f07_compute({9900: w2},
                       build_root(ok + "7777,QX,Chop,Trend,Chop->Trend\n"),
                       retention_gate=1)
    # ... and on a JOINED row whose window has no retained volatility
    with pytest.raises(bf.FactsheetRefused, match="regime_bracket"):
        bf.f07_compute(
            {9900: w2},
            build_root(ok + "9000,Q1,Trend,Trend,Trend->Chop\n",
                       roster_body="m15,9000,Q1\nm15,9900,Q2\n"),
            retention_gate=1)


def test_factsheet_s2_d7_boundary_conventions():
    """Exact v0.4 boundary semantics: TTR buckets are lower-exclusive
    (12 < m <= 15 etc., closed at 0); probability bands are
    lower-inclusive half-open with [.95, 1] closed."""
    seg = bf._ttr_segment
    assert seg("15") == "12_15" and seg("12.0001") == "12_15"
    assert seg("12") == "9_12" and seg("9") == "6_9"
    assert seg("6") == "3_6" and seg("3") == "0_3" and seg("0") == "0_3"
    assert seg("15.0001") is None and seg("-0.0001") is None
    assert seg("nan") is None and seg("inf") is None and seg("x") is None
    p = bf._prob_segment          # argument is 2*mid in mills
    assert p(99) == "p00_05" and p(100) == "p05_20"
    assert p(399) == "p05_20" and p(400) == "p20_40"
    assert p(799) == "p20_40" and p(800) == "p40_60"
    assert p(1199) == "p40_60" and p(1200) == "p60_80"
    assert p(1599) == "p60_80" and p(1600) == "p80_95"
    assert p(1899) == "p80_95" and p(1900) == "p95_100"
    assert p(2000) == "p95_100"


def test_factsheet_s2_primary_vs_pooled_preservation():
    """The preserved S2 structures must support pooled AND equal-window
    primary statistics that actually DIFFER on unequal windows
    (QMS #66/#67 requirement): F2 grid indicator pooled 0.25 vs
    equal-window 0.5; F6 prob state-time share pooled 7/12 vs
    equal-window 0.75."""
    def mk(wts, ts, ub, ua, db, da):
        return {"window_ts": str(wts), "ts_unix": str(ts), "up_bid": ub,
                "up_ask": ua, "dn_bid": db, "dn_ask": da, "btc": "",
                "mins_left": "14"}
    # F2: window 9000 = 1 both-valid row ON the 0.01 grid; window 9100 =
    # 3 both-valid rows OFF it
    rows_f2 = [mk(9000, 9001, "0.49", "0.51", "0.49", "0.51")] + [
        mk(9100, 9101 + i, "0.491", "0.511", "0.489", "0.509")
        for i in range(3)]
    f = bf.f0102_observations(bf.d5_classify(rows_f2)["states"], {})
    assert f["grid_counts"] == {(9000, "12_15"): [1, 1],
                                (9100, "12_15"): [3, 0]}
    pooled = f["on_grid_rows"] / f["both_valid_rows"]
    by_w = {}
    for (wts, _), (n, on) in f["grid_counts"].items():
        c = by_w.setdefault(wts, [0, 0])
        c[0] += n
        c[1] += on
    equal_window = sum(on / n for n, on in by_w.values()) / len(by_w)
    assert pooled == 0.25 and equal_window == 0.5

    # F6: window 9000 = span 2, fully in-state; window 9100 = span 10,
    # 5 s in-state at cap 5 and 5 s stale
    rows_f6 = [mk(9000, 9001, "0.49", "0.51", "", ""),
               mk(9000, 9003, "0.49", "0.51", "", ""),
               mk(9100, 9101, "0.97", "0.99", "", ""),
               mk(9100, 9111, "0.97", "0.99", "", "")]
    d5 = bf.d5_classify(rows_f6)
    f06 = bf.f06_compute(d5["states"], gates=d5["counts"])
    pw = f06["per_window"]
    assert pw[9000]["span_s"] == 2 and pw[9100]["span_s"] == 10
    assert pw[9000]["state_time"][5]["prob"] == {"p40_60": 2}
    assert pw[9100]["state_time"][5]["prob"] == {"p95_100": 5}
    assert pw[9000]["stale_time"][5] == 0 and pw[9100]["stale_time"][5] == 5
    pooled_share = (sum(sum(w["state_time"][5]["prob"].values())
                        for w in pw.values())
                    / sum(w["span_s"] for w in pw.values()))
    ew_share = sum(sum(w["state_time"][5]["prob"].values()) / w["span_s"]
                   for w in pw.values()) / len(pw)
    assert abs(pooled_share - 7 / 12) < 1e-12
    assert ew_share == 0.75 and pooled_share != ew_share
    # pooled totals must equal the sum of the preserved per-window values
    assert f06["time_in_state"][5]["prob"] == {"p40_60": 2, "p95_100": 5}
    assert f06["stale_time"][5] == 5


# --- factsheet slice S3: F3/F4 depth ladders --------------------------------


def test_factsheet_s3_ladder_validation():
    """The frozen F3 ladder rules on every failure class, in exact
    Decimal. The 0.93 case discriminates the Decimal parse from any
    float-based one: float 0.93 * 1000 = 930.0000000000001 fails a grid
    check, Decimal('0.93') * 1000 == 930 exactly."""
    from decimal import Decimal
    ok, levels = bf._parse_ladder("[[0.93, 3379.06], [0.94, 63.67]]",
                                  "0.93", "ask")
    assert ok == "ok"
    assert levels == [(Decimal("0.93"), Decimal("3379.06")),
                      (Decimal("0.94"), Decimal("63.67"))]
    assert bf._parse_ladder("", "0.5", "bid") == ("absent", None)
    assert bf._parse_ladder("[]", "0.5", "bid") == ("absent", None)
    for bad in ("xx",                        # malformed JSON
                '{"a": 1}',                  # not a list
                "[[0.5]]",                   # wrong arity
                '[["0.5", 1]]',              # string price
                "[[0.5005, 1]]",             # off the 0.001 grid
                "[[1.0, 5]]",                # price not < 1
                "[[0.0, 5]]",                # price not > 0
                "[[0.5, 0]]",                # size not > 0
                "[[0.5, -1]]",               # negative size
                "[[0.5, 1], [0.6, 1]]",      # bids not descending
                "[[0.5, 1], [0.5, 2]]"):     # duplicate price
        assert bf._parse_ladder(bad, "0.5", "bid") == ("invalid", None), bad
    assert bf._parse_ladder("[[0.62, 2.0], [0.61, 3.0]]",
                            "0.62", "ask") == ("invalid", None)
    # first level must equal the row's top-of-book; unparseable or empty
    # top-of-book cannot match
    assert bf._parse_ladder("[[0.49, 1]]", "0.50", "bid") == \
        ("mismatch", None)
    assert bf._parse_ladder("[[0.49, 1]]", "", "bid") == ("mismatch", None)
    assert bf._parse_ladder("[[0.49, 1]]", "x", "bid") == ("mismatch", None)
    # depth-source TTR: exact-Decimal m15_mins_left on the frozen v0.4
    # edges (QMS #69 R4); out-of-range/unparseable -> None
    s = bf._ttr_segment_decimal
    assert s("15") == "12_15" and s("12.001") == "12_15"
    assert s("12") == "9_12" and s("9") == "6_9"
    assert s("6") == "3_6" and s("3") == "0_3" and s("0") == "0_3"
    assert s("15.001") is None and s("-0.001") is None
    assert s("nan") is None and s("x") is None and s("") is None


def test_factsheet_s3_f0304_fixture(tmp_path):
    """F3/F4 end-to-end on a hand-computed gz book file under the QMS #69
    rulings: full eligible population (extra windows included, no
    vol_tercile), eligible-only window registration, column-driven TTR
    with a timestamp discriminator, both nominal endpoints, all four
    ladder statuses, band arithmetic, crossed pairs, imbalances."""
    import gzip as gz
    from decimal import Decimal
    cols = ["timestamp", "m15_window_ts", "m15_mins_left", "m15_up_bid",
            "m15_up_ask", "m15_down_bid", "m15_down_ask",
            "m15_up_depth_bids", "m15_up_depth_asks",
            "m15_down_depth_bids", "m15_down_depth_asks"]
    rows = [
        # A: everything valid; TTR DISCRIMINATOR — the timestamp implies
        # 898.5 s left (12_15) but the frozen column says 11.5 (9_12)
        ["9001.5", "9000", "11.5", "0.49", "0.51", "0.49", "0.51",
         "[[0.49, 2.0], [0.48, 3.0], [0.44, 5.0]]",
         "[[0.51, 4.0], [0.52, 1.0]]",
         "[[0.49, 1.0]]", "[[0.51, 7.0]]"],
        # B: outside the nominal window (9000 + 900 = 9900 < 9950)
        ["9950.0", "9000", "1.0", "0.49", "0.51", "0.49", "0.51",
         "[[0.49, 2.0]]", "[[0.51, 4.0]]", "[[0.49, 1.0]]",
         "[[0.51, 7.0]]"],
        # C: absent / invalid / mismatch / invalid ladders
        ["9002.0", "9000", "14.9", "0.49", "0.51", "0.31", "0.51",
         "[]", "xx", "[[0.30, 1.0]]", "[[0.62, 2.0], [0.61, 3.0]]"],
        # D: up ladders both 'ok' but crossed at best; dn absent;
        # unparseable mins_left -> TTR refused, row stays in population
        ["9003.0", "9000", "x", "0.52", "0.50", "", "",
         "[[0.52, 1.0]]", "[[0.5, 1.0]]", "", ""],
        # E: an ELIGIBLE row in a window beyond the roster — contributes
        # to F3/F4 with no vol_tercile label (QMS #69 R1 ruling)
        ["7778.0", "7777", "14.9", "0.49", "0.51", "0.49", "0.51",
         "[[0.49, 2.0]]", "[[0.51, 4.0]]", "[[0.49, 1.0]]",
         "[[0.51, 7.0]]"],
        # F: roster window 9900's ONLY row is out-of-window -> the window
        # is not book-bearing and stays reconciliation-missing
        ["10900.0", "9900", "1.0", "0.49", "0.51", "", "",
         "[[0.49, 1.0]]", "", "", ""],
        # G/H: both nominal endpoints are INCLUSIVE
        ["9000", "9000", "15", "0.49", "0.51", "", "",
         "[[0.49, 1.0]]", "", "", ""],
        ["9900", "9000", "0", "0.49", "0.51", "", "",
         "[[0.49, 1.0]]", "", "", ""],
    ]
    root = tmp_path / "root"
    (root / "data" / "overlap_data").mkdir(parents=True)
    with gz.open(root / "data" / "overlap_data" / "m15_book_overlap.csv.gz",
                 "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows(rows)
    d = bf.f0304_compute(root, frozenset({9000, 9900}), {9000: "ter1"})
    assert d["total_rows"] == 8 and d["out_of_window_rows"] == 2
    assert d["eligible_rows"] == 6
    assert d["eligible_window_count"] == 2      # {9000, 7777}
    assert d["extra_window_count"] == 1
    assert d["extra_window_eligible_rows"] == 1
    assert d["ttr_out_of_range_count"] == 1     # row D
    assert d["depth_window_recon_missing_count"] == 1   # 9900 (row F only)
    assert d["ladder_status_counts"] == {
        "up_bid": {"ok": 5, "absent": 1},
        "up_ask": {"ok": 3, "invalid": 1, "absent": 2},
        "dn_bid": {"ok": 2, "mismatch": 1, "absent": 3},
        "dn_ask": {"ok": 2, "invalid": 1, "absent": 3}}
    assert d["crossed_ladder_pair_count"] == {"up": 1, "dn": 0}
    assert abs(d["depth_nonempty_share"]["up_bid"] - 5 / 6) < 1e-12
    # row A up_bid: best 2.0; within .01 = 5.0; .03 = 5.0; .05 = 10;
    # total 10 — and the COLUMN TTR 9_12 controls, not the timestamp's
    assert d["f03_obs"][("up", "bid")][0] == (
        9000, "9_12", "p40_60", "ter1", Decimal("2.0"), Decimal("5.0"),
        Decimal("5.0"), Decimal("10.0"), Decimal("10.0"))
    # row E contributes with vol_tercile None
    e_obs = [o for o in d["f03_obs"][("up", "bid")] if o[0] == 7777]
    assert e_obs == [(7777, "12_15", "p40_60", None, Decimal("2.0"),
                      Decimal("2.0"), Decimal("2.0"), Decimal("2.0"),
                      Decimal("2.0"))]
    # row D contributes with TTR None (population retained)
    d_obs = [o for o in d["f03_obs"][("up", "bid")] if o[0] == 9000
             and o[1] is None]
    assert len(d_obs) == 1 and d_obs[0][3] == "ter1"
    # endpoint rows G/H present with their column TTRs (row D shares the
    # best size but carries TTR None and is excluded by the filter)
    assert [o[1] for o in d["f03_obs"][("up", "bid")]
            if o[4] == Decimal("1.0") and o[0] == 9000
            and o[1] is not None] == ["12_15", "0_3"]
    # F4: up rows A and E; (2-4)/(2+4) at best, (5-5)/(5+5) within .03
    assert len(d["f04_obs"]["up"]) == 2 and len(d["f04_obs"]["dn"]) == 2
    (wts, ttr, prob, ter, ib, i3) = d["f04_obs"]["up"][0]
    assert (wts, ttr, prob, ter) == (9000, "9_12", "p40_60", "ter1")
    assert ib == Decimal(-2) / Decimal(6) and i3 == 0
    assert d["f04_obs"]["dn"][0][4] == Decimal("-0.75")
    assert d["f04_obs"]["dn"][0][5] == Decimal("-0.75")
    # a malformed timestamp on an EXTRA-window row still refuses
    root2 = tmp_path / "root2"
    (root2 / "data" / "overlap_data").mkdir(parents=True)
    with gz.open(root2 / "data" / "overlap_data"
                 / "m15_book_overlap.csv.gz", "wt", encoding="utf-8",
                 newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerow(["xx", "7777", "1.0", "0.49", "0.51", "", "",
                    "[[0.49, 1.0]]", "", "", ""])
    with pytest.raises(bf.FactsheetRefused, match="timestamp integrity"):
        bf.f0304_compute(root2, frozenset({9000}), {})


# --- factsheet slice S4: F9 fills / F10 economics ---------------------------

W1 = 1774200000        # fixture m15 windows (fill_time-compatible epochs)
W2 = 1774200900
FILL_COLS = ["fill_time", "tx_hash", "evt_index", "order_hash", "token_id",
             "role", "side", "shares", "usdc_amount", "effective_price",
             "fee_usdc", "token_outcome_name", "question"]


def _fill(n, side, role, q, name, shares, usdc, effp,
          fill_time="2026-03-22 17:28:43.000 UTC"):
    return [fill_time, f"0xtx{n}", str(n), f"0xoh{n}", f"tok{n}",
            role, side, shares, usdc, effp, "0", name, q]


def _s4_roots(tmp_path, fill_rows):
    root = tmp_path / f"r{len(list(tmp_path.iterdir()))}"
    (root / "data" / "overlap_data_complete").mkdir(parents=True)
    with open(root / "data" / "overlap_data_complete" / "window_index.csv",
              "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["market", "window_ts", "question", "n_buy", "n_sell"])
        w.writerow(["m15", str(W1), "Q1", "3", "2"])
        w.writerow(["m15", str(W2), "Q2", "0", "0"])
        w.writerow(["m5", "77", "QM5", "9", "9"])   # filtered out
    with open(root / "data" / "dune_0x8dxd_15min_backfill.csv", "w",
              encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(FILL_COLS)
        w.writerows(fill_rows)
    return root


def test_factsheet_s4_f09_fixture(tmp_path):
    """F9 end-to-end on hand-computed fills: domain refusal, mapping,
    identity gate, per-window reconciliation gates, the 1e-9 canonical
    price gate, behavioral population, TTR from fill_time, and location
    bins with strict earliness."""
    from decimal import Decimal
    from fractions import Fraction
    # fill_time 17:28:43 UTC -> epoch 1774200523; seconds_left in W1 =
    # 1774200900 - 1774200523 = 377 -> TTR bucket 6_9
    rows = [
        _fill(1, "BUY", "MAKER", "Q1", "Up-Q1", "2", "1", "0.5"),
        _fill(2, "BUY", "TAKER", "Q1", "Down-Q1", "4", "1", "0.25"),
        _fill(3, "BUY", "MAKER", "Q1", "Up-Q1", "2", "1", "0.5"),
        _fill(4, "SELL", "MAKER", "Q1", "Up-Q1", "2", "1", "0.5"),
        _fill(5, "SELL", "TAKER", "Q1", "Up-Q1", "2", "1", "0.5"),
        _fill(6, "BUY", "MAKER", "QX", "Up-QX", "2", "1", "0.5"),  # unmapped
        _fill(7, "buy", "MAKER", "Q1", "Up-Q1", "2", "1", "0.5"),  # refused
    ]
    root = _s4_roots(tmp_path, rows)
    roster = bf.load_m15_roster_index(root)
    assert roster["by_question"] == {"Q1": W1, "Q2": W2}
    tape_counts = {(W1, "buy"): 3, (W1, "sell"): 2}
    tob = {(W1, "up"): [(Decimal("1774200522.5"), 490, 510),
                        (Decimal("1774200523"), 480, 520)]}
    f09 = bf.f09_compute(root, roster, tape_counts, tob,
                         tape_fill_usd_sum=Decimal("5"))
    assert f09["source_rows"] == 7
    assert f09["f9_domain_refused_count"] == 1
    assert f09["f9_unmapped_count"] == 1
    assert f09["mapped_fills"] == 5
    assert f09["behavioral_fills"] == 4          # 3 BUYs + MAKER SELL
    assert f09["behavioral_buy"] == 3 and f09["behavioral_maker_buy"] == 2
    assert f09["all_valid_mapped_sell"] == 2
    assert f09["all_valid_mapped_sell_maker"] == 1
    assert f09["ttr_refused_count"] == 0
    assert all(o[1] == "6_9" for o in f09["obs"])
    assert f09["max_price_diff"] == 0.0
    assert f09["f9_effprice_ratio_mismatch_count"] == 0
    assert f09["mapped_usdc_sum"] == Decimal("5")
    # per-window primary state preserved (QMS #71 finding 4)
    assert f09["per_window_maker_buy"] == {W1: 2}
    assert f09["classified_per_window"][1] == {(W1, "up", "buy"): 2,
                                               (W1, "up", "sell"): 1}
    assert f09["location_counts_per_window"][1] == {
        (W1, "up", "buy", "inside"): 2, (W1, "up", "sell", "inside"): 1}
    # location, age 1: the ts == epoch row is NOT usable (strict
    # earliness); the 0.5 s-old row classifies price 0.5 in (0.49, 0.51)
    up_buys = f09["location_counts"][1].get(("up", "buy", "inside"))
    assert up_buys == 2                          # fills 1 and 3
    assert f09["location_counts"][1].get(("up", "sell", "inside")) == 1
    # the dn fill has no book series -> unclassified at every age
    assert f09["unclassified_counts"][1]["buy"] == 1
    assert f09["unclassified_counts"][5]["buy"] == 1
    # identity duplicate refuses
    dup = rows + [_fill(1, "BUY", "MAKER", "Q1", "Up-Q1", "2", "1", "0.5")]
    with pytest.raises(bf.FactsheetRefused, match="identity gate"):
        bf.f09_compute(_s4_roots(tmp_path, dup), roster, tape_counts, tob)
    # reconciliation gate refuses on a tape-count tamper
    with pytest.raises(bf.FactsheetRefused, match="reconciliation gate"):
        bf.f09_compute(root, roster, {(W1, "buy"): 2, (W1, "sell"): 2}, tob)
    # canonical-price gate refuses beyond 1e-9 (fill 2 replaced in place
    # so the reconciliation counts stay 3 BUY / 2 SELL)
    bad = [rows[0], _fill(2, "BUY", "TAKER", "Q1", "Down-Q1",
                          "2", "1", "0.500000005")] + rows[2:5]
    with pytest.raises(bf.FactsheetRefused, match="canonical-price"):
        bf.f09_compute(_s4_roots(tmp_path, bad), roster, tape_counts, tob)
    # within-tolerance effective_price rounding passes and is measured
    near = [rows[0], _fill(2, "BUY", "TAKER", "Q1", "Down-Q1",
                           "3", "1", "0.3333333333")] + rows[2:5]
    f09b = bf.f09_compute(_s4_roots(tmp_path, near), roster,
                          tape_counts, tob)
    assert 0 < f09b["max_price_diff"] < 1e-9
    # QMS #71 finding 1: the price gate covers UNMAPPED domain-valid
    # fills too — a false effective price on an unmapped fill refuses
    atk = rows[:5] + [_fill(9, "BUY", "MAKER", "QX", "Up-QX",
                            "2", "1", "0.9")]
    with pytest.raises(bf.FactsheetRefused, match="canonical-price"):
        bf.f09_compute(_s4_roots(tmp_path, atk), roster, tape_counts, tob)
    # QMS #71 finding 3: the mapped-usd-vs-tape equality is a gate
    with pytest.raises(bf.FactsheetRefused, match="usd reconciliation"):
        bf.f09_compute(root, roster, tape_counts, tob,
                       tape_fill_usd_sum=Decimal("5.01"))


def test_factsheet_s4_primary_vs_pooled_preservation(tmp_path):
    """The preserved F9 per-window state must yield equal-window primary
    maker_share and location_share that DIFFER from pooled on unequal
    windows (QMS #71 finding 4): maker pooled 0.5 vs primary 2/3;
    inside-bin pooled 0.5 vs primary 2/3."""
    from decimal import Decimal
    t1 = "2026-03-22 17:28:43.000 UTC"     # -> W1 (epoch 1774200523)
    t2 = "2026-03-22 17:43:43.000 UTC"     # -> W2 (epoch 1774201423)
    rows = [
        _fill(1, "BUY", "MAKER", "Q1", "Up-Q1", "2", "1", "0.5",
              fill_time=t1),
        _fill(2, "BUY", "MAKER", "Q2", "Up-Q2", "2", "1", "0.5",
              fill_time=t2),
        _fill(3, "BUY", "TAKER", "Q2", "Up-Q2", "1", "0.9", "0.9",
              fill_time=t2),
        _fill(4, "BUY", "TAKER", "Q2", "Up-Q2", "1", "0.9", "0.9",
              fill_time=t2),
    ]
    root = _s4_roots(tmp_path, rows)
    with open(root / "data" / "overlap_data_complete" / "window_index.csv",
              "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["market", "window_ts", "question", "n_buy", "n_sell"])
        w.writerow(["m15", str(W1), "Q1", "1", "0"])
        w.writerow(["m15", str(W2), "Q2", "3", "0"])
    roster = bf.load_m15_roster_index(root)
    tob = {(W1, "up"): [(Decimal("1774200522.5"), 490, 510)],
           (W2, "up"): [(Decimal("1774201422.5"), 490, 510)]}
    f09 = bf.f09_compute(root, roster,
                         {(W1, "buy"): 1, (W2, "buy"): 3}, tob)
    # maker_share: pooled 2/4; equal-window primary (1/1 + 1/3)/2 = 2/3
    pw_b = {w: n for (w, s), n in f09["per_window_counts"].items()
            if s == "buy"}
    pooled = f09["behavioral_maker_buy"] / f09["behavioral_buy"]
    primary = sum(f09["per_window_maker_buy"].get(w, 0) / n
                  for w, n in pw_b.items()) / len(pw_b)
    assert pooled == 0.5 and abs(primary - 2 / 3) < 1e-12
    # location inside-share: W1 fill at 0.5 -> inside; W2 fills at 0.5
    # inside and 0.9/0.9 -> gt_ask twice; pooled 2/4, primary 2/3
    cw = f09["classified_per_window"][1]
    lw = f09["location_counts_per_window"][1]
    assert cw == {(W1, "up", "buy"): 1, (W2, "up", "buy"): 3}
    shares = [lw.get((w, "up", "buy", "inside"), 0) / cw[(w, "up", "buy")]
              for w in (W1, W2)]
    primary_loc = sum(shares) / 2
    pooled_loc = (f09["location_counts"][1][("up", "buy", "inside")]
                  / sum(cw.values()))
    assert pooled_loc == 0.5 and abs(primary_loc - 2 / 3) < 1e-12


def test_factsheet_s4_f10_fixture(tmp_path):
    """F10 with the LEDGER as the authoritative metric source (QMS #71
    R3 ruling): gates on ledger totals/coverage/uniqueness; the tape
    WINDOW rows as an EXACT reconciliation gate (coverage, emptiness,
    and all five values); undefined ratio columns counted."""
    W3 = W2 + 900
    roster = {"by_window": {W1: {"question": "Q1", "n_buy": 0,
                                 "n_sell": 0},
                            W2: {"question": "Q2", "n_buy": 0,
                                 "n_sell": 0},
                            W3: {"question": "Q3", "n_buy": 0,
                                 "n_sell": 0}},
              "by_question": {"Q1": W1, "Q2": W2, "Q3": W3}}
    wrows = [
        {"window_ts": str(W1), "pnl": "1.50", "pair_cost": "0.90",
         "comp_winner": "0.60", "sellback": "0.10", "buy_usd": "100.00"},
        {"window_ts": str(W2), "pnl": "-0.50", "pair_cost": "0.95",
         "comp_winner": "0.40", "sellback": "0.20", "buy_usd": "50.00"},
        # a no-buy window: the three ratio columns legitimately undefined
        {"window_ts": str(W3), "pnl": "0.25", "pair_cost": "",
         "comp_winner": "", "sellback": "", "buy_usd": "0"},
    ]
    def write_ledger(root, ledger_rows):
        (root / "data" / "overlap_data_complete").mkdir(parents=True)
        with open(root / "data" / "overlap_data_complete"
                  / "true_per_window_ledger.csv", "w", encoding="utf-8",
                  newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["question", "pnl", "pair_cost", "comp_winner",
                        "sellback", "buy_usd"])
            w.writerows(ledger_rows)
        return root
    good = [["Q1", "1.50", "0.90", "0.60", "0.10", "100.00"],
            ["Q2", "-0.50", "0.95", "0.40", "0.20", "50.00"],
            ["Q3", "0.25", "", "", "", "0"]]
    root = write_ledger(tmp_path / "r0", good)
    f10 = bf.f10_compute(wrows, root, roster, pnl_total_gate="1.25",
                         pos_gate=2)
    assert f10["pnl_total"] == "1.25" and f10["positive_pnl_windows"] == 2
    assert f10["undefined_counts"] == {"pair_cost": 1, "comp_winner": 1,
                                       "sellback": 1}
    assert f10["window_reconciliation"] == "exact"
    # gate attacks on the authoritative ledger
    with pytest.raises(bf.FactsheetRefused, match="pnl_total gate"):
        bf.f10_compute(wrows, root, roster, pnl_total_gate="2.00",
                       pos_gate=2)
    with pytest.raises(bf.FactsheetRefused, match="positive-PnL gate"):
        bf.f10_compute(wrows, root, roster, pnl_total_gate="1.25",
                       pos_gate=3)
    # Sol's #71 attack: WINDOW pnl disagreeing with ledger pnl REFUSES
    tampered = [dict(wrows[0], pnl="99.00")] + wrows[1:]
    with pytest.raises(bf.FactsheetRefused,
                       match="WINDOW reconciliation gate"):
        bf.f10_compute(tampered, root, roster, pnl_total_gate="1.25",
                       pos_gate=2)
    # emptiness disagreement refuses (value where the ledger is undefined)
    tampered2 = wrows[:2] + [dict(wrows[2], sellback="0.30")]
    with pytest.raises(bf.FactsheetRefused,
                       match="WINDOW reconciliation gate"):
        bf.f10_compute(tampered2, root, roster, pnl_total_gate="1.25",
                       pos_gate=2)
    # WINDOW rows must cover the ledger exactly
    with pytest.raises(bf.FactsheetRefused, match="do not cover"):
        bf.f10_compute(wrows[:2], root, roster, pnl_total_gate="1.25",
                       pos_gate=2)
    with pytest.raises(bf.FactsheetRefused, match="duplicate WINDOW"):
        bf.f10_compute(wrows + wrows[:1], root, roster,
                       pnl_total_gate="1.25", pos_gate=2)
    # ledger-side gates: unknown question / missing window / duplicate
    r1 = write_ledger(tmp_path / "r1", good + [["QX", "1", "", "", "",
                                                "0"]])
    with pytest.raises(bf.FactsheetRefused, match=r"not in\s+the roster"):
        bf.f10_compute(wrows, r1, roster, pnl_total_gate="1.25",
                       pos_gate=2)
    r2 = write_ledger(tmp_path / "r2", good[:2])
    with pytest.raises(bf.FactsheetRefused, match="cover the roster"):
        bf.f10_compute(wrows, r2, roster, pnl_total_gate="1.00",
                       pos_gate=1)
    r3 = write_ledger(tmp_path / "r3", good + good[:1])
    with pytest.raises(bf.FactsheetRefused, match="duplicated"):
        bf.f10_compute(wrows, r3, roster, pnl_total_gate="2.75",
                       pos_gate=3)
    # an empty pnl is never acceptable, in either source
    r4 = write_ledger(tmp_path / "r4",
                      [["Q1", "", "0.90", "0.60", "0.10", "100.00"]]
                      + good[1:])
    with pytest.raises(bf.FactsheetRefused, match="empty pnl"):
        bf.f10_compute(wrows, r4, roster, pnl_total_gate="1.25",
                       pos_gate=2)


# --- factsheet slice S5: D8 engine / serialization / row gates --------------


def test_factsheet_s5_engine():
    """The frozen D8 primitives: seed derivation (independent sha256
    re-derivation), value rendering incl. the zero policy and nonfinite
    refusals, weighted Hazen on hand-computed positions, and bootstrap
    determinism."""
    import hashlib as hl
    import json as js
    from decimal import Decimal
    ident = ("m15", "f01", "spread", "all", "all", "mean", "primary",
             "none", "up", "none")
    payload = js.dumps(["factsheet", *ident], separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")
    expect = int.from_bytes(hl.sha256(payload).digest()[:8], "big")
    assert bf.d8_seed(*ident) == expect
    assert bf._fmt_value(0.1) == "0.1" and bf._fmt_value(3) == "3"
    assert bf._fmt_value(-0.0) == "0" and bf._fmt_value(0.0) == "0"
    assert bf._fmt_value(None) == ""
    assert bf._fmt_value(Decimal("79163.0900")) == "79163.09"
    assert bf._fmt_value(Decimal("-0.00")) == "0"
    assert bf._fmt_value(Decimal("5")) == "5"
    with pytest.raises(bf.FactsheetRefused, match="nonfinite"):
        bf._fmt_value(float("inf"))
    with pytest.raises(bf.FactsheetRefused, match="nonfinite"):
        bf._fmt_value(Decimal("NaN"))
    # weighted Hazen: weights .5/.25/.25 -> positions .25/.625/.875;
    # q=0.5 interpolates 1 + (0.25/0.375) = 5/3
    got = bf._hazen_quantile_weighted([(1, 0.5), (2, 0.25), (3, 0.25)],
                                      0.5)
    assert abs(got - 5 / 3) < 1e-12
    lo1, hi1, u1 = bf._bootstrap_ci([1.0, 2.0, 3.0, 4.0], 42, b=300)
    lo2, hi2, u2 = bf._bootstrap_ci([1.0, 2.0, 3.0, 4.0], 42, b=300)
    assert (lo1, hi1, u1) == (lo2, hi2, u2) and u1 == 0
    assert 1.0 <= lo1 <= hi1 <= 4.0
    lo3, _, _ = bf._bootstrap_ci([1.0, 2.0, 3.0, 4.0], 43, b=300)
    assert lo3 != lo1                  # the seed matters


def test_factsheet_s5_rowbuilder_gates():
    """RowBuilder against the REAL manifest: duplicate-PK refusal,
    zero-support undefined rows, hand-computed share bases with CI
    columns, the closed-axis bidirectional refusal, the rule-domain
    refusal, and bytewise-sorted LF serialization."""
    manifest, _ = bf.load_manifests(bf.CONTRACT_DIR)
    rb = bf.RowBuilder(manifest)
    rb.emit_share("f02", "spread_eq_0p010_share", "all", "all", "none",
                  "up", "none", "fraction",
                  {1: (1, 2), 2: (0, 2), 3: (0, 0)},
                  ["primary", "pooled"])
    prim = rb.rows[("f02", "m15", "spread_eq_0p010_share", "all", "all",
                    "share", "primary", "none", "up", "none")]
    pool = rb.rows[("f02", "m15", "spread_eq_0p010_share", "all", "all",
                    "share", "pooled", "none", "up", "none")]
    assert prim["value"] == "0.25" and prim["n_windows"] == "2"
    assert prim["status"] == "ok" and prim["undefined_replicates"] == "0"
    assert prim["ci_lo"] != "" and prim["ci_hi"] != ""
    assert pool["value"] == "0.25" and pool["ci_lo"] == ""
    with pytest.raises(bf.FactsheetRefused, match="duplicate primary"):
        rb.emit_share("f02", "spread_eq_0p010_share", "all", "all",
                      "none", "up", "none", "fraction", {1: (1, 1)},
                      ["primary"])
    rb2 = bf.RowBuilder(manifest)
    rb2.emit_dist("f01", "spread", "prob", "p00_05", "none", "up",
                  "none", "price", {}, ["primary", "pooled"])
    row = rb2.rows[("f01", "m15", "spread", "prob", "p00_05", "p50",
                    "primary", "none", "up", "none")]
    assert row["status"] == "undefined" and row["value"] == ""
    # an empty builder fails the closed-axis bidirectional gate
    with pytest.raises(bf.FactsheetRefused, match="closed-axis gate"):
        bf.RowBuilder(manifest).gate_and_serialize()
    # full dummy closure + rule rows: manifest-correct metadata passes,
    # every deception refuses (QMS #73: gates must catch bad outputs
    # independently of the resolver)
    def dummy_row(pk):
        md = manifest["families"][pk[0]]["metrics"][pk[2]]
        n = "0" if md["stats"] in ("dist", "share") else ""
        return dict(zip(
            ("family", "market", "metric", "segment_axis", "segment",
             "statistic", "basis", "variant", "leg", "side"), pk),
            unit=md["unit"], status="undefined", value="",
            n_windows=n, n_observations=n,
            undefined_replicates="", ci_lo="", ci_hi="")

    def dummy_full():
        r = bf.RowBuilder(manifest)
        for pk in bf.expand_closed_identities(manifest):
            r.rows[pk] = dummy_row(pk)
        return r
    rule_pk = ("f02", "m15", "spread_value_share", "spread_bin", "0.010",
               "share", "pooled", "none", "up", "none")
    r = dummy_full()
    r.rows[rule_pk] = dummy_row(rule_pk)
    blobs = r.gate_and_serialize()
    assert set(blobs) == {f"f{n:02d}" for n in range(1, 11)}
    first = blobs["f01"].decode("utf-8").split("\n")
    assert first[0].startswith("family,market,metric")
    assert blobs["f01"].endswith(b"\n") and b"\r" not in blobs["f01"]
    # the independent rule-support reconciliation, both directions
    assert r.gate_and_serialize(expected_rule_rows={rule_pk})
    extra_pk = rule_pk[:4] + ("0.020",) + rule_pk[5:]
    with pytest.raises(bf.FactsheetRefused, match="rule-support gate"):
        r.gate_and_serialize(expected_rule_rows={rule_pk, extra_pk})
    with pytest.raises(bf.FactsheetRefused, match="rule-support gate"):
        r.gate_and_serialize(expected_rule_rows=set())
    # rule-domain refusals
    for bad_pk in (("f02", "m15", "spread_value_share", "spread_bin",
                    "0.9999", "share", "pooled", "none", "up", "none"),
                   ("f06", "m15", "prob_transition_count",
                    "prob_transition", "p00_05__p00_05", "count",
                    "pooled", "none", "none", "none")):
        r = dummy_full()
        r.rows[bad_pk] = dummy_row(bad_pk)
        with pytest.raises(bf.FactsheetRefused, match="rule-axis gate"):
            r.gate_and_serialize()
    # semantic-gate refusals: wrong unit, bad status, stray CI columns,
    # non-numeric value (Sol's #73 deceptions, now caught)
    victim = ("f01", "m15", "spread", "all", "all", "p50", "primary",
              "none", "up", "none")
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], unit="banana")
    with pytest.raises(bf.FactsheetRefused, match="semantic gate: unit"):
        r.gate_and_serialize()
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], status="fine")
    with pytest.raises(bf.FactsheetRefused, match="semantic gate: status"):
        r.gate_and_serialize()
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], status="ok", value="0.01",
                          ci_lo="0.1")
    with pytest.raises(bf.FactsheetRefused, match="CI columns"):
        r.gate_and_serialize()
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], status="ok", value="not-a-number")
    with pytest.raises(bf.FactsheetRefused, match="non-numeric"):
        r.gate_and_serialize()
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], status="ok")   # ok but empty
    with pytest.raises(bf.FactsheetRefused, match="empty value"):
        r.gate_and_serialize()
    # QMS #74 deceptions, each now caught:
    # (a) nonfinite value strings refuse
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], status="ok", value="nan")
    with pytest.raises(bf.FactsheetRefused, match="nonfinite value"):
        r.gate_and_serialize()
    # (b) fractional / negative count fields refuse
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], n_windows="1.5")
    with pytest.raises(bf.FactsheetRefused, match="nonnegative integer"):
        r.gate_and_serialize()
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], n_observations="-1")
    with pytest.raises(bf.FactsheetRefused, match="nonnegative integer"):
        r.gate_and_serialize()
    # (c) serialized identity columns must equal the dictionary PK
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], leg="dn")
    with pytest.raises(bf.FactsheetRefused, match="disagrees with"):
        r.gate_and_serialize()
    # (d) denominator placement: missing n on a dist row; n on a scalar
    r = dummy_full()
    r.rows[victim] = dict(r.rows[victim], n_windows="")
    with pytest.raises(bf.FactsheetRefused, match="missing n columns"):
        r.gate_and_serialize()
    scalar_pk = ("f07", "m15", "tercile_lo", "all", "all", "value",
                 "none", "none", "none", "none")
    r = dummy_full()
    r.rows[scalar_pk] = dict(r.rows[scalar_pk], status="ok", value="0.1",
                             n_windows="5", n_observations="5")
    with pytest.raises(bf.FactsheetRefused, match="scalar/count row"):
        r.gate_and_serialize()
    # (e) a contract-valid ci_unavailable row is ACCEPTED...
    ci_pk = ("f01", "m15", "spread", "all", "all", "mean", "primary",
             "none", "up", "none")
    r = dummy_full()
    r.rows[ci_pk] = dict(r.rows[ci_pk], status="ci_unavailable",
                         value="0.01", undefined_replicates="7")
    assert r.gate_and_serialize()
    # ...and a malformed one (zero replicates) refuses
    r = dummy_full()
    r.rows[ci_pk] = dict(r.rows[ci_pk], status="ci_unavailable",
                         value="0.01", undefined_replicates="0")
    with pytest.raises(bf.FactsheetRefused, match="ci_unavailable"):
        r.gate_and_serialize()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
