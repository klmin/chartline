import asyncio
import math
import threading
from datetime import UTC, datetime
from typing import Any

import pytest

from app.market.http import ProviderError
from app.market.yahoo_session import YahooResponseError
from app.market.yahoo_stocks import SIZE, YahooStocks, query, short_name, to_stock, to_stocks

from .fakes import NO_WAIT


def row(symbol: str = "NVDA", **fields: Any) -> dict[str, Any]:
    """2026-12-31 실제 응답에서 쓰는 값만"""
    return {
        "symbol": symbol,
        "quoteType": "EQUITY",
        "currency": "USD",
        "financialCurrency": "USD",
        "longName": "NVIDIA Corporation",
        "shortName": "NVIDIA Corporation",
        "regularMarketPrice": 134.5072,
        "regularMarketDayHigh": 137.0,
        "regularMarketDayLow": 134.0,
        "regularMarketVolume": 61690410,
        "regularMarketChangePercent": -1.58,
        "regularMarketTime": 1798738258,
        "marketCap": 3228172800000,
        "sharesOutstanding": 24000000000,
        "trailingPE": 14.447604,
        "priceToBook": 12.137448,
        **fields,
    }


def body(*rows: Any) -> dict[str, Any]:
    return {"finance": {"result": [{"total": len(rows), "quotes": list(rows)}], "error": None}}


def quote_body(*rows: Any) -> dict[str, Any]:
    return {"quoteResponse": {"result": list(rows), "error": None}}


def test_reads_row() -> None:
    stock = to_stock(row())
    assert stock is not None
    assert (stock.code, stock.name, stock.price) == ("NVDA", "NVIDIA", 134.5072)
    assert stock.change_rate == pytest.approx(-0.0158)
    assert stock.turnover == pytest.approx((134.5072 + 137 + 134) / 3 * 61690410)
    assert (stock.market_cap, stock.shares) == (3228172800000, 24000000000)
    assert (stock.per, stock.pbr) == (14.447604, 12.137448)
    assert stock.at == datetime(2026, 12, 31, 17, 30, 58, tzinfo=UTC)


@pytest.mark.parametrize(
    "fields",
    [
        {"quoteType": "ETF"},
        {"currency": None},
        {"regularMarketPrice": None},
        {"regularMarketPrice": math.nan},
        {"regularMarketTime": None},
        {"symbol": None},
    ],
)
def test_drops_other_kinds_and_unreadable_rows(fields: dict[str, Any]) -> None:
    assert to_stock(row(**fields)) is None


@pytest.mark.parametrize(
    "fields",
    [
        {"priceToBook": -492.28},  # 자본잠식(DELL)
        {"priceToBook": 0.0010918154},  # A 주의 순자산으로 나눴다(BRK-B)
        {"priceToBook": 64.95, "financialCurrency": "TWD"},  # 순자산의 통화가 다르다(TSM)
        {"priceToBook": None},
    ],
)
def test_untrusted_pbr_is_none(fields: dict[str, Any]) -> None:
    stock = to_stock(row(**fields))
    assert stock is not None
    assert (stock.pbr, stock.per) == (None, 14.447604)


def test_missing_values_are_none() -> None:
    stock = to_stock(row(marketCap=None, trailingPE=None, regularMarketChangePercent=None))
    assert stock is not None
    assert (stock.market_cap, stock.per, stock.change_rate) == (None, None, None)


@pytest.mark.parametrize("bad", [None, {}, {"finance": {"result": []}}, body(), body("x")])
def test_empty_or_unknown_shape_is_an_error(bad: Any) -> None:
    with pytest.raises(YahooResponseError):
        to_stocks(bad)


def test_list_leaves_out_rows_without_market_cap() -> None:
    fund = row("ANTD", longName="Direxion Daily Anthropic Bear 2X ETF", marketCap=None)
    assert [stock.code for stock in to_stocks(body(fund, row()))] == ["NVDA"]


