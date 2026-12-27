import asyncio
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.schemas import Symbol
from app.market.search import SymbolSearch
from app.market.yahoo_search import YahooSearchSource, fetch_search
from app.market.yahoo_session import YahooResponseError

from .fakes import NO_WAIT

PAYLOAD = {
    "quotes": [
        {"symbol": "AAPL", "longname": "Apple Inc.", "quoteType": "EQUITY", "exchDisp": "NASDAQ"},
        {"symbol": "QQQ", "shortname": "Invesco QQQ Trust", "quoteType": "ETF", "exchange": "NGM"},
        {"symbol": "AAPL240119C00100000", "shortname": "AAPL Option", "quoteType": "OPTION"},
        {"symbol": "NONAME", "quoteType": "EQUITY"},
        {
            "symbol": "APE-USD",
            "shortname": "ApeCoin USD",
            "quoteType": "CRYPTOCURRENCY",
            "exchDisp": "CCC",
        },
        {"symbol": "APE-INR", "shortname": "ApeCoin INR", "quoteType": "CRYPTOCURRENCY"},
    ]
}


class Yahoo:
    """answers 를 차례로 돌려준다. 예외면 던지고, 마지막 것은 되풀이한다"""

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.queries: list[str] = []

    def __call__(self, query: str, timeout: float) -> Any:
        self.queries.append(query)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def source(yahoo: Yahoo) -> YahooSearchSource:
    return YahooSearchSource(
        TtlCache(ttl_seconds=60), timeout_seconds=1, retry=NO_WAIT, fetch=yahoo
    )


async def test_maps_supported_kinds_and_caches() -> None:
    yahoo = Yahoo(PAYLOAD)
    search = source(yahoo)

    result = await search.search("apple", 10)
    assert len(await search.search(" APPLE ", 1)) == 1

    assert result == [
        Symbol(code="AAPL", name="Apple Inc.", market="NASDAQ", kind="stock"),
        Symbol(code="QQQ", name="Invesco QQQ Trust", market="NGM", kind="etf"),
        Symbol(code="APE-USD", name="ApeCoin USD", market="CCC", kind="crypto"),
    ]
    assert yahoo.queries == ["apple"]


@pytest.mark.parametrize("broken", [YahooResponseError("HTTP 503"), {"quotes": ["x"]}])
async def test_failure_returns_empty_and_is_not_cached(broken: Any) -> None:
    yahoo = Yahoo(*[broken] * NO_WAIT.attempts, PAYLOAD)
    search = source(yahoo)

    assert await search.search("apple", 10) == []
    assert len(yahoo.queries) == NO_WAIT.attempts
    assert len(await search.search("apple", 10)) == 3


async def test_retries_once_failed_call() -> None:
    assert (
        len(await source(Yahoo(YahooResponseError("HTTP 503"), PAYLOAD)).search("apple", 10)) == 3
    )


async def test_permanent_error_is_not_retried() -> None:
    yahoo = Yahoo(ProviderError("yahoo: HTTP 404"))
    assert await source(yahoo).search("apple", 10) == []
    assert len(yahoo.queries) == 1


async def test_hanging_yahoo_does_not_hold_the_search() -> None:
    """시한 뒤 빈 결과로 답하고, 차례를 기다리던 호출은 야후로 나가지 않는다"""
    release, queries = threading.Event(), []

    def hang(query: str, timeout: float) -> Any:
        queries.append(query)
        release.wait(5)
        return PAYLOAD

    yahoo = YahooSearchSource(
        TtlCache(ttl_seconds=60), timeout_seconds=5, max_concurrency=1, fetch=hang
    )
    search = SymbolSearch([yahoo], source_timeout_seconds=0.05)
    try:
        assert await search.search("a", 10) == []
        assert await search.search("b", 10) == []
        release.set()
        await asyncio.sleep(0.05)
        assert queries == ["a"]
    finally:
        release.set()
        yahoo.close()


async def test_does_not_ask_yahoo_in_hangul_only() -> None:
    """야후가 400 으로 거절한다. 섞어 쓴 검색어는 받아 준다(2026-12-25 실제 응답)"""
    yahoo = Yahoo(PAYLOAD)
    search = source(yahoo)
    assert await search.search("삼성전자", 10) == []
    assert await search.search("애플 apple", 10)
    assert await search.search("005930", 10)
    assert yahoo.queries == ["애플 apple", "005930"]


def test_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    status, text, seen = 200, "", []

    class Session:
        def get(self, url: str, **kwargs: Any) -> Any:
            seen.append((url, kwargs))
            return SimpleNamespace(status_code=status, text=text, json=lambda: PAYLOAD)

    yf = SimpleNamespace(_session=Session())
    monkeypatch.setattr("app.market.yahoo_session.YfData", lambda: yf)
    assert fetch_search("apple", 3.0) == PAYLOAD
    params = {"q": "apple", "quotesCount": 20, "newsCount": 0, "listsCount": 0}
    url = "https://query2.finance.yahoo.com/v1/finance/search"
    assert seen == [(url, {"params": params, "timeout": 3.0})]

    status, text = 400, '{"finance":{"error":{"description":"Invalid Search Query"}}}'
    assert fetch_search("é", 3.0) == {"quotes": []}  # 장애가 아니라 결과 없음이다
    text = '{"finance":{"error":{"description":"Missing required query parameter=q"}}}'
    with pytest.raises(ProviderError, match="400"):
        fetch_search("apple", 3.0)
    for status in (429, 503):
        with pytest.raises(YahooResponseError, match=str(status)):
            fetch_search("apple", 3.0)


@pytest.mark.live
async def test_live_search() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    yahoo = YahooSearchSource(TtlCache(ttl_seconds=60), timeout_seconds=10)
    try:
        assert "AAPL" in [s.code for s in await yahoo.search("apple", 20)]
        assert [s.code for s in await yahoo.search("005930.KS", 20)] == ["005930.KS"]
    finally:
        yahoo.close()
