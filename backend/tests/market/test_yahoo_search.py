import httpx2

from app.core.cache import TtlCache
from app.market.schemas import Symbol
from app.market.yahoo_search import YahooSearchSource

from .fakes import http_with

PAYLOAD = {
    "quotes": [
        {"symbol": "AAPL", "longname": "Apple Inc.", "quoteType": "EQUITY", "exchDisp": "NASDAQ"},
        {"symbol": "QQQ", "shortname": "Invesco QQQ Trust", "quoteType": "ETF", "exchange": "NGM"},
        {"symbol": "AAPL240119C00100000", "shortname": "AAPL Option", "quoteType": "OPTION"},
        {"symbol": "NONAME", "quoteType": "EQUITY"},
    ]
}


async def test_maps_supported_kinds_and_caches() -> None:
    calls: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(200, json=PAYLOAD)

    yahoo = YahooSearchSource(http_with(handler), TtlCache[str, list[Symbol]](ttl_seconds=60))

    result = await yahoo.search("apple", 10)
    await yahoo.search(" APPLE ", 1)

    assert result == [
        Symbol(code="AAPL", name="Apple Inc.", market="NASDAQ", kind="stock"),
        Symbol(code="QQQ", name="Invesco QQQ Trust", market="NGM", kind="etf"),
    ]
    assert len(calls) == 1


async def test_failure_returns_empty_and_is_not_cached() -> None:
    calls: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(503) if len(calls) <= 3 else httpx2.Response(200, json=PAYLOAD)

    yahoo = YahooSearchSource(http_with(handler), TtlCache[str, list[Symbol]](ttl_seconds=60))

    assert await yahoo.search("apple", 10) == []
    assert len(await yahoo.search("apple", 10)) == 2
