"""차트 응답의 금액선(4-2): 확정된 봉만, 끝일로 정한 계산 구간, 날짜 매핑, 캐시(ADR 0009·0010)."""

import math
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from app.analysis.formulas import Formula, Ohlcv, Params, PriceLine
from app.analysis.formulas.breakout import BREAKOUT
from app.analysis.formulas.fibonacci import FIBONACCI
from app.analysis.formulas.oversold import OVERSOLD
from app.analysis.formulas.pivot_points import PIVOT_MONTH, PIVOT_WEEK
from app.analysis.formulas.pullback import PULLBACK
from app.analysis.formulas.split_buy import SPLIT_BUY
from app.analysis.formulas.support_resistance import SUPPORT_RESISTANCE
from app.analysis.formulas.volume_profile import VOLUME_PROFILE
from app.core.cache import TtlCache
from app.market.calendar import exchange_today, exchange_zone
from app.market.schemas import Candle, DailyCandles
from app.market.search import SymbolSearch
from app.services.chart.chart import (
    ChartService,
    compute_lines,
    lines_start,
    to_ohlcv,
    warmup_start,
)
from app.services.chart.indicator_params import InvalidIndicatorParam, parse_line_params
from app.services.chart.schemas import IndicatorRequest, LineRequest, PriceLineOut
from tests.market.fakes import FakeSource, stock
from tests.services.chart.test_chart import Clock, FakeCandles

END = date(2026, 12, 15)  # 화요일
# 한국 시각 2026-12-15 10:00 = 장중(오늘 봉은 아직 바뀐다). 뉴욕은 12-14 20:00
NOW = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)
DEFAULT = LineRequest(SUPPORT_RESISTANCE, SUPPORT_RESISTANCE.resolve())


def wave(day: date, i: int) -> Candle:
    """20봉 주기로 90~110 을 오가는 시계열 — 같은 가격대에서 여러 번 반응한다"""
    mid = 100 + 10 * math.sin(2 * math.pi * i / 20)
    return Candle(t=day, o=mid, h=mid + 1, l=mid - 1, c=mid, v=1000)


class WaveCandles(FakeCandles):
    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append((code, start, end))
        days = [start + timedelta(days=k) for k in range((end - start).days + 1)]
        # 봉 번호는 고정 기준일부터 세어, 받는 구간이 달라도 같은 날은 같은 봉이다
        return DailyCandles(
            candles=[wave(d, (d - date(2020, 1, 1)).days) for d in days if d.weekday() < 5]
        )


def service(candles: FakeCandles, clock: Clock | None = None) -> ChartService:
    clock = clock or Clock()
    return ChartService(
        candles,
        SymbolSearch([FakeSource([stock("005930.KS", "삼성전자")])]),
        TtlCache[str, DailyCandles](ttl_seconds=3600, clock=clock),
        today=lambda: END,
        now=lambda: NOW,
        lines_cache=TtlCache[str, list[PriceLineOut]](ttl_seconds=3600, clock=clock),
    )


async def test_lines_use_settled_bars_and_dates() -> None:
    candles = WaveCandles()
    chart = await service(candles).daily("005930.KS", date(2026, 12, 1), END, lines=[DEFAULT])

    assert chart.lines
    assert {line.kind for line in chart.lines} == {"support", "resistance"}
    # 한국은 12-15 장중 → 12-14(월) 봉까지가 확정
    assert {line.as_of for line in chart.lines} == {date(2026, 12, 14)}
    for line in chart.lines:
        assert line.first_touch <= line.last_touch <= line.as_of
        assert line.valid_from <= line.as_of
        assert line.formula.name == "support_resistance"
        assert line.formula.params["left"] == 5
    # 받는 구간은 화면 시작일이 아니라 끝일로 정한 계산 구간까지 넓어진다
    assert candles.calls[0][1] == lines_start(END, DEFAULT) < date(2026, 12, 1)
    # 응답 캔들은 화면 구간만
    assert chart.candles[0].t == date(2026, 12, 1)


async def test_today_bar_depends_on_exchange_timezone() -> None:
    # 같은 시각에 뉴욕은 아직 12-14 → 12-14 봉이 '오늘'이라 12-11(금)까지가 확정
    chart = await service(WaveCandles()).daily("AAPL", date(2026, 12, 1), END, lines=[DEFAULT])
    assert {line.as_of for line in chart.lines} == {date(2026, 12, 11)}


