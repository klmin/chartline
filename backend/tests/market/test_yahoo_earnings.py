from datetime import date
from typing import Any

import pandas as pd
import pytest

from app.market import yahoo_earnings
from app.market.http import ProviderError
from app.market.schemas import EarningsDates
from app.market.yahoo_earnings import (
    EarningsUnavailableError,
    YahooEarnings,
    fetch_earnings,
    to_earnings,
)

from .fakes import NO_WAIT


def table(*times: str) -> pd.DataFrame:
    """야후처럼 최근 것부터, 미국 동부 시각으로"""
    index = pd.DatetimeIndex([pd.Timestamp(t, tz="America/New_York") for t in times])
    return pd.DataFrame({"Reported EPS": [1.0] * len(times)}, index=index)


def test_dates_are_in_exchange_zone() -> None:
    """2026-12-29 실제 응답: 삼성전자의 3분기 발표는 한국 시각으로 10-29 다"""
    seoul = to_earnings("005930.KS", table("2026-10-28 22:00", "2026-07-29 16:00"), {})
    assert seoul.days == [date(2026, 7, 30), date(2026, 10, 29)]
    assert to_earnings("AAPL", table("2026-07-30 16:00"), {}).days == [date(2026, 7, 30)]


def test_same_day_is_kept_once() -> None:
    assert to_earnings("AAPL", table("2026-07-30 16:00", "2026-07-30 08:00"), {}).days == [
        date(2026, 7, 30)
    ]


@pytest.mark.parametrize(("estimate", "count"), [(False, 1), (True, 0), (None, 0)])
def test_only_dates_the_company_confirmed(estimate: bool | None, count: int) -> None:
    calendar = {"Earnings Date": [date(2027, 1, 14)], "Is Earnings Date Estimate": estimate}
    result = to_earnings("JPM", table("2027-01-14 08:00"), calendar)
    assert result.confirmed == [date(2027, 1, 14)][:count]
    assert to_earnings("JPM", table("2027-01-14 08:00"), None).confirmed == []


def test_no_table_means_none_only_if_calendar_agrees() -> None:
    assert to_earnings("SPY", None, {}) == EarningsDates()
    for calendar in (None, {"Earnings Date": [date(2027, 1, 14)]}):
        with pytest.raises(EarningsUnavailableError):
            to_earnings("JPM", None, calendar)


async def test_retries_then_fails() -> None:
    answers: list[Any] = [(None, None), (table("2026-07-30 16:00"), None)]
    source = YahooEarnings(timeout_seconds=1, retry=NO_WAIT, fetch=lambda _: answers.pop(0))
    assert (await source.dates("AAPL")).days == [date(2026, 7, 30)]
    source.close()

    source = YahooEarnings(timeout_seconds=1, retry=NO_WAIT, fetch=lambda _: (None, None))
    with pytest.raises(ProviderError):
        await source.dates("AAPL")
    source.close()


def test_fetch_forgets_the_page_and_survives_calendar_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cleared: list[bool] = []

    class Ticker:
        def __init__(self, code: str) -> None: ...

        def get_earnings_dates(self, limit: int) -> pd.DataFrame:
            assert cleared == [True]  # 지난번에 받은 페이지를 다시 쓰지 않는다
            return table("2026-07-30 16:00")

        @property
        def calendar(self) -> dict[str, Any]:
            raise RuntimeError("401")

    monkeypatch.setattr(yahoo_earnings.yf, "Ticker", Ticker)
    monkeypatch.setattr(
        yahoo_earnings.YfData.cache_get, "cache_clear", lambda: cleared.append(True)
    )
    found, calendar = fetch_earnings("AAPL")
    assert found is not None
    assert calendar is None


@pytest.mark.live
async def test_live_earnings() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    source = YahooEarnings(timeout_seconds=10)
    try:
        assert len((await source.dates("005930.KS")).days) > 12
        assert (await source.dates("SPY")).days == []
    finally:
        source.close()
