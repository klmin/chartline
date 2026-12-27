from datetime import date, timedelta

import pytest

from app.core.cache import TtlCache
from app.market.fixed import FixedSymbolSource
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles
from app.market.search import SymbolSearch
from app.services.chart import EARLIEST, ChartService
from app.services.compare import CompareService, Comparison

START, END = date(2026, 12, 1), date(2026, 12, 15)


def bars(closes: dict[int, float]) -> list[Candle]:
    """12월 며칠 → 종가. 0 이하의 날은 11월로 넘어간다"""
    return [
        Candle(t=date(2026, 12, 1) + timedelta(days=d - 1), o=c, h=c, l=c, c=c, v=1)
        for d, c in closes.items()
    ]


class Histories:
    name = "fake"

    def __init__(self, histories: dict[str, list[Candle]], error: Exception | None = None) -> None:
        self.histories = histories
        self.error = error
        self.calls: list[tuple[str, date]] = []

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append((code, start))
        if self.error:
            raise self.error
        if code not in self.histories:
            raise CandlesNotFoundError(code)
        return DailyCandles(candles=self.histories[code])


def chart_service(source: Histories) -> ChartService:
    cache = TtlCache[str, DailyCandles](ttl_seconds=60)
    return ChartService(source, SymbolSearch([FixedSymbolSource()]), cache, today=lambda: END)


async def compare(source: Histories) -> Comparison:
    service = CompareService(chart_service(source))
    codes = [*source.histories, *(["NOPE"] if "A" in source.histories else [])]
    return await service.compare(codes, START, END)


def values(result: Comparison) -> dict[str, list[tuple[int, float]]]:
    return {i.symbol.code: [(p.t.day, p.v) for p in i.points] for i in result.items}


async def test_returns_start_at_first_day_everyone_has_bars() -> None:
    result = await compare(
        Histories(
            {
                "A": bars({0: 50, 1: 80, 2: 100, 4: 120, 7: 90, 8: 110}),  # 3일은 쉰다
                "B": bars({3: 10, 4: 9, 7: 12}),  # 3일에 상장
            }
        )
    )

    assert result.base_date == date(2026, 12, 3)
    assert values(result) == {
        "A": [(3, 0), (4, 0.2), (7, -0.1), (8, 0.1)],  # 3일은 2일 종가가 기준이다
        "B": [(3, 0), (4, -0.1), (7, 0.2)],
    }
    a, b = result.items
    assert (a.total_return, a.max_drawdown) == (0.1, 0.25)  # 120 → 90
    assert (b.total_return, b.max_drawdown) == (0.2, 0.1)
    assert result.unavailable == ["NOPE"]


async def test_symbols_that_cannot_be_compared_are_reported() -> None:
    result = await compare(
        Histories(
            {
                "LIVE": bars({5: 10, 8: 11}),
                "ENDED": bars({1: 10, 2: 11}),  # 기준일(5일) 앞에서 끝났다
                "OLD": bars({-9: 10}),  # 기간 앞에서 끝났다
                "NEGATIVE": bars({4: -37, 8: 20}),
            }
        )
    )
    assert result.base_date == date(2026, 12, 5)
    assert list(values(result)) == ["LIVE"]
    assert result.unavailable == ["ENDED", "OLD", "NEGATIVE"]


async def test_nothing_to_compare() -> None:
    result = await compare(Histories({"OLD": bars({-9: 10})}))
    assert (result.base_date, result.items, result.unavailable) == (None, [], ["OLD"])


async def test_ranges_and_full_chart_share_one_fetch() -> None:
    source = Histories({"X": bars({1: 10, 2: 11})})
    charts = chart_service(source)
    await charts.daily("X", date(1970, 1, 1), END)
    for start in (START, date(2026, 12, 2)):
        await CompareService(charts).compare(["X"], start, END)
    assert source.calls == [("X", EARLIEST)]


async def test_provider_failure_is_not_hidden() -> None:
    with pytest.raises(ProviderError):
        await compare(Histories({"X": []}, ProviderError("down")))