async def test_same_end_gives_same_lines_whatever_the_start() -> None:
    chart = service(WaveCandles())
    a = await chart.daily("005930.KS", date(2026, 12, 1), END, lines=[DEFAULT])
    b = await chart.daily("005930.KS", date(2025, 1, 2), END, lines=[DEFAULT])
    assert a.lines == b.lines


async def test_lines_are_cached_by_formula_params_and_range() -> None:
    calls = []

    def counting(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
        calls.append(1)
        return SUPPORT_RESISTANCE.compute(ohlcv, params)

    formula = replace(SUPPORT_RESISTANCE, compute=counting)
    counted = LineRequest(formula, formula.resolve())
    chart = service(WaveCandles())
    await chart.daily("005930.KS", date(2026, 12, 1), END, lines=[counted])
    await chart.daily(
        "005930.KS", date(2026, 11, 1), END, lines=[counted]
    )  # 같은 끝일 → 같은 계산 구간
    assert len(calls) == 1
    await chart.daily(
        "005930.KS",
        date(2026, 12, 1),
        END,
        lines=[replace(counted, params=formula.resolve({"tol": 1}))],
    )
    assert len(calls) == 2  # 파라미터가 다르면 다시 계산한다
    for tol in (0.1234567, 0.1234571):  # 유효숫자 6자리로는 같은 값 — 키는 손실 없이 쓴다
        out = await chart.daily(
            "005930.KS",
            date(2026, 12, 1),
            END,
            lines=[replace(counted, params=formula.resolve({"tol": tol}))],
        )
        assert {line.formula.params["tol"] for line in out.lines} == {tol}
    assert len(calls) == 4


class AdjustedWave(WaveCandles):
    """분할을 흉내 낸다: scale 을 바꾸면 과거 가격 전체가 다시 계산된다(auto_adjust)"""

    scale = 1.0

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        s = self.scale
        daily = await super().daily(code, start, end)
        return DailyCandles(
            candles=[
                c.model_copy(update={"o": c.o * s, "h": c.h * s, "l": c.l * s, "c": c.c * s})
                for c in daily.candles
            ]
        )


async def test_readjusted_prices_do_not_reuse_old_lines() -> None:
    candles = AdjustedWave()
    chart = service(candles)
    before = await chart.daily("005930.KS", date(2026, 12, 1), END, lines=[DEFAULT])
    candles.scale = 0.5
    # 긴 지표 워밍업으로 받는 구간이 달라 캔들은 새로 받는다(분할 후 가격). 선 계산 구간은 같지만 기준 가격이 바뀌었다
    after = await chart.daily(
        "005930.KS", date(2026, 12, 1), END, IndicatorRequest(ema=(200,)), lines=[DEFAULT]
    )
    assert [x.price for x in after.lines] == pytest.approx([x.price / 2 for x in before.lines])


class CorrectedVolume(WaveCandles):
    """제공처가 과거 거래량만 고친 경우: 가격은 그대로다"""

    corrected = False

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        daily = await super().daily(code, start, end)
        if not self.corrected:
            return daily
        return DailyCandles(
            candles=[c.model_copy(update={"v": 5000 if c.c > 105 else 1000}) for c in daily.candles]
        )


async def test_corrected_volume_does_not_reuse_old_lines() -> None:
    candles = CorrectedVolume()
    chart = service(candles)
    request = LineRequest(VOLUME_PROFILE, VOLUME_PROFILE.resolve())
    before = await chart.daily("005930.KS", date(2026, 12, 1), END, lines=[request])
    candles.corrected = True
    # 받는 구간이 달라져 캔들은 새로 받는다. 선 계산 구간과 가격은 같다
    after = await chart.daily(
        "005930.KS", date(2026, 12, 1), END, IndicatorRequest(ema=(200,)), lines=[request]
    )
    val = [next(x.price for x in c.lines if x.profile.level == "VAL") for c in (before, after)]
    assert val[0] < val[1]  # 높은 가격의 거래가 늘어 구간이 위로 옮겨 간다


async def test_volume_profile_dates() -> None:
    candles = WaveCandles()
    request = LineRequest(VOLUME_PROFILE, VOLUME_PROFILE.resolve({"lookback": 500}))
    chart = await service(candles).daily("005930.KS", date(2026, 12, 1), END, lines=[request])
    as_of = date(2026, 12, 14)
    settled = (await candles.daily("005930.KS", date(2024, 1, 1), as_of)).candles
    assert [x.profile.level for x in chart.lines if x.profile] == ["VAH", "POC", "VAL"]
    for line in chart.lines:
        assert line.valid_from == line.as_of == as_of
        assert line.profile
        assert line.profile.start_date == settled[-500].t
        assert 0.7 <= line.profile.value_area_share < 0.75


async def test_future_end_uses_today_range() -> None:
    chart = service(WaveCandles())
    today = await chart.daily("005930.KS", date(2026, 12, 1), END, lines=[DEFAULT])
    future = await chart.daily("005930.KS", date(2026, 12, 1), date(2029, 12, 1), lines=[DEFAULT])
    assert future.lines == today.lines != []


async def test_past_end_includes_end_day_bar() -> None:
    # 장중 봉 제외는 거래소 기준 오늘에만 걸린다. 지난 끝일은 그날 봉까지 확정이다
    chart = await service(WaveCandles()).daily(
        "005930.KS", date(2026, 11, 2), date(2026, 12, 10), lines=[DEFAULT]
    )
    assert {line.as_of for line in chart.lines} == {date(2026, 12, 10)}


async def test_future_contract_uses_new_york_today() -> None:
    chart = await service(WaveCandles()).daily("CL=F", date(2026, 12, 1), END, lines=[DEFAULT])
    assert {line.as_of for line in chart.lines} == {date(2026, 12, 11)}


async def test_fetch_from_is_earlier_of_indicator_warmup_and_lines() -> None:
    start = date(2026, 12, 1)
    small = IndicatorRequest(ma=(5,))
    big = IndicatorRequest(ema=(200,))
    for request in (small, big):
        candles = WaveCandles()
        await service(candles).daily("005930.KS", start, END, request, lines=[DEFAULT])
        assert candles.calls[0][1] == min(warmup_start(start, request), lines_start(END, DEFAULT))
    assert warmup_start(start, big) < lines_start(END, DEFAULT) < warmup_start(start, small)


@pytest.mark.parametrize("reverse", [False, True])
async def test_formulas_together_equal_each_alone(reverse: bool) -> None:
    """받는 구간은 켠 계산식 중 가장 긴 것에 맞춘다. 순서와 무관하고, 함께 켜도 각자의 결과가 바뀌지 않는다"""
    long_buy = LineRequest(SPLIT_BUY, SPLIT_BUY.resolve({"lookback": 1000}))
    fib = LineRequest(FIBONACCI, FIBONACCI.resolve())
    requests = [DEFAULT, long_buy, fib, LineRequest(PIVOT_WEEK), LineRequest(PIVOT_MONTH)]
    requests.append(LineRequest(VOLUME_PROFILE, VOLUME_PROFILE.resolve()))
    requests.append(LineRequest(BREAKOUT, BREAKOUT.resolve()))
    if reverse:
        requests.reverse()
    start = date(2026, 12, 1)
    candles = WaveCandles()
    together = await service(candles).daily("005930.KS", start, END, lines=requests)
    assert candles.calls[0][1] == lines_start(END, long_buy) < lines_start(END, DEFAULT)
    alone = [
        (await service(WaveCandles()).daily("005930.KS", start, END, lines=[r])).lines
        for r in requests
    ]
    assert all(alone)
    assert together.lines == [line for lines in alone for line in lines]


class StraightCandles(WaveCandles):
    """2020-01-01 의 start 에서 하루 step 씩 움직이는 시계열"""

    def __init__(self, start: int, step: int) -> None:
        super().__init__()
        self.first, self.step = start, step

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        daily = await super().daily(code, start, end)
        prices = [self.first + self.step * (c.t - date(2020, 1, 1)).days for c in daily.candles]
        return DailyCandles(
            candles=[
                Candle(t=c.t, o=p, h=p + 1, l=p - 1, c=p, v=1000)
                for c, p in zip(daily.candles, prices, strict=True)
            ]
        )


@pytest.mark.parametrize(
    ("formula", "first", "step", "price"),
    [
        # 마지막 종가는 100 + 2539(일) = 2639. 최근 평일 20봉은 12-14 에서 0, 3~7, 10~14, 17~21, 24~27일 앞이라
        # 평균 (0 + 25 + 60 + 95 + 102) / 20 = 14.1 만큼 낮다
        (PULLBACK, 100, 1, 2639 - 14.1),
        # 마지막 종가는 6000 - 2539 = 3461. 평균 하락은 평일마다 1, 월요일(주말 포함) 3 이다. 마지막 봉이 월요일이라
        # Wilder 평균 = 1 + 2·(1/14) / (1 - (13/14)^5) 이고, 매수가는 13·(3/7)·평균 만큼 높다
        (OVERSOLD, 6000, -1, 3461 + 13 * 3 / 7 * (1 + (1 / 7) / (1 - (13 / 14) ** 5))),
    ],
)
async def test_trade_lines_use_settled_bars_whatever_else_is_on(
    formula: Formula, first: int, step: int, price: float
) -> None:
    request = LineRequest(formula, formula.resolve())
    long_buy = LineRequest(SPLIT_BUY, SPLIT_BUY.resolve({"lookback": 1000}))
    alone, together = [
        (
            await service(StraightCandles(first, step)).daily(
                "005930.KS", date(2026, 12, 1), END, lines=lines
            )
        ).lines
        for lines in ([request], [request, long_buy])
    ]
    assert [x.kind for x in alone] == ["buy", "stop", "target"]
    assert {x.as_of for x in alone} == {date(2026, 12, 14)}
    assert alone[0].price == pytest.approx(price)
    assert together[:3] == alone


async def test_swing_dates_and_longest_lookback() -> None:
    """가장 긴 창도 달력일로 환산해 받은 봉이 모자라지 않고, 두 점은 그날의 고가·저가다"""
    request = LineRequest(FIBONACCI, FIBONACCI.resolve({"lookback": 500}))
    candles = WaveCandles()
    chart = await service(candles).daily("005930.KS", date(2026, 12, 1), END, lines=[request])
    assert len(chart.lines) == 7
    days = await candles.daily("005930.KS", candles.calls[0][1], END)
    by_day = {c.t: c for c in days.candles}
    for line in chart.lines:
        swing = line.swing
        assert swing
        assert swing.start_date < swing.end_date == line.valid_from <= line.as_of
        ends = by_day[swing.start_date], by_day[swing.end_date]
        rising = swing.end_price > swing.start_price
        assert swing.start_price == round(ends[0].l if rising else ends[0].h, 6)
        assert swing.end_price == round(ends[1].h if rising else ends[1].l, 6)


def test_compute_lines_keeps_buy_basis() -> None:
    candles = [wave(date(2026, 1, 1) + timedelta(days=i), i) for i in range(300)]
    # 상한을 넓혀 1차는 지지선에서, 나머지는 ATR 로 채워지게 한다
    params = SPLIT_BUY.resolve({"max_gap": 20})
    out = compute_lines(candles, LineRequest(SPLIT_BUY, params))
    expected = SPLIT_BUY(to_ohlcv(candles), params)
    assert {x.buy.source for x in out if x.buy} == {"support", "atr"}
    assert len(out) == len(expected)
    for got, line in zip(out, expected, strict=True):
        assert got.touches == line.touches
        assert got.first_touch == (
            None if line.first_touch is None else candles[line.first_touch].t
        )
        assert got.last_touch == (None if line.last_touch is None else candles[line.last_touch].t)
        assert (got.buy and got.buy.source) == (line.buy and line.buy.source)


@pytest.mark.parametrize(
    ("formula", "start", "end", "bars", "valid_from"),
    [
        # 기준 봉 12-14(월): 지난주는 12-07~12-11, 지난달은 11-02(월)~11-30(월)
        (PIVOT_WEEK, date(2026, 12, 7), date(2026, 12, 11), 5, date(2026, 12, 11)),
        (PIVOT_MONTH, date(2026, 11, 2), date(2026, 11, 30), 21, date(2026, 11, 30)),
    ],
)
async def test_pivot_period_dates(
    formula: Formula, start: date, end: date, bars: int, valid_from: date
) -> None:
    """화면 기간이 짧아도 지난 기간을 다 받고, 기간의 고가·저가·종가가 그날들의 값이다"""
    candles = WaveCandles()
    request = LineRequest(formula)
    chart = await service(candles).daily("005930.KS", date(2026, 12, 10), END, lines=[request])
    period = (await candles.daily("005930.KS", start, end)).candles
    assert [x.pivot.level for x in chart.lines if x.pivot] == ["R2", "R1", "P", "S1", "S2"]
    for line in chart.lines:
        assert (line.as_of, line.valid_from) == (date(2026, 12, 14), valid_from)
        assert line.pivot
        assert (line.pivot.start_date, line.pivot.end_date, line.pivot.bars) == (start, end, bars)
        assert line.pivot.high == round(max(c.h for c in period), 6)
        assert line.pivot.low == round(min(c.l for c in period), 6)
        assert line.pivot.close == round(period[-1].c, 6)


@pytest.mark.parametrize(("low_at", "truncated"), [(0, True), (1, False)])
def test_compute_lines_keeps_truncated(low_at: int, truncated: bool) -> None:
    """저점이 창(20봉)의 첫 봉이면 잘린 구간이다"""
    candles = [
        Candle(
            t=date(2026, 1, 1) + timedelta(days=i),
            o=105,
            h=200 if i == 10 else 110,
            l=100 if i == low_at else 104,
            c=105,
            v=None,
        )
        for i in range(20)
    ]
    out = compute_lines(candles, LineRequest(FIBONACCI, FIBONACCI.resolve({"lookback": 20})))
    assert len(out) == 7
    for line in out:
        assert line.swing
        assert line.swing.start_date == candles[low_at].t
        assert line.swing.truncated is truncated


async def test_no_lines_requested_no_extra_fetch() -> None:
    candles = WaveCandles()
    chart = await service(candles).daily("005930.KS", date(2026, 12, 1), END)
    assert chart.lines == []
    assert candles.calls[0][1] == date(2026, 12, 1)


def test_compute_lines_maps_indices_to_dates() -> None:
    candles = [wave(date(2026, 1, 1) + timedelta(days=i), i) for i in range(300)]
    out = compute_lines(candles, DEFAULT)
    expected = SUPPORT_RESISTANCE(to_ohlcv(candles))
    assert [x.price for x in out] == [round(x.price, 6) for x in expected]
    assert [x.valid_from for x in out] == [candles[x.valid_from].t for x in expected]
    assert compute_lines([], DEFAULT) == []


def test_missing_volume_becomes_nan_not_error() -> None:
    candles = [
        Candle(t=date(2026, 1, 1) + timedelta(days=i), o=1, h=2, l=0.5, c=1.5, v=None)
        for i in range(30)
    ]
    assert math.isnan(to_ohlcv(candles).volume[0])


@pytest.mark.parametrize(
    ("code", "zone"),
    [
        ("005930.KS", "Asia/Seoul"),
        ("035720.kq", "Asia/Seoul"),
        ("^KS11", "Asia/Seoul"),
        ("7203.T", "Asia/Tokyo"),
        ("AAPL", "America/New_York"),
        ("CL=F", "America/New_York"),
        ("BRK-B", "America/New_York"),
        ("^HSI", "Asia/Hong_Kong"),
        ("000001.SS", "Asia/Shanghai"),
        ("^STOXX50E", "Europe/Zurich"),
        ("000001.SZ", "Asia/Shanghai"),
        ("KRW=X", "Europe/London"),
        ("BTC-USD", "UTC"),
        ("btc-krw", "UTC"),
        ("AAA-WTA", "America/New_York"),
    ],
)
def test_exchange_zone(code: str, zone: str) -> None:
    assert str(exchange_zone(code)) == zone


def test_exchange_today() -> None:
    assert exchange_today("005930.KS", NOW) == date(2026, 12, 15)
    assert exchange_today("AAPL", NOW) == date(2026, 12, 14)
    # 환율은 런던 자정에 날이 바뀐다. 뉴욕은 아직 전날이다
    assert exchange_today("KRW=X", datetime(2027, 1, 1, 0, 30, tzinfo=UTC)) == date(2027, 1, 1)


def test_parse_line_params() -> None:
    assert parse_line_params("support_resistance", None).params == SUPPORT_RESISTANCE.resolve()
    request = parse_line_params("support_resistance", " left:3 , tol:1.5 ")
    assert (request.params["left"], request.params["tol"]) == (3, 1.5)


@pytest.mark.parametrize(
    "text",
    [
        "left",
        "left:",
        "left:x",
        "nope:1",
        "left:1",
        "tol:99",
        "left:2.5",
        "k:nan",
        "tol:0.4,tol:1.9",  # 중복
        "lookback:1_000",  # float() 는 받지만 10진수 표기만 받는다
        "tol:1e-1",
        ":5",
    ],
)
def test_parse_line_params_rejects(text: str) -> None:
    with pytest.raises(InvalidIndicatorParam):
        parse_line_params("support_resistance", text)
