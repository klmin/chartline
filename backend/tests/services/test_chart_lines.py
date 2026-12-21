"""차트 응답의 금액선(4-2): 확정된 봉만, 끝일로 정한 계산 구간, 날짜 매핑, 캐시(ADR 0009·0010)."""

import math
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from app.analysis.formulas import Ohlcv, Params, PriceLine
from app.analysis.formulas.support_resistance import SUPPORT_RESISTANCE
from app.core.cache import TtlCache
from app.market.calendar import exchange_today, exchange_zone
from app.market.schemas import Candle
from app.market.search import SymbolSearch
from app.services.chart import ChartService, compute_lines, lines_start, to_ohlcv
from app.services.indicator_params import InvalidIndicatorParam, parse_line_params
from app.services.schemas import LineRequest, PriceLineOut
from tests.market.fakes import FakeSource, stock
from tests.services.test_chart import Clock, FakeCandles

END = date(2026, 12, 15)  # 화요일
# 한국 시각 2026-12-15 10:00 = 장중(오늘 봉은 아직 바뀐다). 뉴욕은 12-14 20:00
NOW = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)
DEFAULT = LineRequest(SUPPORT_RESISTANCE, SUPPORT_RESISTANCE.resolve())


def wave(day: date, i: int) -> Candle:
    """20봉 주기로 90~110 을 오가는 시계열 — 같은 가격대에서 여러 번 반응한다"""
    mid = 100 + 10 * math.sin(2 * math.pi * i / 20)
    return Candle(t=day, o=mid, h=mid + 1, l=mid - 1, c=mid, v=1000)


class WaveCandles(FakeCandles):
    async def daily(self, code: str, start: date, end: date) -> list[Candle]:
        self.calls.append((code, start, end))
        days = [start + timedelta(days=k) for k in range((end - start).days + 1)]
        # 봉 번호는 고정 기준일부터 세어, 받는 구간이 달라도 같은 날은 같은 봉이다
        return [wave(d, (d - date(2020, 1, 1)).days) for d in days if d.weekday() < 5]


def service(candles: FakeCandles, clock: Clock | None = None) -> ChartService:
    clock = clock or Clock()
    return ChartService(
        candles,
        SymbolSearch([FakeSource([stock("005930.KS", "삼성전자")])]),
        TtlCache[str, list[Candle]](ttl_seconds=3600, clock=clock),
        today=lambda: END,
        now=lambda: NOW,
        lines_cache=TtlCache[str, list[PriceLineOut]](ttl_seconds=3600, clock=clock),
    )


async def test_lines_use_settled_bars_and_dates() -> None:
    candles = WaveCandles()
    chart = await service(candles).daily("005930.KS", date(2026, 12, 1), END, lines=DEFAULT)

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
    chart = await service(WaveCandles()).daily("AAPL", date(2026, 12, 1), END, lines=DEFAULT)
    assert {line.as_of for line in chart.lines} == {date(2026, 12, 11)}


async def test_same_end_gives_same_lines_whatever_the_start() -> None:
    chart = service(WaveCandles())
    a = await chart.daily("005930.KS", date(2026, 12, 1), END, lines=DEFAULT)
    b = await chart.daily("005930.KS", date(2025, 1, 2), END, lines=DEFAULT)
    assert a.lines == b.lines


async def test_lines_are_cached_by_formula_params_and_range() -> None:
    calls = []

    def counting(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
        calls.append(1)
        return SUPPORT_RESISTANCE.compute(ohlcv, params)

    formula = replace(SUPPORT_RESISTANCE, compute=counting)
    counted = LineRequest(formula, formula.resolve())
    chart = service(WaveCandles())
    await chart.daily("005930.KS", date(2026, 12, 1), END, lines=counted)
    await chart.daily(
        "005930.KS", date(2026, 11, 1), END, lines=counted
    )  # 같은 끝일 → 같은 계산 구간
    assert len(calls) == 1
    await chart.daily(
        "005930.KS",
        date(2026, 12, 1),
        END,
        lines=replace(counted, params=formula.resolve({"tol": 1})),
    )
    assert len(calls) == 2  # 파라미터가 다르면 다시 계산한다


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
    ],
)
def test_exchange_zone(code: str, zone: str) -> None:
    assert str(exchange_zone(code)) == zone


def test_exchange_today() -> None:
    assert exchange_today("005930.KS", NOW) == date(2026, 12, 15)
    assert exchange_today("AAPL", NOW) == date(2026, 12, 14)


def test_parse_line_params() -> None:
    assert parse_line_params("support_resistance", None).params == SUPPORT_RESISTANCE.resolve()
    request = parse_line_params("support_resistance", " left:3 , tol:1.5 ")
    assert (request.params["left"], request.params["tol"]) == (3, 1.5)


@pytest.mark.parametrize(
    "text", ["left", "left:", "left:x", "nope:1", "left:1", "tol:99", "left:2.5", "k:nan"]
)
def test_parse_line_params_rejects(text: str) -> None:
    with pytest.raises(InvalidIndicatorParam):
        parse_line_params("support_resistance", text)
