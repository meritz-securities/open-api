"""쉼표로 여러 값을 이어 넣는 칸은 명세 길이를 값 하나씩 적용한다.

관심종목 시세 조회(market_prices_multi)의 iscd 는 명세 길이가 12 이고, 여러 종목을
쉼표로 이어 최대 10개까지 넣는다. 전체 문자열에 길이를 걸면 "005930,000660"(13자)
같은 정상 입력이 보내기 전에 거부된다.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MERITZ_CATALOG", str(ROOT / "meritz/data" / "catalog.json"))
os.environ.setdefault("MERITZ_NO_ENV_FILE", "1")

from meritz.core.catalog import load_catalog  # noqa: E402
from meritz.core.client import ApiClient  # noqa: E402


def _multi():
    api = load_catalog().get("market_prices_multi")
    assert api is not None
    return api


def test_joined_codes_within_item_length_pass():
    api = _multi()
    ten = ",".join(["005930"] * 10)
    assert ApiClient._format_problems(api, {"mrkt_div_code": "J", "iscd": "005930,000660"}) == []
    assert ApiClient._format_problems(api, {"mrkt_div_code": "J", "iscd": ten}) == []
    assert ApiClient._format_problems(api, {"mrkt_div_code": "J,J", "iscd": "005930,000660"}) == []


def test_joined_item_over_length_is_reported():
    api = _multi()
    problems = ApiClient._format_problems(api, {"mrkt_div_code": "J", "iscd": "0059300000000,000660"})
    assert len(problems) == 1 and "iscd" in problems[0]
    problems = ApiClient._format_problems(api, {"mrkt_div_code": "JJJ", "iscd": "005930"})
    assert len(problems) == 1 and "mrkt_div_code" in problems[0]
