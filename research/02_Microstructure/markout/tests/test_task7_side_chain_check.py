"""Tests for task7_side_chain_check.py: the decoder A event parser and grouping, the frozen matching rule,
and the interval arithmetic (QMS #93 sections 4-6).  Synthetic receipts are built by hand from the pinned
V2 event layout; the July fixtures (Sol #76) are a regression check when their cached receipts exist."""
import json
from pathlib import Path

import pytest

import task7_side_chain_check as sc

EX = sc.V2_EXCHANGE
T_UP, T_DN = "1111", "2222"
OWNER, M1, M2 = "0x" + "aa" * 20, "0x" + "bb" * 20, "0x" + "cc" * 20


def _topic_addr(a):
    return "0x" + "0" * 24 + a[2:]


def _data(*words):
    return "0x" + "".join(f"{w:064x}" for w in words)


def of_log(li, oh, maker, taker, side, token, maker_amt, taker_amt, fee=0, emitter=EX, words=None):
    return {"address": emitter, "logIndex": hex(li),
            "topics": [sc.TOPIC["of_v2"], oh, _topic_addr(maker), _topic_addr(taker)],
            "data": _data(*(words if words is not None else (0 if side == "BUY" else 1, int(token), maker_amt, taker_amt, fee, 0, 0)))}


def om_log(li, oh, owner, side, token, maker_amt, taker_amt, emitter=EX):
    return {"address": emitter, "logIndex": hex(li), "topics": [sc.TOPIC["om_v2"], oh, _topic_addr(owner)],
            "data": _data(0 if side == "BUY" else 1, int(token), maker_amt, taker_amt)}


def split_log(li, amount):
    return {"address": sc.CTF, "logIndex": hex(li), "topics": [sc.TOPIC["split"], _topic_addr(EX), "0x" + "0" * 64, "0x" + "1" * 64],
            "data": _data(int(sc.CTF, 16), 128, amount, 2, 1, 2)}


def receipt(logs, status=1):
    return {"status": hex(status), "blockNumber": hex(100), "to": EX, "logs": logs}


def oh(n):
    return "0x" + f"{n:064x}"


def buy_direct_group(base, order, shares, usd, token=T_UP):
    """Maker SELL of the same token, then the terminal BUY OrderFilled + OrdersMatched."""
    return [of_log(base, oh(order + 100), M1, OWNER, "SELL", token, shares, usd),
            of_log(base + 1, oh(order), OWNER, EX, "BUY", token, usd, shares),
            om_log(base + 2, oh(order), OWNER, "BUY", token, usd, shares)]


# --------------------------------------------------------------------------- decoder A
def test_hand_built_buy_group_decodes_terminal_side_and_shares():
    d = sc.decode_receipt(receipt(buy_direct_group(0, 1, 10_860_000, 5_321_400)))
    assert len(d["groups"]) == 1 and not d["unpaired_orders_matched"] and not d["orphan_order_filled"]
    g = d["groups"][0]
    assert (g["side"], g["token"], g["shares"], g["owner"]) == ("BUY", T_UP, "10860000", OWNER)
    assert g["route"] == "DIRECT_ONLY" and g["n_direct"] == 1 and g["constituent_shares_equal_terminal"]


def test_hand_built_sell_group_uses_maker_amount_as_shares():
    logs = [of_log(0, oh(9), M1, OWNER, "BUY", T_DN, 3_100_000, 31_000_000),
            of_log(1, oh(8), OWNER, EX, "SELL", T_DN, 31_000_000, 3_100_000),
            om_log(2, oh(8), OWNER, "SELL", T_DN, 31_000_000, 3_100_000)]
    g = sc.decode_receipt(receipt(logs))["groups"][0]
    assert (g["side"], g["shares"], g["route"]) == ("SELL", "31000000", "DIRECT_ONLY")


