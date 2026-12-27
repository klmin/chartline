from datetime import date

import pytest

from app.market.schemas import Candle, DailyCandles
from app.services.bars import period_start, resample


def candle(day: str, o: float, h: float, low: float, c: float, v: float | None = 10) -> Candle:
    return Candle(t=date.fromisoformat(day), o=o, h=h, l=low, c=c, v=v)


# 12-28(월) 앞뒤: 금요일 휴장(12-25), 해를 넘기는 주
DAILY = DailyCandles(
    candles=[
        candle("2026-12-23", 10, 15, 9, 12, None),
        candle("2026-12-24", 12, 13, 8, 11, 20),
        candle("2026-12-28", 11, 12, 10, 12, None),
        candle("2026-12-31", 12, 20, 11, 19, None),
        candle("2027-01-04", 19, 21, 18, 20, 5),
    ],
    missing=[date(2026, 12, 25)],
    amounts=[100, 200, None, None, 50],
)


def test_weeks_start_on_monday_and_are_dated_by_last_trading_day() -> None:
    weekly = resample(DAILY, "1w")

    assert weekly.candles == [
        candle("2026-12-24", 10, 15, 8, 11, 20),  # 모르는 날은 빼고 더한다
        candle("2026-12-31", 11, 20, 10, 19, None),
        candle("2027-01-04", 19, 21, 18, 20, 5),
    ]
    assert weekly.amounts == [300, None, 50]
    assert weekly.missing == DAILY.missing


def test_months() -> None:
    monthly = resample(DAILY, "1mo")

    assert monthly.candles == [
        candle("2026-12-31", 10, 20, 8, 19, 20),
        candle("2027-01-04", 19, 21, 18, 20, 5),
    ]
    assert monthly.amounts == [300, 50]


def test_day_empty_and_unknown_amounts() -> None:
    assert resample(DAILY, "1d") is DAILY
    assert resample(DailyCandles(), "1w") == DailyCandles()
    assert resample(DAILY.model_copy(update={"amounts": []}), "1w").amounts == []


@pytest.mark.parametrize(
    ("day", "week", "month"),
    [
        (date(2026, 12, 28), date(2026, 12, 28), date(2026, 12, 1)),
        (date(2027, 1, 3), date(2026, 12, 28), date(2027, 1, 1)),  # 일요일(코인)도 그 주다
    ],
)
def test_period_start(day: date, week: date, month: date) -> None:
    assert period_start(day, "1w") == week
    assert period_start(day, "1mo") == month
    assert period_start(day, "1d") == day
