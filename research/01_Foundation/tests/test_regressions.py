"""Regression tests: every bug an audit round found, frozen as a test.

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
    assert len(b) == 2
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
        make_fill("TAKER", "BUY", "cpA"),           # counterparty MADE
        make_fill("MAKER", "SELL", "cpB"),          # wallet made
        make_fill("TAKER", "SELL", "cpC"),          # phantom -> excluded
    ])
    out = parts.market_section(f)
    assert out["raw_rows_in_file"] == 3
    assert out["phantom_taker_sell_rows_excluded"] == 1
    assert out["analytical_rows"] == 2
    assert out["distinct_counterparties"] == 2          # cpC invisible
    assert out["counterparty_addresses_acting_as_maker"] == 1
    assert out["wallet_maker_share_of_analytical"] == 0.5


def test_phantom_rows_excluded_from_analytical_grid(tmp_path):
    root = tmp_path
    for rel in struct.FILLS.values():
        write_csv(root / rel, [
            make_fill("MAKER", "BUY", "cpA", shares="10", usdc="5"),      # 0.50 on grid
            make_fill("TAKER", "SELL", "cpC", shares="3", usdc="1"),      # off-grid phantom
        ])
    out = struct.fills_section(root)["m15"]
    assert out["analytical_rows"] == 1
    assert out["exact_price_grid_analytical"] == {"0.01": 1}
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


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