def test_several_groups_and_a_repeated_order_hash_are_paired_by_adjacency():
    logs = buy_direct_group(0, 1, 5_000_000, 2_500_000) + buy_direct_group(3, 1, 7_000_000, 3_500_000)
    d = sc.decode_receipt(receipt(logs))
    assert [g["shares"] for g in d["groups"]] == ["5000000", "7000000"]
    assert [g["n_constituents"] for g in d["groups"]] == [1, 1]          # constituents stay group-local


def test_malformed_width_and_unknown_side_flag_are_recorded_not_decoded():
    bad_width = of_log(0, oh(1), OWNER, EX, "BUY", T_UP, 1, 1, words=(0, 1111, 1, 1))
    bad_flag = of_log(1, oh(1), OWNER, EX, "BUY", T_UP, 1, 1, words=(2, 1111, 1, 1, 0, 0, 0))
    d = sc.decode_receipt(receipt([bad_width, bad_flag, om_log(2, oh(1), OWNER, "BUY", T_UP, 1, 1)]))
    assert {m["malformed"] for m in d["malformed"]} == {"width", "side_flag_2"}
    assert not d["groups"] and len(d["unpaired_orders_matched"]) == 1


def test_orders_matched_with_mismatched_amounts_is_unpaired_and_fills_become_orphans():
    logs = buy_direct_group(0, 1, 5_000_000, 2_500_000)
    logs[2] = om_log(2, oh(1), OWNER, "BUY", T_UP, 2_500_000, 5_000_001)    # one base unit off
    d = sc.decode_receipt(receipt(logs + buy_direct_group(3, 2, 4_000_000, 2_000_000)))
    assert len(d["unpaired_orders_matched"]) == 1 and d["orphan_order_filled"] == [0, 1]
    assert len(d["groups"]) == 1 and d["groups"][0]["n_constituents"] == 1


def test_non_exchange_emitter_is_not_decoded():
    logs = buy_direct_group(0, 1, 5_000_000, 2_500_000)
    logs = [dict(lg, address="0x" + "dd" * 20) for lg in logs]
    d = sc.decode_receipt(receipt(logs))
    assert not d["groups"] and d["other_emitter_exchange_topics"] == 3


def test_mint_route_requires_a_group_local_split_of_the_same_amount():
    mint = [of_log(0, oh(50), M1, OWNER, "BUY", T_DN, 4_000_000, 10_000_000),
            split_log(1, 10_000_000),
            of_log(2, oh(1), OWNER, EX, "BUY", T_UP, 6_000_000, 10_000_000),
            om_log(3, oh(1), OWNER, "BUY", T_UP, 6_000_000, 10_000_000)]
    assert sc.decode_receipt(receipt(mint))["groups"][0]["route"] == "MINT_CONTAINING"
    no_split = [lg for lg in mint if lg["address"] != sc.CTF]
    assert sc.decode_receipt(receipt(no_split))["groups"][0]["route"] == "UNKNOWN"


# --------------------------------------------------------------------------- matching rule
def _case(side="BUY", size="10.86", token=T_UP):
    return {"case_id": "c1", "sample": "R", "side": side, "raw_size": size, "raw_timestamp": "1790380800642",
            "token": token}


def _dec(groups, status=1):
    d = sc.decode_receipt(receipt([lg for g in groups for lg in g], status=status))
    d.update({"receipt": "ok", "block_timestamp": 1790380802,
              "candidates": [g for g in d["groups"] if g["token"] == T_UP]})
    d["constituent_only_token_hits"] = 0
    return d


def test_single_candidate_agree_and_disagree():
    dec = _dec([buy_direct_group(0, 1, 10_860_000, 5_321_400)])
    assert sc.match_case(_case("BUY"), dec)["outcome"] == "AGREE"
    assert sc.match_case(_case("SELL"), dec)["outcome"] == "DISAGREE"


