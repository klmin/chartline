import random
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


async def test_yesterday_end_is_cached_briefly() -> None:
    # 서버가 KST 자정을 넘겨도 미국 장은 아직 "어제"다 → 어제로 끝나는 구간도 미완성 봉일 수 있다
    clock, candles = Clock(), FakeCandles()
    chart = service(candles, clock)

    await chart.daily("A", date(2026, 1, 1), TODAY - timedelta(days=1))
    clock.now = 61
    await chart.daily("A", date(2026, 1, 1), TODAY - timedelta(days=1))

    assert len(candles.calls) == 2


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
    assert fetched_from == date(2026, 12, 1) - timedelta(
        days=int(250 * 1.6) + 10
    )  # 워밍업 196봉(RSI14) < 하한 250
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
    assert IndicatorRequest(ma=(200,), ema=(50,)).warmup_bars == 357  # 14·51/2
    assert IndicatorRequest(ma=(300,), rsi=14).warmup_bars == 300
    assert IndicatorRequest(rsi=100).warmup_bars == 1400
    assert IndicatorRequest(macd=(12, 26, 9), bb=(20, 2)).warmup_bars == 189  # 14·27/2
    assert warmup_start(date(2026, 12, 1), IndicatorRequest(ma=(5,))) == date(
        2026, 12, 1
    ) - timedelta(days=410)
    assert warmup_start(date(2026, 12, 1), IndicatorRequest()) == date(2026, 12, 1)


class WalkCandles(FakeCandles):
    """고정 달력(주말과 휴장일 제외) 위의 랜덤워크. 휴장은 KRX 보다 많게(달마다 2일) 둔다"""

    FIRST = date(2010, 1, 4)

    def __init__(self) -> None:
        super().__init__()
        rng, price, self.bars = random.Random(20261215), 70.0, []
        day = self.FIRST
        while day <= TODAY:
            if day.weekday() < 5 and day.day not in (1, 15):
                price = max(1.0, price + rng.gauss(0, 1))
                self.bars.append(
                    Candle(t=day, o=price, h=price + 1, l=price - 1, c=price, v=1000 + rng.random())
                )
            day += timedelta(days=1)

    async def daily(self, code: str, start: date, end: date) -> list[Candle]:
        self.calls.append((code, start, end))
        return [b for b in self.bars if start <= b.t <= end]


LONG = IndicatorRequest(
    ma=(250,), ema=(12, 100), bb=(20, 2.0), rsi=100, macd=(50, 100, 9), volume_ma=20
)


async def test_warmup_gives_same_values_as_full_history() -> None:
    """요청 시작일만 다르게 해도 같은 날짜의 지표 값이 같다(기준 도구는 전체 이력으로 계산한다)"""
    start = date(2026, 6, 1)
    short = await service(WalkCandles()).daily("A", start, TODAY, LONG)
    full = await service(WalkCandles()).daily("A", WalkCandles.FIRST, TODAY, LONG)
    n = len(short.candles)
    tail = slice(len(full.candles) - n, None)

    assert [c.t for c in full.candles[tail]] == [c.t for c in short.candles]
    pairs = [
        (short.indicators.ma["250"], full.indicators.ma["250"]),
        (short.indicators.ema["100"], full.indicators.ema["100"]),
        (short.indicators.rsi.values, full.indicators.rsi.values),  # type: ignore[union-attr]
        (short.indicators.macd.macd, full.indicators.macd.macd),  # type: ignore[union-attr]
        (short.indicators.macd.signal_line, full.indicators.macd.signal_line),  # type: ignore[union-attr]
        (short.indicators.bb.upper, full.indicators.bb.upper),  # type: ignore[union-attr]
    ]
    for got, want in pairs:
        assert None not in got
        assert got == pytest.approx(want[tail], abs=1e-4)


async def test_warmup_covers_holidays() -> None:
    """휴장이 많아도 요청 시작일 앞에 워밍업 봉 수 이상을 받는다"""
    candles = WalkCandles()
    start = date(2026, 6, 1)
    await service(candles).daily("A", start, TODAY, LONG)

    _, fetched_from, _ = candles.calls[0]
    before = [b for b in candles.bars if fetched_from <= b.t < start]
    assert len(before) >= LONG.warmup_bars == 1400


async def test_empty_result_is_not_cached() -> None:
    """yfinance 는 빈 기간과 제공처 오류 응답을 같은 예외로 준다 — 빈 결과를 하루 동안 고정하지 않는다"""

    class Empty(FakeCandles):
        async def daily(self, code: str, start: date, end: date) -> list[Candle]:
            self.calls.append((code, start, end))
            return []

    candles = Empty()
    chart = service(candles)
    for _ in range(2):
        assert (await chart.daily("A", date(2026, 1, 1), date(2026, 1, 2))).candles == []
    assert len(candles.calls) == 2


async def test_empty_candles_with_all_indicators() -> None:
    """상장 전 기간처럼 워밍업까지 봉이 없어도 500 이 아니라 빈 차트다"""

    class Empty(FakeCandles):
        async def daily(self, code: str, start: date, end: date) -> list[Candle]:
            return []

    request = IndicatorRequest(
        ma=(5,), ema=(20,), bb=(20, 2.0), rsi=14, macd=(12, 26, 9), volume_ma=20
    )
    chart = await service(Empty()).daily("A", date(2026, 1, 1), date(2026, 1, 2), request)
    assert chart.candles == []
