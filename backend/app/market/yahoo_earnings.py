"""실적 발표일(ADR 0032). 야후의 실적 달력 웹페이지에서 읽는다. 다음 발표일이 예상인지는 따로 묻는다.

yfinance 의 get_earnings_dates 는 쓰지 않는다. HTTP 상태를 보지 않아 오류 페이지와 발표일이 없는 종목을 구별할 수
없고, 시한을 받지 않으며, 받은 페이지를 프로세스가 끝날 때까지 기억한다."""

import logging
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.market.calendar import exchange_today, exchange_zone
from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.schemas import EarningsDates
from app.market.threaded import ThreadedCaller
from app.market.yahoo_session import (
    YahooResponseError,
    get,
    get_authorized,
    read_json,
    read_text,
    retryable,
)

log = logging.getLogger(__name__)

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


def to_confirmed(body: Any) -> list[date]:
    """회사가 확정한 다음 발표일. 예상이거나 모르면 비운다"""
    try:
        earnings = body["quoteSummary"]["result"][0]["calendarEvents"]["earnings"]
        if earnings["isEarningsDateEstimate"] is not False:
            return []
        return [datetime.fromtimestamp(time, UTC).date() for time in earnings["earningsDate"]]
    except (LookupError, TypeError, ValueError, OverflowError, OSError) as error:
        raise YahooResponseError("다음 발표 정보의 모양이 다르다") from error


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
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._timeout = timeout_seconds
        self._pages = ThreadedCaller(
            name=self.name,
            timeout_seconds=timeout_seconds * 2,  # 풀이 차서 기다리는 시간까지
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=retryable,
        )
        # 없어도 되는 정보라 한 번만, 오래 기다리지 않고 묻는다
        self._summaries = ThreadedCaller(
            name=f"{self.name}-next",
            timeout_seconds=timeout_seconds,
            max_concurrency=max_concurrency,
            retry=RetryPolicy(attempts=1),
            retryable=retryable,
        )
        self._page = page
        self._summary = summary
        self._now = now

    async def dates(self, code: str) -> EarningsDates:
        days = await self._pages.run(lambda: to_days(code, self._page(code, self._timeout)))
        coming = bool(days) and days[-1] >= exchange_today(code, self._now())
        return EarningsDates(days=days, confirmed=await self._confirmed(code) if coming else [])

    async def _confirmed(self, code: str) -> list[date]:
        # 인증값을 받는 동안 일봉과 함께 쓰는 락을 잡고, 한 번에 여러 주소를 부른다
        timeout = self._timeout / 4
        try:
            return await self._summaries.run(lambda: to_confirmed(self._summary(code, timeout)))
        except ProviderError as error:  # 발표일은 받았으니 예상으로 둔다
            log.warning("다음 실적 발표 정보를 받지 못했다: %s", error)
            return []

    def close(self) -> None:
        self._pages.close()
        self._summaries.close()