def test_one_base_unit_size_difference_is_unresolved_not_matched():
    dec = _dec([buy_direct_group(0, 1, 10_860_001, 5_321_400)])
    r = sc.match_case(_case("BUY"), dec)
    assert (r["outcome"], r["reason"], r["size_delta_units"]) == ("UNRESOLVED", "single_candidate_size_mismatch", 1)


def test_several_candidates_disambiguated_only_by_exact_amount():
    dec = _dec([buy_direct_group(0, 1, 5_000_000, 2_500_000), buy_direct_group(3, 2, 10_860_000, 5_000_000)])
    r = sc.match_case(_case("BUY"), dec)
    assert (r["outcome"], r["join"]) == ("AGREE", "amount_disambiguated")


def test_selection_never_consults_the_ws_side():
    sell_group = [of_log(10, oh(70), M1, OWNER, "BUY", T_UP, 5_000_000, 10_860_000),
                  of_log(11, oh(7), OWNER, EX, "SELL", T_UP, 10_860_000, 5_000_000),
                  om_log(12, oh(7), OWNER, "SELL", T_UP, 10_860_000, 5_000_000)]
    dec = _dec([buy_direct_group(0, 1, 10_860_000, 5_321_400), sell_group])     # same amount, opposite sides
    for ws_side in ("BUY", "SELL"):
        r = sc.match_case(_case(ws_side), dec)
        assert (r["outcome"], r["reason"]) == ("UNRESOLVED", "multiple_candidates")


def test_reverted_receipt_and_missing_terminal_are_unresolved():
    assert sc.match_case(_case(), _dec([buy_direct_group(0, 1, 10_860_000, 1)], status=0))["reason"] == "receipt_reverted"
    assert sc.match_case(_case(token=T_UP), _dec([buy_direct_group(0, 1, 10_860_000, 1, token=T_DN)]))["reason"] == "no_terminal_for_token"


def test_size_units_is_exact_decimal():
    assert sc.size_units("10.86") == 10_860_000 and sc.size_units("12.44898") == 12_448_980
    assert sc.size_units("1.0000001") is None and sc.size_units("x") is None


# --------------------------------------------------------------------------- intervals
def test_exact_upper_bounds_quoted_at_qms93():
    assert sc.cp_upper(0, 1000) == pytest.approx(1 - 0.05 ** (1 / 1000), rel=1e-9)        # 0.2991%
    assert sc.cp_upper(0, 900) == pytest.approx(0.003323, abs=5e-7)                         # 0.3323%
    assert sc.cp_upper(10, 1000) == pytest.approx(0.016903, abs=5e-6)                       # 1.6903%


def test_wilson_interval_contains_the_point_estimate():
    lo, hi = sc.wilson(896, 1000)
    assert lo < 0.896 < hi and hi - lo < 0.04


# --------------------------------------------------------------------------- July fixtures (regression)
JULY = Path(r"C:/Users/walte/OneDrive/Dokumente/Project_PolyBot/v10/analysis")


@pytest.mark.parametrize("key", ["cur_BUY", "cur_SELL"])
def test_july_v2_fixtures_reproduce_the_terminal(key):
    fx_path = JULY / "receipt_decoder_fixtures_2026-07-20.json"
    if not fx_path.exists():
        pytest.skip("July fixtures not available")
    fx = json.loads(fx_path.read_text(encoding="utf-8"))[key]
    rp = JULY / "receipt_cache_2026-07-20" / f"{fx['tx']}.json"
    if not rp.exists():
        pytest.skip("July receipt cache not available")
    d = sc.decode_receipt(json.loads(rp.read_text(encoding="utf-8")))
    term = fx["terminal"]
    hits = [g for g in d["groups"] if g["order_hash"] == term["order_hash"]]
    assert len(hits) == 1
    g = hits[0]
    assert (g["side"], g["token"], int(g["shares"]), g["route"]) == (term["side"], term["token_id"], term["shares"], fx["label"])
