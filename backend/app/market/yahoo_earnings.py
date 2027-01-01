"""실적 발표일(ADR 0032). 야후의 실적 달력 웹페이지에서 읽는다. 다음 발표일이 예상인지와 배당락일(ADR 0058)은 따로 묻는다.

yfinance 의 get_earnings_dates 는 쓰지 않는다. HTTP 상태를 보지 않아 오류 페이지와 발표일이 없는 종목을 구별할 수
없고, 시한을 받지 않으며, 받은 페이지를 프로세스가 끝날 때까지 기억한다."""

import re
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.market.calendar import exchange_zone
from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.schemas import NextEvents
from app.market.threaded import ThreadedCaller
from app.market.yahoo_session import (
    YahooResponseError,
    get,
    get_authorized,
    read_json,
    read_text,
    retryable,
)

PAGE_URL = "https://finance.yahoo.com/calendar/earnings"
SUMMARY_URL = "https://query2.finance.yahoo.com/v10/finance/quoteSummary"
LIMIT = 24  # 다음 발표까지 넣어 약 5년 반
NOT_FOUND = "find any results"  # We couldn't find any results.
EASTERN = ZoneInfo("America/New_York")

_TABLE = re.compile(r"<table\b.*?</table>", re.DOTALL)
_TIME = re.compile(r"([A-Z][a-z]+ \d{1,2}, \d{4}) at (\d{1,2})(?::(\d\d))? ([AP]M) E[SD]T")

Fetch = Callable[[str, float], Any]  # 종목, 시한


def fetch_page(code: str, timeout: float) -> str:
    return read_text(get(PAGE_URL, {"symbol": code, "offset": 0, "size": LIMIT}, timeout))


def fetch_summary(code: str, timeout: float) -> Any:
    params = {"modules": "calendarEvents", "formatted": "false", "symbol": code}
    return read_json(get_authorized(f"{SUMMARY_URL}/{code}", params, timeout))


def to_days(code: str, page: str) -> list[date]:
    """시각은 미국 동부로 온다. 거래소의 날짜로 바꿔야 국내 종목의 날짜가 맞다"""
    table = _TABLE.search(page)
    if table is None and NOT_FOUND in page:
        return []
    zone = exchange_zone(code)
    days = {
        datetime.strptime(f"{day} {hour}:{minute or '00'} {half}", "%B %d, %Y %I:%M %p")
        .replace(tzinfo=EASTERN)
        .astimezone(zone)
        .date()
        for day, hour, minute, half in _TIME.findall(table.group() if table else "")
    }
    if not days:  # 없다는 말도 날짜도 없다. 발표일이 없는 종목으로 여기지 않는다
        raise YahooResponseError("실적 달력의 모양이 다르다")
    return sorted(days)


def to_next_events(body: Any) -> NextEvents:
    """한쪽의 모양이 달라도 다른 쪽은 쓴다"""
    try:
        events = body["quoteSummary"]["result"][0]["calendarEvents"]
        earnings, ex_dividend = events.get("earnings"), events.get("exDividendDate")
    except (LookupError, TypeError, AttributeError) as error:
        raise YahooResponseError("다음 일정의 모양이 다르다") from error
    try:
        sure = earnings["isEarningsDateEstimate"] is False
        confirmed = [_utc_day(time) for time in earnings["earningsDate"]] if sure else []
    except (LookupError, TypeError, ValueError, OverflowError, OSError):
        confirmed = []  # 예상으로 본다
    try:
        day = None if ex_dividend is None else _utc_day(ex_dividend)
    except (TypeError, ValueError, OverflowError, OSError) as error:
        raise YahooResponseError("배당락일의 모양이 다르다") from error
    return NextEvents(confirmed=confirmed, ex_dividend=day)


def _utc_day(time: float) -> date:
    return datetime.fromtimestamp(time, UTC).date()


class YahooEarnings:
    name = "yahoo-earnings"

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 2,
        retry: RetryPolicy = DEFAULT_RETRY,
        page: Fetch = fetch_page,
        summary: Fetch = fetch_summary,
    ) -> None:
        self._timeout = timeout_seconds
        self._pages = ThreadedCaller(
            name=self.name,
            timeout_seconds=timeout_seconds * 2,  # 풀이 차서 기다리는 시간까지
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=retryable,
        )
        # 막 켠 서버의 첫 요청은 인증값을 받지 못하곤 해 다시 묻고, 없어도 되는 정보라 한 번의 시한은 짧게 둔다
        self._summaries = ThreadedCaller(
            name=f"{self.name}-next",
            timeout_seconds=timeout_seconds / 2,
            max_concurrency=max_concurrency,
            retry=replace(retry, attempts=3),
            retryable=retryable,
        )
        self._page = page
        self._summary = summary

    async def days(self, code: str) -> list[date]:
        return await self._pages.run(lambda: to_days(code, self._page(code, self._timeout)))

    async def next_events(self, code: str) -> NextEvents:
        # 인증값을 받는 동안 일봉과 함께 쓰는 락을 잡고, 한 번에 여러 주소를 부른다
        timeout = self._timeout / 4
        try:
            return await self._summaries.run(lambda: to_next_events(self._summary(code, timeout)))
        except ProviderError as error:
            if error.status == 404:  # 상장폐지된 회사는 발표 기록만 남아 있다
                return NextEvents()
            raise

    def close(self) -> None:
        self._pages.close()
        self._summaries.close()
