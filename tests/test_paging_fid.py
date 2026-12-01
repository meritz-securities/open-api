"""시세 계열 연속조회 — 응답 본문의 tr_cont "1" 로 다음 페이지를 잇는다.

계좌 계열은 rsp_cd "5762" 가 신호이고, 시세 계열은 성공 코드가 "0000" 그대로이며
응답 본문의 tr_cont 가 신호다. 두 신호를 섞으면 한쪽에서 순회가 일찍 끊기거나
끝나지 않는다.
"""
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MERITZ_CATALOG", str(ROOT / "meritz/data" / "catalog.json"))
os.environ.setdefault("MERITZ_NO_ENV_FILE", "1")

from meritz.core.catalog import load_catalog  # noqa: E402
from meritz.core.client import (  # noqa: E402
    PAGE_MORE, PAGING_BY_RSP_CD, PAGING_BY_TR_CONT, PAGING_OK, MeritzError, paginate)

CAT = load_catalog()
FID = "market_candles_days"


class _FakeClient:
    """호출 순서대로 미리 정한 응답을 돌려준다. 네트워크를 쓰지 않는다."""

    def __init__(self, pages):
        self.pages = list(pages)
        self.requests = []

    def call(self, api, params, **kw):
        self.requests.append(dict(params))
        return self.pages[min(len(self.requests) - 1, len(self.pages) - 1)]


def _page(rows, tr_cont=None, key=None, rsp_cd="0000"):
    body = {"rsp_cd": rsp_cd, "data": rows}
    if tr_cont is not None:
        body["tr_cont"] = tr_cont
    if key is not None:
        body["tr_cont_key"] = key
    return {"ok": True, "body": body}


EXPECTED_TR_CONT = {
    "market_candles_days", "market_candles_minutes", "market_index_candles_days",
    "market_trades_ticks", "market_trades_minutes",
    "market_investors_rankings_foreign", "market_investors_rankings_foreign_firms",
    "market_investors_rankings_institutions", "market_investors_rankings_period",
    "market_rankings_expected_price_change", "market_rankings_market_cap_weight",
    "market_rankings_near_high_low", "market_rankings_new_high_low",
    "market_rankings_orderbook_volume", "market_rankings_price_change",
    "market_rankings_trade_strength", "market_rankings_block_trade_count",
    "market_vi_stocks",
    "ovs_market_candles_days", "ovs_market_candles_minutes",
    "ovs_market_index_candles_minutes",
    "ovs_market_trades_ticks", "ovs_market_trades_minutes",
    "ovs_market_rankings_indicators", "ovs_market_rankings_near_high_low",
    "ovs_market_rankings_price_change", "ovs_market_rankings_trade_value",
    "ovs_market_rankings_volume", "ovs_market_rankings_volume_surge",
    "ovs_market_screener",
}
EXPECTED_RSP_CD = {"transactions", "orders_history", "ovs_orders_history",
                   "ref_ovs_exchanges", "holdings", "ovs_holdings"}

# 명세에 연속조회 칸을 선언했지만 다음 페이지가 이어지는 것이 확인되지 않아 목록에 넣지 않은 API.
# 카탈로그에 연속조회 칸을 선언한 API 가 새로 생기면 아래 검사가 실패한다 —
# 지원 목록이나 이 목록 중 한 곳에 넣어야 한다.
DECLARED_BUT_NOT_SUPPORTED = {
    "reserved_orders", "profit_loss", "profit_loss_symbols",
    "market_investors", "market_investors_detail",
    "ovs_reserved_orders", "ovs_orders_detail", "ovs_profit_loss", "fx_exchanges_history",
    "ovs_market_fx_prices", "ovs_market_commodities_prices",
}


def test_the_lists_match_the_expected_sets_exactly():
    """구현 목록을 그대로 믿지 않고, 따로 적어 둔 기대 목록과 통째로 비교한다."""
    assert set(PAGING_BY_TR_CONT) == EXPECTED_TR_CONT
    assert set(PAGING_BY_RSP_CD) == EXPECTED_RSP_CD
    assert not (PAGING_BY_RSP_CD & PAGING_BY_TR_CONT)
    assert PAGING_OK == PAGING_BY_RSP_CD | PAGING_BY_TR_CONT


def test_every_api_that_declares_continuation_is_accounted_for():
    declared = {a["key"] for a in CAT.data["apis"]
                if any(p["name"] == "tr_cont_key" for p in a.get("request", {}).get("params", []))}
    assert declared == set(PAGING_OK) | DECLARED_BUT_NOT_SUPPORTED
    assert not (set(PAGING_OK) & DECLARED_BUT_NOT_SUPPORTED)


