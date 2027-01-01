"""야후 spark 로 여러 종목의 2년 일별 종가를 한 번에 받는다(ADR 0039). 분할은 반영되고 배당은 반영되지 않은 값이다."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from app.market.calendar import exchange_zone
from app.market.http import DEFAULT_RETRY, RetryPolicy
from app.market.threaded import ThreadedCaller
from app.market.yahoo_quotes import MAX_CODES, Fetch, _number, _rows, fetch_quotes
from app.market.yahoo_session import retryable

PERIOD = "2y"  # 1y 는 월요일이면 지난 금요일까지의 52주를 다 덮지 못한다


def to_dated_closes(body: Any) -> dict[str, dict[date, float]]:
    """거래소 현지 날짜 → 종가. 값이 빈 날은 뺀다. 모양이 다른 행은 그 종목만 뺀다"""
    result: dict[str, dict[date, float]] = {}
    for row in _rows(body):
        try:
            code, response = row["symbol"], row["response"][0]
            zone = exchange_zone(code)
            closes = zip(
                response["timestamp"], response["indicators"]["quote"][0]["close"], strict=True
            )
            result[code] = {
                datetime.fromtimestamp(time, zone).date(): price
                for time, close in closes
                if (price := _number(close)) is not None and price > 0
            }
        except (LookupError, TypeError, AttributeError, ValueError, OSError, OverflowError):
            continue
    return result


class YahooCloses:
    name = "yahoo-spark"
    max_codes = MAX_CODES

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 2,
        retry: RetryPolicy = DEFAULT_RETRY,
        fetch: Fetch = fetch_quotes,
    ) -> None:
        self._timeout = timeout_seconds
        self._caller = ThreadedCaller(
            name=self.name,
            timeout_seconds=timeout_seconds * 2,  # 풀이 차서 기다리는 시간까지
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=retryable,
        )
        self._fetch = fetch

    async def daily_closes(self, codes: Sequence[str]) -> dict[str, dict[date, float]]:
        def load() -> dict[str, dict[date, float]]:
            return to_dated_closes(self._fetch(tuple(codes), self._timeout, PERIOD))

        return await self._caller.run(load)

    def close(self) -> None:
        self._caller.close()
