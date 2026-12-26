import asyncio

from app.market.schemas import Symbol
from app.market.search import SymbolSearch

from .fakes import FakeSource, stock


async def test_merges_in_source_order_and_dedupes_by_code() -> None:
    first = FakeSource([stock("005930.KS", "삼성전자")])
    second = FakeSource(
        [stock("005930.KS", "Samsung Electronics"), stock("005935.KS", "삼성전자우")]
    )

    result = await SymbolSearch([first, second]).search("005", 10)

    assert [(s.code, s.name) for s in result] == [
        ("005930.KS", "삼성전자"),
        ("005935.KS", "삼성전자우"),
    ]


async def test_failing_source_does_not_hide_others() -> None:
    broken = FakeSource([], error=RuntimeError("boom"))
    ok = FakeSource([stock("005930.KS", "삼성전자")])

    assert [s.code for s in await SymbolSearch([broken, ok]).search("삼성", 10)] == ["005930.KS"]


async def test_applies_limit_after_merge() -> None:
    a = FakeSource([stock("A1", "가1"), stock("A2", "가2")])
    b = FakeSource([stock("B1", "가3")])

    assert len(await SymbolSearch([a, b]).search("가", 2)) == 2


async def test_exact_code_comes_first_and_survives_limit() -> None:
    popular = FakeSource([stock("AAPL", "애플"), stock("AMZN", "아마존")])
    yahoo = FakeSource([stock("AA", "Alcoa"), stock("A", "Agilent")])

    result = await SymbolSearch([popular, yahoo]).search("a", 2)

    assert [s.code for s in result] == ["A", "AAPL"]


class SlowSource(FakeSource):
    async def search(self, query: str, limit: int) -> list[Symbol]:
        await asyncio.sleep(10)
        return []


async def test_slow_source_is_dropped_after_timeout() -> None:
    fast = FakeSource([stock("CL=F", "WTI 원유")])
    search = SymbolSearch([SlowSource([]), fast], source_timeout_seconds=0.05)

    assert [s.code for s in await asyncio.wait_for(search.search("WTI", 10), 1)] == ["CL=F"]
