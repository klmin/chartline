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
