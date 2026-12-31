from datetime import UTC, date, datetime

import pytest

from app.market.schemas import Candle
from app.services.chart.monthly import MonthlyReturns, MonthlyService
from tests.services.chart.test_compare import Histories, chart_service


def bar(day: date, close: float) -> Candle:
    return Candle(t=day, o=close, h=close, l=close, c=close, v=1)


BARS = [
    bar(date(2025, 11, 28), 100),
    bar(date(2025, 12, 1), 500),  # 달 가운데 종가는 쓰지 않는다
    bar(date(2025, 12, 30), 110),
    bar(date(2026, 1, 30), 121),
    bar(date(2026, 2, 10), 60.5),
]


async def returns(
    now: datetime, bars: list[Candle] = BARS, code: str = "A", end: date | None = None
) -> MonthlyReturns:
    service = MonthlyService(chart_service(Histories({code: bars})), now=lambda: now)
    return await service.returns(code, end or now.date())


async def test_ongoing_month_is_shown_but_not_averaged() -> None:
    result = await returns(datetime(2026, 2, 11, 15, tzinfo=UTC))
    assert [y.year for y in result.years] == [2026, 2025]
    assert result.years[0].months == [pytest.approx(0.1), pytest.approx(-0.5)] + [None] * 10
    assert result.years[0].total == pytest.approx(-0.45)  # 60.5 / 110
    assert result.years[1].total is None
    assert result.ongoing == date(2026, 2, 10)
    assert [s.count for s in result.summary] == [1] + [0] * 10 + [1]


async def test_finished_month_is_averaged() -> None:
    result = await returns(datetime(2026, 3, 2, 15, tzinfo=UTC))
    assert result.ongoing is None
    assert result.summary[1].model_dump() == {"count": 1, "mean": -0.5, "up_ratio": 0}


@pytest.mark.parametrize(
    ("end", "ongoing"), [(date(2026, 2, 27), date(2026, 2, 10)), (date(2026, 2, 28), None)]
)
async def test_month_cut_by_end_is_not_averaged(end: date, ongoing: date | None) -> None:
    result = await returns(datetime(2026, 5, 2, 15, tzinfo=UTC), end=end)
    assert result.ongoing == ongoing
    assert result.summary[1].count == (0 if ongoing else 1)


async def test_month_ends_by_exchange_date() -> None:
    """UTC 2월 28일 16시면 서울은 3월 1일이라 2월이 끝났고, 뉴욕은 아직 2월이다"""
    now = datetime(2026, 2, 28, 16, tzinfo=UTC)
    assert (await returns(now, code="005930.KS")).ongoing is None
    assert (await returns(now, code="AAPL")).ongoing == date(2026, 2, 10)


async def test_month_started_before_new_york_is_ongoing() -> None:
    """시간대를 모르는 거래소(호주)는 뉴욕 날짜인 3월 31일로 보는데 4월 1일 봉이 이미 있다"""
    days = {date(2026, 2, 27): 100, date(2026, 3, 31): 110, date(2026, 4, 1): 99}
    bars = [bar(day, close) for day, close in days.items()]
    result = await returns(datetime(2026, 4, 1, 2, tzinfo=UTC), bars, "BHP.AX")
    assert result.ongoing == date(2026, 4, 1)
    assert [s.count for s in result.summary] == [0, 0, 1] + [0] * 9  # 3월은 끝났다


@pytest.mark.parametrize("bars", [[], BARS[:1]])
async def test_too_short(bars: list[Candle]) -> None:
    result = await returns(datetime(2026, 3, 2, tzinfo=UTC), bars)
    assert result.years == []
    assert all(p.total is None for p in result.periods)
    assert all(s.mean is None for s in result.summary)


async def test_periods_from_last_bar() -> None:
    result = await returns(datetime(2026, 2, 11, 15, tzinfo=UTC))
    got = {p.months: p for p in result.periods}
    assert list(got) == [1, 3, 6, 12, 36, 60, 120, None]
    one = got[1]  # 1월 10일까지의 마지막 종가는 12월 30일의 110
    assert (one.base, one.total) == (date(2025, 12, 30), -0.45)
    assert one.max_drawdown == 0.5  # 121 → 60.5
    assert got[None].total == -0.45
    assert (got[3].base, got[3].total, got[3].annual) == (None, None, None)  # 11월 28일이 첫 봉


async def test_annual_is_only_for_longer_than_a_year() -> None:
    bars = [bar(date(2023, 2, 10), 100), bar(date(2025, 2, 10), 100), bar(date(2026, 2, 10), 172.8)]
    result = await returns(datetime(2026, 2, 11, 15, tzinfo=UTC), bars)
    got = {p.months: p for p in result.periods}
    assert (got[12].total, got[12].annual) == (0.728, None)
    assert (got[36].total, got[36].annual) == (0.728, 0.2)  # 1.2³ = 1.728


async def test_monthly_buy_is_only_for_a_year_or_longer() -> None:
    # 달마다 10일에 100, 마지막 봉만 120
    months = [(2024 + (m // 12), m % 12 + 1) for m in range(1, 26)]
    bars = [bar(date(year, month, 10), 100) for year, month in months]
    bars[-1] = bar(bars[-1].t, 120)
    result = await returns(datetime(2026, 2, 11, 15, tzinfo=UTC), bars)
    got = {p.months: p.monthly_buy for p in result.periods}
    assert got == {1: None, 3: None, 6: None, 12: 0.2, 36: None, 60: None, 120: None, None: None}
