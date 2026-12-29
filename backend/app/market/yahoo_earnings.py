"""실적 발표일(ADR 0032). yfinance 가 야후의 실적 달력 웹페이지에서 읽는다. 다음 발표일이 예상인지는 따로 묻는다."""

import logging
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

import pandas as pd
import yfinance as yf
from yfinance.data import YfData

from app.market.calendar import exchange_zone
from app.market.http import DEFAULT_RETRY, RetryPolicy
from app.market.schemas import EarningsDates
from app.market.threaded import ThreadedCaller

log = logging.getLogger(__name__)

LIMIT = 24  # 다음 발표까지 넣어 약 5년 반

Calendar = Mapping[str, Any]
Fetch = Callable[[str], tuple[pd.DataFrame | None, Calendar | None]]


class EarningsUnavailableError(Exception):
    """발표일이 없는 종목인지 받지 못한 것인지 모른다. 재시도한다"""


def fetch_earnings(code: str) -> tuple[pd.DataFrame | None, Calendar | None]:
    """(발표일 표, 다음 발표 정보). 표는 없으면 None, 정보는 받지 못하면 None"""
    # yfinance 는 이 페이지를 프로세스가 끝날 때까지 기억한다. 오류 페이지도 기억해 재시도가 소용없다
    YfData.cache_get.cache_clear()
    ticker = yf.Ticker(code)
    table = ticker.get_earnings_dates(limit=LIMIT)
    try:
        calendar = ticker.calendar
    except Exception as error:  # 발표일은 받았으니 예상인지만 모르는 것으로 둔다
        log.warning("다음 실적 발표 정보를 받지 못했다: %s", type(error).__name__)
        calendar = None
    return table, calendar


def to_earnings(code: str, table: pd.DataFrame | None, calendar: Calendar | None) -> EarningsDates:
    """시각은 미국 동부로 온다. 거래소의 날짜로 바꿔야 국내 종목의 날짜가 맞다"""
    expected: list[date] = list((calendar or {}).get("Earnings Date") or [])
    if table is None:
        # 야후의 오류 페이지에도 표가 없다. 다른 호출이 발표일이 없다고 해야 없는 것이다
        if calendar is None or expected:
            raise EarningsUnavailableError
        return EarningsDates()
    index = pd.DatetimeIndex(table.index)
    days = sorted(set(index[index.notna()].tz_convert(exchange_zone(code)).date))
    settled = calendar is not None and calendar.get("Is Earnings Date Estimate") is False
    return EarningsDates(days=days, confirmed=expected if settled else [])


class YahooEarnings:
    name = "yahoo-earnings"

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 2,
        retry: RetryPolicy = DEFAULT_RETRY,
        fetch: Fetch = fetch_earnings,
    ) -> None:
        self._caller = ThreadedCaller(
            name=self.name,
            timeout_seconds=timeout_seconds * 2,  # 두 번 부르고, 풀이 차서 기다리는 시간까지
            max_concurrency=max_concurrency,
            retry=retry,
        )
        self._fetch = fetch

    async def dates(self, code: str) -> EarningsDates:
        return await self._caller.run(lambda: to_earnings(code, *self._fetch(code)))

    def close(self) -> None:
        self._caller.close()
