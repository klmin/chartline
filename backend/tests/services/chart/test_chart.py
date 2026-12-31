import asyncio
import random
from datetime import UTC, date, datetime, timedelta

import pytest

from app.analysis import formulas
from app.core.cache import TtlCache
from app.market.fixed import FixedSymbolSource
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles, Dividend, Symbol, SymbolKind
from app.market.search import SymbolSearch
from app.services.chart.bars import Interval
from app.services.chart.chart import (
    ChartService,
    guess_kind,
    to_turnover,
    to_year_range,
    warmup_start,
)
from app.services.chart.schemas import IndicatorRequest, LineRequest, Turnover, YearRange
from tests.analysis import reference as ref
from tests.market.fakes import FakeSource, stock

TODAY = date(2026, 12, 15)
INTERVALS: tuple[Interval, ...] = ("1d", "1mo", "1y")
NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)  # 서울 12-15 12:00, 뉴욕 12-14 22:00
CANDLE = Candle(t=date(2026, 12, 14), o=1, h=2, l=0.5, c=1.5, v=10)


class FakeCandles:
    name = "fake"

    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, date, date]] = []
        self.error = error
        self.missing: list[date] = []
        self.candles = [CANDLE]
        self.amounts: list[float | None] = []

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append((code, start, end))
        if self.error:
            raise self.error
        return DailyCandles(candles=self.candles, missing=self.missing, amounts=self.amounts)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def service(candles: FakeCandles, clock: Clock | None = None) -> ChartService:
    search = SymbolSearch(
        [FakeSource([stock("005930.KS", "삼성전자"), stock("005935.KS", "삼성전자우")])]
    )
    cache = TtlCache[str, DailyCandles](ttl_seconds=3600, clock=clock or Clock())
    return ChartService(candles, search, cache, today=lambda: TODAY, now=lambda: NOW)


async def test_chart_has_symbol_and_candles() -> None:
    chart = await service(FakeCandles()).daily("005930.KS", date(2026, 1, 1), TODAY)

    assert chart.symbol.name == "삼성전자"
    assert (chart.interval, chart.adjusted, chart.source) == ("1d", True, "fake")
    assert chart.candles == [CANDLE]


async def test_turnover_is_cut_with_candles() -> None:
    candles = FakeCandles()
    candles.candles = [CANDLE.model_copy(update={"t": date(2026, 12, d)}) for d in (10, 11, 14)]
    candles.amounts = [1.0, 2.004, None]

    chart = await service(candles).daily("005930.KS", date(2026, 12, 11), TODAY)

    assert [c.t.day for c in chart.candles] == [11, 14]
    assert chart.turnover == Turnover(currency="KRW", values=[2.0, None])


@pytest.mark.parametrize(
    ("code", "kind", "currency"),
    [
        ("005930.KS", "stock", "KRW"),
        ("247540.KQ", "stock", "KRW"),
        ("BRK-B", "stock", "USD"),
        ("SPY", "etf", "USD"),
        ("7203.T", "stock", None),  # 통화를 모른다
        ("^GSPC", "index", None),
        ("GC=F", "future", None),
        ("KRW=X", "currency", None),
        ("BTC-USD", "crypto", "USD"),
        ("BTC-KRW", "crypto", "KRW"),
        ("BTC-EUR", "crypto", None),
    ],
)
def test_turnover_currency(code: str, kind: SymbolKind, currency: str | None) -> None:
    turnover = to_turnover(Symbol(code=code, name="", market="", kind=kind), [1.0])
    assert (turnover and turnover.currency) == currency


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("005930.KS", [date(2026, 12, 1), date(2026, 12, 14)]),
        ("AAPL", [date(2026, 12, 1)]),  # 뉴욕은 아직 12-14 다
    ],
)
async def test_missing_is_cut_to_range_and_before_exchange_today(
    code: str, expected: list[date]
) -> None:
    """워밍업으로 더 받은 기간과 아직 열리지 않았을 수 있는 오늘은 빼고 알린다"""
    candles = FakeCandles()
    candles.missing = [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 14), TODAY]

    chart = await service(candles).daily(code, date(2026, 12, 1), TODAY, IndicatorRequest(ma=(5,)))

    assert chart.missing == expected


async def test_missing_survives_cache() -> None:
    candles = FakeCandles()
    candles.missing = [date(2026, 12, 11)]
    chart = service(candles)

    results = [await chart.daily("AAPL", date(2026, 12, 1), TODAY) for _ in range(2)]

    assert [r.missing for r in results] == [[date(2026, 12, 11)]] * 2
    assert len(candles.calls) == 1


