from datetime import UTC, date, datetime

import pytest

from app.market.schemas import Candle
from app.services.monthly import MonthlyReturns, MonthlyService
from tests.services.test_compare import Histories, chart_service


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
    """뉴욕은 3월 31일인데 환율의 4월 1일 봉이 이미 있다"""
    days = {date(2026, 2, 27): 100, date(2026, 3, 31): 110, date(2026, 4, 1): 99}
    bars = [bar(day, close) for day, close in days.items()]
    result = await returns(datetime(2026, 4, 1, 2, tzinfo=UTC), bars, "KRW=X")
    assert result.ongoing == date(2026, 4, 1)
    assert [s.count for s in result.summary] == [0, 0, 1] + [0] * 9  # 3월은 끝났다


@pytest.mark.parametrize("bars", [[], BARS[:1]])
async def test_too_short(bars: list[Candle]) -> None:
    result = await returns(datetime(2026, 3, 2, tzinfo=UTC), bars)
    assert result.years == []
    assert all(s.mean is None for s in result.summary)
