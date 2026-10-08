"""Tests for task7_completeness_check.py (QMS #96 H): set comparison of provider log sets, errors versus empty
chunks, chunk boundaries, legacy fills without OrdersMatched, several terminal groups versus one WS row, delayed
settlement, fixed core intervals, linkage that never consults side or size, and the all-zero bootstrap."""
import pytest

import task7_completeness_check as cc
import task7_side_chain_check as sc

EX = sc.V2_EXCHANGE
UP, DN = "1111", "2222"
WIN = {"cid": "0xc1", "wts": 1_790_000_100, "tokens_up_dn": [UP, DN]}


def _addr_topic(a):
    return "0x" + "0" * 24 + a[2:]


def _data(*w):
    return "0x" + "".join(f"{x:064x}" for x in w)


def om(block, li, tx, side, token, maker, taker, emitter=EX, bh=None):
    return {"address": emitter, "blockHash": bh or f"0x{block:064x}", "blockNumber": hex(block), "transactionHash": tx,
            "transactionIndex": hex(1), "logIndex": hex(li), "removed": False,
            "topics": [sc.TOPIC["om_v2"], f"0x{li:064x}", _addr_topic("0x" + "aa" * 20)],
            "data": _data(0 if side == "BUY" else 1, int(token), maker, taker)}


def v1_of(block, li, tx, maker_asset, taker_asset):
    return {"address": "0x" + "c1" * 20, "blockHash": f"0x{block:064x}", "blockNumber": hex(block), "transactionHash": tx,
            "transactionIndex": hex(2), "logIndex": hex(li), "removed": False,
            "topics": [sc.TOPIC["of_v1"], f"0x{li:064x}", _addr_topic("0x" + "bb" * 20), _addr_topic("0x" + "cc" * 20)],
            "data": _data(maker_asset, taker_asset, 5, 7, 0)}


def tx(n):
    return f"0x{n:064x}"


# --------------------------------------------------------------------------- provider comparison and chunks
def test_equal_counts_with_different_events_are_not_equal_sets():
    a = [om(10, 1, tx(1), "BUY", UP, 5, 10), om(10, 2, tx(2), "SELL", DN, 10, 5)]
    b = [om(10, 1, tx(1), "BUY", UP, 5, 10), om(10, 2, tx(2), "SELL", DN, 10, 6)]       # one amount differs
    assert len(a) == len(b) and {cc.norm(x) for x in a} != {cc.norm(x) for x in b}


def test_rpc_error_is_split_and_never_returned_as_an_empty_chunk(monkeypatch):
    calls = []

    def fake_rpc(provider, method, params, retries=3):
        frm, to = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        calls.append((frm, to))
        if to - frm >= 2:
            return {}, {"failed": True, "last": "range too large"}
        if frm == 13:
            return {}, {"failed": True, "last": "permanent"}
        return {}, {"result": []}                                        # a genuine empty response
    monkeypatch.setattr(sc, "rpc", fake_rpc)
    chunks = cc.get_logs("p", 10, 14, "A")
    ok = sorted((c["from"], c["to"]) for c in chunks if not c.get("failed"))
    bad = [(c["from"], c["to"]) for c in chunks if c.get("failed")]
    assert bad == [(13, 13)]                                              # the error stays an error
    covered = sorted(ok + bad)
    assert covered[0][0] == 10 and covered[-1][1] == 14
    assert all(b[0] == a[1] + 1 for a, b in zip(covered, covered[1:]))    # inclusive, contiguous, no overlap


def test_suspicious_cap_is_split(monkeypatch):
    def fake_rpc(provider, method, params, retries=3):
        frm, to = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        return {}, {"result": [{}] * (cc.SUSPICIOUS_CAP if to > frm else 3)}
    monkeypatch.setattr(sc, "rpc", fake_rpc)
    chunks = cc.get_logs("p", 0, 3, "A")
    assert all(c["from"] == c["to"] and c["n"] == 3 for c in chunks) and len(chunks) == 4


# --------------------------------------------------------------------------- decoding
def test_legacy_fill_without_orders_matched_is_a_scope_case_not_a_trade():
    lg = v1_of(10, 3, tx(9), 0, int(UP))
    assert cc.event_tokens(lg) == [UP]
    e = cc.decode_event(lg, 1_790_000_200)
    assert e["kind"] == "v1_of"                                          # not primary: UNRESOLVED_SETTLEMENT_SCOPE in stats


def test_other_emitter_and_zero_share_are_not_primary():
    assert cc.decode_event(om(10, 1, tx(1), "BUY", UP, 5, 10, emitter="0x" + "e2" * 20), 1)["kind"] == "other_emitter_om_v2"
    assert cc.decode_event(om(10, 1, tx(1), "BUY", UP, 5, 0), 1)["kind"] == "zero_share"
    e = cc.decode_event(om(10, 1, tx(1), "SELL", UP, 31, 9), 1)
    assert (e["kind"], e["shares"], e["side"]) == ("primary", "31", "SELL")


# --------------------------------------------------------------------------- intervals
def test_core_interval_is_fixed_and_half_open():
    w = WIN["wts"]
    assert not cc.in_core(w + 9.999, w) and cc.in_core(w + 10, w)
    assert cc.in_core(w + 889.999, w) and not cc.in_core(w + 890, w)