async def test_fixed_symbol_names_chart() -> None:
    chart = ChartService(FakeCandles(), SymbolSearch([FixedSymbolSource()]), TtlCache(60))

    symbol = await chart.symbol("KRW=X")

    assert (symbol.name, symbol.kind) == ("원/달러", "currency")


async def test_missing_only_range_is_reported() -> None:
    class OnlyMissing(FakeCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            return DailyCandles(missing=[date(2026, 12, 11)])

    chart = await service(OnlyMissing()).daily("AAPL", date(2026, 12, 11), TODAY)

    assert (chart.candles, chart.missing) == ([], [date(2026, 12, 11)])


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("CL=F", "future"),
        ("EURUSD=X", "currency"),
        ("^GSPC", "index"),
        ("AAPL", "stock"),
        ("BTC-USD", "crypto"),
        ("BRK-B", "stock"),
    ],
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


async def test_requests_at_once_share_one_fetch() -> None:
    # 화면을 열면 차트와 수익률, 배당이 같은 일봉을 함께 묻는다
    release = asyncio.Event()

    class Slow(FakeCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            self.calls.append((code, start, end))
            await release.wait()
            return DailyCandles(candles=self.candles)

    candles = Slow()
    chart = service(candles)
    first, second = (
        asyncio.create_task(chart.candles("A", date(2026, 1, 1), TODAY)) for _ in range(2)
    )
    await asyncio.sleep(0)
    first.cancel()  # 먼저 물은 사람이 화면을 닫아도 나머지는 받는다
    await asyncio.sleep(0)
    release.set()

    assert (await second).candles == [CANDLE]
    assert len(candles.calls) == 1


async def test_failure_reaches_everyone_waiting_and_is_asked_again() -> None:
    candles = FakeCandles(CandlesNotFoundError("X"))
    chart = service(candles)
    asked = [chart.candles("X", date(2026, 1, 1), TODAY) for _ in range(2)]

    results = await asyncio.gather(*asked, return_exceptions=True)

    assert all(isinstance(result, CandlesNotFoundError) for result in results)
    candles.error = None
    assert (await chart.candles("X", date(2026, 1, 1), TODAY)).candles == [CANDLE]
    assert len(candles.calls) == 2


class SeriesCandles(FakeCandles):
    """평일만 하루 한 봉, 종가는 1, 2, 3, … 으로 오른다"""

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append((code, start, end))
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        trading = [d for d in days if d.weekday() < 5]
        return DailyCandles(
            candles=[
                Candle(t=d, o=i + 1, h=i + 1, l=i + 1, c=i + 1, v=100)
                for i, d in enumerate(trading)
            ]
        )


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


async def test_dividends_are_put_on_the_shown_bars() -> None:
    """워밍업으로 더 받은 앞부분의 배당은 뺀다"""

    class Paying(SeriesCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            daily = await super().daily(code, start, end)
            paid = [Dividend(t=t, amount=1) for t in (date(2026, 11, 27), date(2026, 12, 1))]
            return daily.model_copy(update={"dividends": paid})

    async def shown(interval: Interval) -> list[date]:
        chart = await service(Paying()).daily(
            "A",
            date(2026, 12, 1),
            date(2026, 12, 14),
            IndicatorRequest(ma=(5,)),
            interval=interval,
        )
        return [d.t for d in chart.dividends]

    assert await shown("1d") == [date(2026, 12, 1)]
    assert await shown("1w") == [date(2026, 12, 4)]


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
    stoch = IndicatorRequest(stoch=(200, 100, 50))
    assert (stoch.lookback, stoch.warmup_bars, stoch.empty) == (348, 348, False)
    cloud = IndicatorRequest(ichimoku=(9, 200, 250))
    assert (cloud.lookback, cloud.warmup_bars, cloud.empty) == (449, 449, False)
    atr = IndicatorRequest(atr=100)
    assert (atr.lookback, atr.warmup_bars, atr.empty) == (101, 1400, False)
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

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append((code, start, end))
        return DailyCandles(candles=[b for b in self.bars if start <= b.t <= end])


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


async def test_stochastic_equals_reference_over_full_history() -> None:
    """고가·저가·종가를 제자리에 넘기고, 요청 시작일 앞의 봉을 충분히 받는다.
    하한(250봉)보다 긴 창만 켜서 다른 지표의 워밍업이 부족함을 가리지 않게 한다"""
    params, candles = (200, 100, 50), WalkCandles()
    request = IndicatorRequest(stoch=params)
    got = (await service(candles).daily("A", date(2026, 6, 1), TODAY, request)).indicators.stoch
    bars = candles.bars
    k, d = ref.stochastic([b.h for b in bars], [b.l for b in bars], [b.c for b in bars], *params)

    assert got is not None
    assert (got.period, got.smooth, got.signal) == params
    assert got.k == pytest.approx(k[-len(got.k) :], abs=1e-6)
    assert got.d == pytest.approx(d[-len(got.d) :], abs=1e-6)


async def test_atr_equals_reference_over_full_history() -> None:
    """재귀 평활이라 앞의 봉이 모자라면 값이 다르다. 하한(250봉)보다 긴 워밍업으로 확인한다"""
    candles = WalkCandles()
    request = IndicatorRequest(atr=100)
    got = (await service(candles).daily("A", date(2026, 6, 1), TODAY, request)).indicators.atr
    bars = candles.bars
    want = ref.atr([b.h for b in bars], [b.l for b in bars], [b.c for b in bars], 100)

    assert got is not None
    assert got.period == 100
    assert got.values == pytest.approx(want[-len(got.values) :], abs=1e-5)


async def test_ichimoku_equals_reference_over_full_history() -> None:
    """앞에 그린 구름까지 전체 이력으로 계산한 값과 같다. 하한(250봉)보다 긴 창으로 워밍업 부족을 드러낸다"""
    params, candles = (100, 200, 250), WalkCandles()
    request = IndicatorRequest(ichimoku=params)
    chart = await service(candles).daily("A", date(2026, 6, 1), TODAY, request)
    got, size = chart.indicators.ichimoku, len(chart.candles)
    bars = candles.bars
    conversion, base, a, b = ref.ichimoku([c.h for c in bars], [c.l for c in bars], *params)

    assert got is not None
    assert (got.periods, got.displacement) == (params, 199)
    assert got.conversion == pytest.approx(conversion[-size:], abs=1e-6)
    assert got.base == pytest.approx(base[-size:], abs=1e-6)
    assert len(got.span_a) == len(got.span_b) == size
    assert got.span_a + got.ahead_a == pytest.approx(a[-size - 199 :], abs=1e-6)
    assert got.span_b + got.ahead_b == pytest.approx(b[-size - 199 :], abs=1e-6)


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
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            self.calls.append((code, start, end))
            return DailyCandles()

    candles = Empty()
    chart = service(candles)
    for _ in range(2):
        assert (await chart.daily("A", date(2026, 1, 1), date(2026, 1, 2))).candles == []
    assert len(candles.calls) == 2


async def test_empty_candles_with_all_indicators() -> None:
    """상장 전 기간처럼 워밍업까지 봉이 없어도 500 이 아니라 빈 차트다"""

    class Empty(FakeCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            return DailyCandles()

    request = IndicatorRequest(
        ma=(5,),
        ema=(20,),
        bb=(20, 2.0),
        rsi=14,
        macd=(12, 26, 9),
        volume_ma=20,
        stoch=(14, 3, 3),
        ichimoku=(9, 26, 52),
        atr=14,
    )
    chart = await service(Empty()).daily("A", date(2026, 1, 1), date(2026, 1, 2), request)
    assert chart.candles == []


@pytest.mark.parametrize(("interval", "months"), [("1w", 6), ("1mo", 60)])
async def test_week_and_month_indicators_do_not_depend_on_range(
    interval: Interval, months: int
) -> None:
    """시작일이 주·달 가운데여도 첫 봉이 온전하고, 지표는 전체 이력으로 계산한 값과 같다"""
    request = IndicatorRequest(ma=(5,), rsi=14)
    start = TODAY - timedelta(days=30 * months + 3)
    short = await service(WalkCandles()).daily("A", start, TODAY, request, interval=interval)
    full = await service(WalkCandles()).daily(
        "A", WalkCandles.FIRST, TODAY, request, interval=interval
    )
    tail = slice(-len(short.candles), None)

    assert 20 < len(short.candles) < len(full.candles)
    assert short.candles == full.candles[tail]
    assert short.indicators.ma["5"] == pytest.approx(full.indicators.ma["5"][tail])
    assert short.indicators.rsi
    assert full.indicators.rsi
    assert short.indicators.rsi.values == pytest.approx(full.indicators.rsi.values[tail], abs=1e-4)

    bare = await service(WalkCandles()).daily("A", start, TODAY, interval=interval)
    assert bare.candles == short.candles  # 지표가 없어 앞을 더 받지 않아도 첫 봉은 온전하다


async def test_year_bars_do_not_depend_on_range() -> None:
    request = IndicatorRequest(ma=(3,), rsi=2)
    short, full = [
        await service(WalkCandles()).daily("A", start, TODAY, request, interval="1y")
        for start in (date(2020, 6, 15), WalkCandles.FIRST)
    ]
    # 해의 가운데부터 달라고 해도 첫 봉은 그해 전체다
    assert [c.t.year for c in short.candles] == list(range(2020, 2027))
    assert short.candles == full.candles[-7:]
    assert None not in short.indicators.ma["3"]
    assert short.indicators.ma["3"] == pytest.approx(full.indicators.ma["3"][-7:])


async def test_full_history_is_fetched_once_for_every_interval_and_indicator() -> None:
    candles = WalkCandles()
    charts = service(candles)
    for interval in INTERVALS:
        for request in (IndicatorRequest(), LONG):
            await charts.daily("A", date(1970, 1, 1), TODAY, request, interval=interval)
    assert len(candles.calls) == 1


async def test_week_turnover_is_cut_with_candles() -> None:
    candles = FakeCandles()
    days = [date(2026, 11, 26), date(2026, 11, 27), date(2026, 12, 3), date(2026, 12, 10)]
    candles.candles = [CANDLE.model_copy(update={"t": day}) for day in days]
    candles.amounts = [1, 2, 4, None]

    chart = await service(candles).daily("005930.KS", date(2026, 12, 1), TODAY, interval="1w")

    assert [c.t for c in chart.candles] == days[2:]
    assert chart.turnover == Turnover(currency="KRW", values=[4.0, None])


async def test_lines_are_from_daily_bars_whatever_the_interval() -> None:
    line = LineRequest(formulas.get("pivot_week"), {})
    daily, *longer = [
        await service(WalkCandles()).daily(
            "A", date(2026, 1, 1), TODAY, lines=[line], interval=interval
        )
        for interval in INTERVALS
    ]
    assert daily.lines
    assert [chart.lines for chart in longer] == [daily.lines] * len(longer)
    assert {x.close for x in daily.lines} == {daily.candles[-2].c}  # 장중인 오늘 봉은 뺀다


def test_warmup_of_long_bars_stays_in_date_range() -> None:
    longest = IndicatorRequest(rsi=250)
    assert warmup_start(date(1970, 1, 2), longest, "1mo") == date(1900, 1, 1)
    assert warmup_start(date(2026, 12, 16), longest, "1y") == date(1900, 1, 1)
    assert warmup_start(date(2026, 12, 16), IndicatorRequest(), "1y") == date(2026, 1, 1)
    assert warmup_start(date(2026, 12, 16), IndicatorRequest(), "1w") == date(2026, 12, 14)


def day_bar(day: date, high: float, low: float, close: float = 100) -> Candle:
    return Candle(t=day, o=close, h=high, l=low, c=close, v=1)


def test_year_range_is_last_52_weeks_of_highs_and_lows() -> None:
    bars = [
        day_bar(TODAY - timedelta(weeks=52), 900, 1),  # 52주 전 그날은 뺀다
        day_bar(TODAY - timedelta(weeks=52) + timedelta(days=1), 125, 80),
        day_bar(date(2026, 6, 1), 125, 80),  # 같은 가격이면 최근 것
        day_bar(TODAY, 110, 90, 100),
    ]
    assert to_year_range(DailyCandles(candles=bars), bars[0].t) == YearRange(
        high=125,
        high_date=date(2026, 6, 1),
        from_high=-0.2,
        low=80,
        low_date=date(2026, 6, 1),
        from_low=0.25,
    )


def test_year_range_needs_whole_year_but_not_for_new_listing() -> None:
    bars = [day_bar(TODAY - timedelta(days=30), 125, -5), day_bar(TODAY, 110, 90)]
    daily = DailyCandles(candles=bars)
    assert to_year_range(daily, TODAY - timedelta(days=60)) is None  # 앞의 봉을 받지 않았다
    cut = daily.model_copy(update={"cut": True})
    assert to_year_range(cut, date(1900, 1, 1)) is None  # 앞의 봉을 쓸 수 없어 버렸다
    listed = to_year_range(daily, date(1900, 1, 1))
    assert listed
    assert (listed.high, listed.low, listed.from_low) == (125, -5, None)  # 음수였던 WTI
    assert to_year_range(DailyCandles(), date(1900, 1, 1)) is None


async def test_year_range_uses_bars_fetched_for_warmup() -> None:
    start = TODAY - timedelta(days=60)
    full = await service(WalkCandles()).daily("A", date(1970, 1, 1), TODAY)
    warmed = await service(WalkCandles()).daily("A", start, TODAY, IndicatorRequest(ma=(5,)))
    bare = await service(WalkCandles()).daily("A", start, TODAY)
    assert warmed.year_range == full.year_range
    assert bare.year_range is None


async def test_year_range_does_not_depend_on_interval() -> None:
    daily, *longer = [
        await service(WalkCandles()).daily("A", date(1970, 1, 1), TODAY, interval=interval)
        for interval in INTERVALS
    ]
    assert daily.year_range
    assert [chart.year_range for chart in longer] == [daily.year_range] * len(longer)
