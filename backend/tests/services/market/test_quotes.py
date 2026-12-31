import asyncio
from collections.abc import Sequence

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.schemas import Quote
from app.market.yahoo_quotes import YahooQuotes
from app.services.market.quotes import QuoteService, SymbolQuotes

from .test_overview import quote


class Source:
    """down 에 든 종목이 있는 묶음은 실패하고, gone 은 응답에서 빠진다"""

    name = "fake"
    max_codes = 20

    def __init__(self, *, down: set[str] | None = None, gone: set[str] | None = None) -> None:
        self.down, self.gone = down or set(), gone or set()
        self.calls: list[tuple[str, ...]] = []

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        self.calls.append(tuple(codes))
        await asyncio.sleep(0)
        if self.down & set(codes):
            raise ProviderError("fake: down")
        return {c: quote(c) for c in codes if c not in self.gone}


def service(source: Source, now: list[float] | None = None) -> QuoteService:
    clock = now or [0.0]
    return QuoteService(source, TtlCache(ttl_seconds=60, clock=lambda: clock[0]))


def names(count: int) -> list[str]:
    return [f"S{i}" for i in range(count)]


async def received(quotes: QuoteService, codes: Sequence[str]) -> list[str]:
    items = (await quotes.quotes(codes)).items
    assert [i.code for i in items] == list(codes)  # 요청한 순서로 하나씩
    return [i.code for i in items if i.quote]


@pytest.mark.parametrize(("count", "sizes"), [(1, [1]), (20, [20]), (21, [20, 1]), (40, [20, 20])])
async def test_splits_by_source_limit(count: int, sizes: list[int]) -> None:
    source = Source()
    assert await received(service(source), names(count)) == names(count)
    assert [len(c) for c in source.calls] == sizes


async def test_failed_batch_is_null_and_retried_next_time() -> None:
    source = Source(down={"S25"})
    quotes = service(source)
    assert await received(quotes, names(30)) == names(20)

    source.down, source.calls = set(), []
    assert await received(quotes, names(30)) == names(30)
    assert source.calls == [tuple(names(30)[20:])]  # 받은 묶음은 다시 부르지 않는다


async def test_all_failed_is_an_error() -> None:
    source = Source(down={"S0", "S20"})
    with pytest.raises(ProviderError):
        await service(source).quotes(names(30))


async def test_failure_with_cached_quote_still_answers() -> None:
    source = Source()
    quotes = service(source)
    await quotes.quotes(["A"])
    source.down = {"B"}
    assert await received(quotes, ["A", "B"]) == ["A"]


async def test_unknown_codes_are_cached_as_missing() -> None:
    """없는 종목만 남아도 장애가 아니고, 60초 동안 다시 묻지 않는다"""
    source, now = Source(gone={"NOPE"}), [0.0]
    quotes = service(source, now)
    assert await received(quotes, ["NOPE"]) == []
    now[0] = 59.0
    assert await received(quotes, ["NOPE", "A"]) == ["A"]
    assert source.calls == [("NOPE",), ("A",)]
    now[0] = 60.0
    await quotes.quotes(["NOPE", "A"])
    assert source.calls[2:] == [("NOPE",)]  # 종목마다 만료가 따로다


async def test_unknown_and_failed_only_is_an_error() -> None:
    source = Source(gone=set(names(20)), down={"S20"})
    with pytest.raises(ProviderError):
        await service(source).quotes(names(21))


async def test_concurrent_requests_fetch_each_code_once() -> None:
    source = Source()
    quotes = service(source)
    await asyncio.gather(*(quotes.quotes(["A", "B"]) for _ in range(5)), quotes.quotes(["B", "C"]))
    assert source.calls == [("A", "B"), ("C",)]


async def test_cached_quote_survives_a_slow_fetch() -> None:
    """나머지를 받는 동안 만료돼도 처음에 읽은 값을 쓴다"""
    now = [0.0]

    class Slow(Source):
        async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
            now[0] += 59
            return await super().quotes(codes)

    quotes = service(Slow(), now)
    await quotes.quotes(["A"])
    now[0] += 1
    assert await received(quotes, ["A", "B"]) == ["A", "B"]


async def test_waiting_requests_share_the_failure() -> None:
    """장애 때 기다린 요청이 차례로 다시 부르지 않는다. 끝난 뒤에 온 요청은 다시 부른다"""
    source = Source(down={"A"})
    quotes = service(source)
    results = await asyncio.gather(
        *(quotes.quotes(["A"]) for _ in range(5)), quotes.quotes(["A", "B"]), return_exceptions=True
    )
    assert all(isinstance(r, ProviderError) for r in results[:5])
    last = results[5]
    assert isinstance(last, SymbolQuotes)
    assert [i.code for i in last.items if i.quote] == ["B"]
    assert source.calls == [("A",), ("B",)]

    source.down = set()
    assert await received(quotes, ["A"]) == ["A"]


async def test_unit_and_unknown_change() -> None:
    class NoChange(Source):
        async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
            return {c: quote(c, rate=None) for c in codes}

    items = (await service(NoChange()).quotes(["^TNX", "AAPL"])).items
    assert [i.unit for i in items] == ["percent", "price"]
    assert [i.quote and (i.quote.price, i.quote.change_rate) for i in items] == [(110.0, None)] * 2


@pytest.mark.live
async def test_live_more_than_one_batch() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    domestic = [
        "005930",
        "000660",
        "373220",
        "207940",
        "005380",
        "000270",
        "068270",
        "105560",
        "055550",
        "035420",
    ]
    foreign = [
        "AAPL",
        "MSFT",
        "NVDA",
        "AMZN",
        "GOOGL",
        "META",
        "TSLA",
        "BRK-B",
        "QQQ",
        "SPY",
        "CL=F",
    ]
    codes = [f"{c}.KS" for c in domestic] + foreign
    source = YahooQuotes(timeout_seconds=10)
    result = await QuoteService(source, TtlCache(ttl_seconds=60)).quotes(codes)
    source.close()
    assert len(codes) == 21
    assert [i.code for i in result.items if i.quote] == codes