@pytest.mark.parametrize("key", sorted(EXPECTED_TR_CONT))
def test_every_listed_api_declares_the_continuation_fields(key):
    """목록에 넣은 API 는 명세가 요청(쿼리)·응답 양쪽에 연속조회 칸을 선언해야 한다."""
    api = CAT.get(key)
    query = {p["name"] for p in api.params if p.get("location") == "query"}
    assert {"tr_cont", "tr_cont_key"} <= query, key
    body = {f["name"] for f in api.raw["response"]["body"] if f.get("depth", 0) == 0}
    assert {"tr_cont", "tr_cont_key"} <= body, key


def test_paginate_follows_tr_cont_while_the_success_code_stays_0000():
    client = _FakeClient([_page([{"n": 1}], "1", "K1   "),
                          _page([{"n": 2}], "1", "K2"),
                          _page([{"n": 3}], "0")])
    out = paginate(client, CAT.get(FID), {"shtn_iscd": "005930"})
    assert out["pages"] == 3 and [r["n"] for r in out["rows"]] == [1, 2, 3]
    assert out["truncated"] is False
    assert "tr_cont" not in client.requests[0]
    assert client.requests[1]["tr_cont"] == "1"
    assert client.requests[1]["tr_cont_key"] == "K1   ", "키의 공백을 자르면 안 됩니다"
    assert client.requests[2]["tr_cont_key"] == "K2"
    assert client.requests[2]["shtn_iscd"] == "005930", "조회 조건은 페이지마다 그대로 보냅니다"


def test_a_full_last_page_ends_with_an_empty_page():
    """마지막 페이지가 꽉 차면 서버가 키를 한 번 더 주고, 다음 호출이 0건과 tr_cont 0 으로 끝난다."""
    client = _FakeClient([_page([{"n": i} for i in range(40)], "1", "K1"),
                          _page([], "0")])
    out = paginate(client, CAT.get(FID), {})
    assert out["pages"] == 2 and len(out["rows"]) == 40 and out["truncated"] is False


def test_tr_cont_as_a_number_is_read_the_same_way():
    client = _FakeClient([_page([{"n": 1}], 1, "K1"), _page([{"n": 2}], 0)])
    out = paginate(client, CAT.get(FID), {})
    assert out["pages"] == 2 and len(out["rows"]) == 2


def test_missing_or_repeated_key_is_reported_as_truncated():
    client = _FakeClient([_page([{"n": 1}], "1")])
    out = paginate(client, CAT.get(FID), {})
    assert out["pages"] == 1 and out["truncated"] is True and out["note"]

    client = _FakeClient([_page([{"n": 1}], "1", "SAME")] * 5)
    out = paginate(client, CAT.get(FID), {})
    assert out["pages"] == 2 and out["truncated"] is True


def test_the_page_limit_applies():
    client = _FakeClient([_page([{"n": i}], "1", f"K{i}") for i in range(10)])
    out = paginate(client, CAT.get(FID), {}, max_pages=3)
    assert out["pages"] == 3 and out["truncated"] is True


def test_signals_are_not_mixed_between_the_two_families():
    # 시세 계열: rsp_cd 가 5762 여도 tr_cont 가 1 이 아니면 잇지 않는다.
    client = _FakeClient([_page([{"n": 1}], "0", "K1", rsp_cd=PAGE_MORE)])
    assert paginate(client, CAT.get(FID), {})["pages"] == 1
    # 계좌 계열: tr_cont 가 1 이어도 rsp_cd 가 5762 가 아니면 잇지 않는다.
    client = _FakeClient([_page([{"n": 1}], "1", "K1", rsp_cd="5766")])
    assert paginate(client, CAT.get("transactions"), {})["pages"] == 1
    # 계좌 계열은 종전대로 5762 로 잇는다.
    client = _FakeClient([_page([{"n": 1}], None, "K1", rsp_cd=PAGE_MORE),
                          _page([{"n": 2}], None, None, rsp_cd="5766")])
    assert paginate(client, CAT.get("transactions"), {})["pages"] == 2


@pytest.mark.parametrize("key", ["market_investors", "market_prices", "reserved_orders"])
def test_apis_outside_the_lists_are_refused_without_a_call(key):
    client = _FakeClient([_page([], "0")])
    with pytest.raises(MeritzError) as e:
        paginate(client, CAT.get(key), {})
    assert e.value.code == "PAGING_UNSUPPORTED"
    assert client.requests == []