def _ev(block_time, n, side="BUY", token=UP, shares=10_000_000, li=1):
    e = cc.decode_event(om(100, li, tx(n), side, token, 5_000_000 if side == "BUY" else shares,
                           shares if side == "BUY" else 5_000_000), block_time)
    return e


def _ws(n, side="BUY", token=UP, size="10", exch_ms=None):
    return {"tx": tx(n), "tok": token, "side": side, "raw_size": size, "exch_ms": exch_ms, "file": "f", "line": n}


def test_outage_does_not_shrink_the_target_interval():
    # a chain group in the core with no WS row anywhere is a candidate absence whatever the book/connection state
    recs = cc.link_window(WIN, [_ev(WIN["wts"] + 300, 1)], [])
    assert recs[0]["in_core"] and recs[0]["status"] == "CHAIN_ONLY_CANDIDATE"


# --------------------------------------------------------------------------- linkage
def test_linkage_never_consults_side_or_size():
    recs = cc.link_window(WIN, [_ev(WIN["wts"] + 300, 1, side="SELL")], [_ws(1, side="BUY", size="99")])
    r = recs[0]
    assert r["status"] == "MATCHED" and r["side_agree"] is False and r["size_agree"] is False


def test_several_terminal_groups_against_one_ws_row_is_ambiguous():
    evs = [_ev(WIN["wts"] + 300, 1, li=1), _ev(WIN["wts"] + 300, 1, li=2)]
    recs = cc.link_window(WIN, evs, [_ws(1)])
    assert [r["status"] for r in recs] == ["AMBIGUOUS_GROUPING", "AMBIGUOUS_GROUPING"]


def test_duplicate_ws_rows_are_ambiguous_and_absent_bucket_is_candidate():
    recs = cc.link_window(WIN, [_ev(WIN["wts"] + 300, 1), _ev(WIN["wts"] + 301, 2)], [_ws(1), _ws(1)])
    assert recs[0]["status"] == "AMBIGUOUS_GROUPING" and recs[1]["status"] == "CHAIN_ONLY_CANDIDATE"


def test_delayed_settlement_matches_across_the_core_edge():
    # settled 30 s after the window end (beyond 5 s and inside the padding): a WS row from inside the core still links
    recs = cc.link_window(WIN, [_ev(WIN["wts"] + 930, 1)], [_ws(1, exch_ms=(WIN["wts"] + 880) * 1000)])
    assert recs[0]["status"] == "MATCHED" and not recs[0]["in_nominal"]


def test_reverse_fetches_receipt_for_settlement_beyond_pull(monkeypatch, tmp_path):
    # The venue timestamp is in the core; settlement is beyond the 120-second pull padding.
    monkeypatch.setattr(cc, "OUT", tmp_path / "outputs")
    monkeypatch.setattr(cc, "SEALED", tmp_path / "sealed")
    cc.OUT.mkdir()
    cc.SEALED.mkdir()
    sc.write_json(cc.OUT / "decoder_comparison.json", {"decoders_agree": True})
    sc.write_json(cc.SEALED / "sample.json", {"R": [{**WIN, "retained": True}], "T": []})
    sc.write_json(cc.SEALED / "chain_events_A.json", {WIN["cid"]: {"events": []}})
    row = _ws(1, exch_ms=(WIN["wts"] + 880) * 1000)
    late = _ev(WIN["wts"] + 1030, 1)
    assert late["block_time"] > WIN["wts"] + cc.WINDOW_S + cc.PAD_S
    monkeypatch.setattr(cc, "scan_trades", lambda cids: ({WIN["cid"]: [row]}, {}))
    monkeypatch.setattr(cc, "scan_sidecar", lambda cids: {})
    calls = []

    def receipt(tx_hash, token):
        calls.append((tx_hash, token))
        return {"providers_agree": True, cc.PROVIDER_A: {
            "available": True, "status": 1, "terminal_groups_for_token": [late]}}

    monkeypatch.setattr(cc, "receipt_view", receipt)
    cc.match(None)
    reverse = cc.gz_json_read(cc.OUT / "reverse.json.gz")
    assert calls == [(row["tx"], row["tok"])]
    assert len(reverse) == 1
    assert reverse[0]["status"] == "SETTLED_OUTSIDE_PULL"
    assert reverse[0]["providers_agree"] is True


# --------------------------------------------------------------------------- statistics
def test_all_zero_bootstrap_does_not_certify_a_zero_upper_bound():
    rows = [{"N": 100, "M": 0} for _ in range(60)]
    b = cc.bootstrap(rows, cc.ratio, reps=200)
    assert b["all_zero"] and b["hi"] == 0.0           # flagged; stats() reports it as non-informative, not as a bound


def test_hypergeometric_window_bound_quoted_at_qms96():
    assert cc.hypergeom_upper(0, 60, 1750) == 83      # 4.74% of 1,750 windows


@pytest.mark.parametrize("raw,units", [("10", 10_000_000), ("12.44898", 12_448_980), ("1.0000001", None)])
def test_size_units_reused_from_side_check(raw, units):
    assert sc.size_units(raw) == units
