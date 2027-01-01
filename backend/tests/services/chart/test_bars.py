from datetime import date

import pytest

from app.market.schemas import Candle, DailyCandles, Dividend
from app.services.chart.bars import dividends_by_bar, period_start, resample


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


def test_years() -> None:
    yearly = resample(DAILY, "1y")

    assert yearly.candles == [
        candle("2026-12-31", 10, 20, 8, 19, 20),
        candle("2027-01-04", 19, 21, 18, 20, 5),  # 끝나지 않은 해는 지금까지의 값이다
    ]
    assert yearly.amounts == [300, 50]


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
    assert period_start(day, "1y") == date(day.year, 1, 1)
    assert period_start(day, "1d") == day


def test_dividends_go_to_the_bar_of_their_period() -> None:
    def paid(*days: str) -> list[Dividend]:
        return [Dividend(t=date.fromisoformat(day), amount=0.1) for day in days]

    def bars(*days: str) -> list[Candle]:
        return [Candle(t=date.fromisoformat(day), o=1, h=1, l=1, c=1, v=1) for day in days]

    # 12-11 에는 봉이 없다. 다음 거래일에 붙이지 않는다
    assert dividends_by_bar(bars("2026-12-10", "2026-12-14"), paid("2026-12-11"), "1d") == []
    monthly = bars("2026-11-30", "2026-12-14")
    days = paid("2026-10-30", "2026-11-02", "2026-11-20", "2026-11-28", "2026-12-15")
    assert [(d.t.isoformat(), d.amount) for d in dividends_by_bar(monthly, days, "1mo")] == [
        ("2026-11-30", 0.3),
        ("2026-12-14", 0.1),
    ]