def test_query_limits_price_band() -> None:
    conditions = query("dayvolume", 20, 100)["query"]["operands"]
    prices = [c for c in conditions if "intradayprice" in c["operands"]]
    assert prices == [
        {"operator": "GTE", "operands": ["intradayprice", 20]},
        {"operator": "LT", "operands": ["intradayprice", 100]},
    ]


class Yahoo:
    def __init__(self) -> None:
        self.screens: list[dict[str, Any]] = []
        self.quotes: list[str] = []
        self.failing: float | None = None  # 이 가격부터의 요청이 실패한다

    def screen(self, query: dict[str, Any], timeout: float) -> Any:
        self.screens.append(query)
        low = next(c["operands"][1] for c in query["query"]["operands"] if c["operator"] == "GTE")
        if low == self.failing:
            raise YahooResponseError("HTTP 500")
        return body(row(f"P{low}", regularMarketPrice=low), row("SAME"))

    def quote(self, code: str, timeout: float) -> Any:
        self.quotes.append(code)
        return quote_body(row(code)) if code != "NONE" else quote_body()

    def source(self) -> YahooStocks:
        return YahooStocks(timeout_seconds=1, retry=NO_WAIT, screen=self.screen, quote=self.quote)


async def test_slow_stocks_do_not_hold_the_ranking() -> None:
    release = threading.Event()

    def slow_quote(code: str, timeout: float) -> Any:
        release.wait(5)
        return {}

    source = YahooStocks(
        timeout_seconds=1, retry=NO_WAIT, screen=lambda *_: body(row()), quote=slow_quote
    )
    asking = [asyncio.create_task(source.stock(code)) for code in ("A", "B", "C")]
    await asyncio.sleep(0.05)
    assert await asyncio.wait_for(source.largest(), 0.5)
    release.set()
    await asyncio.gather(*asking, return_exceptions=True)
    source.close()


async def test_busiest_merges_price_bands() -> None:
    yahoo = Yahoo()
    stocks = await yahoo.source().busiest()

    assert sorted(stock.code for stock in stocks) == ["P1", "P100", "P20", "P400", "SAME"]
    assert {(q["sortField"], q["sortType"], q["size"]) for q in yahoo.screens} == {
        ("dayvolume", "DESC", SIZE)
    }
    assert len(yahoo.screens) == 4


async def test_one_failed_band_fails_the_list() -> None:
    yahoo = Yahoo()
    yahoo.failing = 100
    with pytest.raises(ProviderError):
        await yahoo.source().busiest()


async def test_largest_is_one_request() -> None:
    yahoo = Yahoo()
    await yahoo.source().largest()
    assert [q["sortField"] for q in yahoo.screens] == ["intradaymarketcap"]


async def test_one_stock() -> None:
    yahoo = Yahoo()
    found = await yahoo.source().stock("BRK-B")
    assert found is not None
    assert found.code == "BRK-B"
    assert await yahoo.source().stock("NONE") is None


@pytest.mark.live
async def test_live_stocks() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    source = YahooStocks(timeout_seconds=10)
    try:
        largest, apple = await source.largest(), await source.stock("AAPL")
        assert len(largest) > 200
        assert apple is not None
        assert apple.market_cap
        assert apple.per
        assert apple.shares
    finally:
        source.close()


@pytest.mark.parametrize(
    ("company", "name"),
    [
        ("Anthropic, PBC Class A Common Stock", "Anthropic"),
        ("Marvell Technology, Inc.", "Marvell Technology"),
        ("Nebius Group N.V.", "Nebius Group"),
        ("Seagate Technology Holdings plc", "Seagate Technology Holdings"),
        ("Freeport-McMoRan Inc.", "Freeport-McMoRan"),
        ("Costco", "Costco"),  # 낱말 끝의 co 는 떼지 않는다
        ("Levi Strauss & Co.", "Levi Strauss & Co."),
        ("News Corporation", "News Corporation"),
        ("Inc.", "Inc."),
    ],
)
def test_short_name(company: str, name: str) -> None:
    assert short_name(company) == name
