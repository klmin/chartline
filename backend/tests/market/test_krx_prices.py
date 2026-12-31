"""응답은 공공데이터포털 문서의 항목 이름으로 만든 가짜다. 키가 없어 실제 응답과는 견주지 못했다."""

import logging
from datetime import date
from typing import Any

import httpx2
import pytest

from app.market.http import ProviderError
from app.market.krx_prices import URL, KrxPrices, to_stock

from .fakes import http_with


def item(**fields: Any) -> dict[str, Any]:
    return {
        "basDt": "20261230",
        "srtnCd": "005930",
        "isinCd": "KR7005930003",
        "itmsNm": "삼성전자",
        "mrktCtg": "KOSPI",
        "clpr": "100000",
        "vs": "-500",
        "fltRt": "-.5",
        "trqu": "12000000",
        "trPrc": "1200500000000",
        "lstgStCnt": "5919637922",
        "mrktTotAmt": "591963792200000",
        **fields,
    }


def payload(*items: Any, total: int | None = None) -> dict[str, Any]:
    return {
        "response": {
            "header": {"resultCode": "00"},
            "body": {
                "totalCount": len(items) if total is None else total,
                "items": {"item": list(items)} if items else "",
            },
        }
    }


def source(*responses: httpx2.Response, seen: list[httpx2.Request] | None = None) -> KrxPrices:
    left = list(responses)

    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        return left.pop(0) if len(left) > 1 else left[0]

    return KrxPrices(http_with(handler), "SECRET-KEY", today=lambda: date(2026, 12, 31))


def ok(*items: Any, total: int | None = None) -> httpx2.Response:
    return httpx2.Response(200, json=payload(*items, total=total))


def test_reads_text_numbers() -> None:
    stock = to_stock(item())
    assert stock is not None
    assert (stock.code, stock.name, stock.at) == ("005930.KS", "삼성전자", date(2026, 12, 30))
    assert (stock.price, stock.change_rate) == (100000, -0.005)
    assert (stock.volume, stock.turnover) == (12_000_000, 1_200_500_000_000)
    assert (stock.market_cap, stock.shares) == (591_963_792_200_000, 5_919_637_922)
    assert (stock.per, stock.pbr, stock.company) == (None, None, None)


@pytest.mark.parametrize(
    "fields",
    [{"mrktCtg": "KONEX"}, {"clpr": ""}, {"clpr": "0"}, {"basDt": "어제"}, {"srtnCd": None}],
)
def test_drops_unreadable_rows(fields: dict[str, Any]) -> None:
    assert to_stock(item(**fields)) is None


def test_missing_values_are_none() -> None:
    stock = to_stock(item(fltRt=None, lstgStCnt="", mrktTotAmt="NaN"))
    assert stock is not None
    assert (stock.change_rate, stock.shares, stock.market_cap) == (None, None, None)


async def test_goes_back_to_the_latest_day_with_data() -> None:
    seen: list[httpx2.Request] = []
    kosdaq = item(srtnCd="A247540", mrktCtg="KOSDAQ", itmsNm="에코프로비엠")
    stocks = await source(ok(), ok(item(), kosdaq), seen=seen).all()

    assert [stock.code for stock in stocks] == ["005930.KS", "247540.KQ"]
    assert [request.url.params["basDt"] for request in seen] == ["20261231", "20261230"]
    assert str(seen[0].url).startswith(URL)


@pytest.mark.parametrize(
    "response",
    [
        ok(item(), total=9999),  # 일부만 왔다
        ok(item(mrktCtg="KONEX")),
        ok(),  # 며칠을 거슬러도 없다
        httpx2.Response(200, json={"response": {"header": {"resultCode": "30"}, "body": {}}}),
        httpx2.Response(500),
    ],
)
async def test_failure_is_provider_error_without_key(
    response: httpx2.Response, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG), pytest.raises(ProviderError) as error:
        await source(response).all()
    assert "SECRET-KEY" not in caplog.text + str(error.value)
