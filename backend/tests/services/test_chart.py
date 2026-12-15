from datetime import date, timedelta

import pytest

from app.core.cache import TtlCache
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle
from app.market.search import SymbolSearch
from app.services.chart import ChartService, guess_kind, warmup_start
from app.services.schemas import IndicatorRequest
from tests.market.fakes import FakeSource, stock

TODAY = date(2026, 12, 15)
CANDLE = Candle(t=date(2026, 12, 14), o=1, h=2, l=0.5, c=1.5, v=10)


class FakeCandles:
    name = "fake"

    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, date, date]] = []
        self.error = error

    async def daily(self, code: str, start: date, end: date) -> list[Candle]:
        self.calls.append((code, start, end))
        if self.error:
            raise self.error
        return [CANDLE]


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def service(candles: FakeCandles, clock: Clock | None = None) -> ChartService:
    search = SymbolSearch(
        [FakeSource([stock("005930.KS", "삼성전자"), stock("005935.KS", "삼성전자우")])]
    )
    cache = TtlCache[str, list[Candle]](ttl_seconds=3600, clock=clock or Clock())
    return ChartService(candles, search, cache, today=lambda: TODAY)


async def test_chart_has_symbol_and_candles() -> None:
    chart = await service(FakeCandles()).daily("005930.KS", date(2026, 1, 1), TODAY)

    assert chart.symbol.name == "삼성전자"
    assert (chart.interval, chart.adjusted, chart.source) == ("1d", True, "fake")
    assert chart.candles == [CANDLE]


@pytest.mark.parametrize(
    ("code", "kind"), [("CL=F", "future"), ("^GSPC", "index"), ("AAPL", "stock")]
)
async def test_unknown_symbol_falls_back_to_code(code: str, kind: str) -> None:
    symbol = await service(FakeCandles()).symbol(code)

    assert (symbol.code, symbol.name, symbol.market, symbol.kind) == (code, code, "", kind)
    assert guess_kind(code) == kind


async def test_live_range_is_cached_briefly_past_range_for_a_day() -> None:
    clock, candles = Clock(), FakeCandles()
    chart = service(candles, clock)

    await chart.daily("A", date(2026, 1, 1), TODAY)
    await chart.daily("A", date(2026, 1, 1), date(2026, 6, 30))
    clock.now = 61
    await chart.daily("A", date(2026, 1, 1), TODAY)  # 오늘 봉이 든 구간은 1분 뒤 다시 받는다
    await chart.daily("A", date(2026, 1, 1), date(2026, 6, 30))  # 지난 구간은 캐시

    assert len(candles.calls) == 3


async def test_not_found_is_not_cached() -> None:
    candles = FakeCandles(CandlesNotFoundError("X"))
    chart = service(candles)

    for _ in range(2):
        with pytest.raises(CandlesNotFoundError):
            await chart.daily("X", date(2026, 1, 1), TODAY)
    assert len(candles.calls) == 2


class SeriesCandles(FakeCandles):
    """평일만 하루 한 봉, 종가는 1, 2, 3, … 으로 오른다"""

    async def daily(self, code: str, start: date, end: date) -> list[Candle]:
        self.calls.append((code, start, end))
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        trading = [d for d in days if d.weekday() < 5]
        return [
            Candle(t=d, o=i + 1, h=i + 1, l=i + 1, c=i + 1, v=100) for i, d in enumerate(trading)
        ]


async def test_indicators_are_computed_with_warmup_and_cut_to_range() -> None:
    candles = SeriesCandles()
    request = IndicatorRequest(ma=(5,), rsi=14, macd=(12, 26, 9), volume_ma=20)
    chart = await service(candles).daily("A", date(2026, 12, 1), date(2026, 12, 14), request)

    _, fetched_from, _ = candles.calls[0]
    assert fetched_from == date(2026, 12, 1) - timedelta(days=int(250 * 1.5) + 10)
    assert chart.candles[0].t == date(2026, 12, 1)
    n = len(chart.candles)
    ma5 = chart.indicators.ma["5"]
    assert len(ma5) == n
    assert (
        ma5[0] == chart.candles[0].c - 2
    )  # 워밍업 덕분에 첫 봉부터 값이 있다(1씩 오르는 5일 평균 = 종가 - 2)
    assert chart.indicators.rsi is not None
    assert chart.indicators.rsi.values == [100.0] * n  # 오르기만 했다
    assert chart.indicators.macd is not None
    assert None not in chart.indicators.macd.histogram
    assert chart.indicators.volume_ma["20"] == [100.0] * n


async def test_no_indicators_no_warmup() -> None:
    candles = SeriesCandles()
    chart = await service(candles).daily("A", date(2026, 12, 1), date(2026, 12, 14))

    assert candles.calls[0][1] == date(2026, 12, 1)
    assert chart.indicators.ma == {}


def test_lookback_and_warmup_start() -> None:
    assert IndicatorRequest().empty
    assert IndicatorRequest(macd=(12, 26, 9)).lookback == 35
    assert warmup_start(date(2026, 12, 1), IndicatorRequest(ma=(5,))) == date(
        2026, 12, 1
    ) - timedelta(days=385)
    assert warmup_start(date(2026, 12, 1), IndicatorRequest()) == date(2026, 12, 1)
