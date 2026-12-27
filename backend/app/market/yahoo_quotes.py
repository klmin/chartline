"""야후 현재값·등락률 어댑터(ADR 0012, 0026). 여러 종목을 한 번의 요청(spark)으로 받는다."""

import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from app.market.http import DEFAULT_RETRY, RetryPolicy
from app.market.schemas import Quote
from app.market.threaded import ThreadedCaller
from app.market.yahoo_session import YahooResponseError, get, read_json, retryable

SPARK_URL = "https://query1.finance.yahoo.com/v7/finance/spark"
MAX_CODES = 20  # 21개부터 400 으로 거절한다(ADR 0018)
NOT_FOUND = "No data found for spark symbols"

Fetch = Callable[[tuple[str, ...], float], Any]


def fetch_quotes(codes: tuple[str, ...], timeout: float) -> Any:
    params = {"symbols": ",".join(codes), "range": "1d", "interval": "1d"}
    response = get(SPARK_URL, params, timeout)
    if response.status_code == 404 and NOT_FOUND in response.text:
        return {"spark": {"result": []}}  # 모두 없는 종목이다. 장애가 아니다
    return read_json(response)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _session_start(meta: Any) -> float | None:
    try:
        return _number(meta["currentTradingPeriod"]["regular"]["start"])
    except (LookupError, TypeError):
        return None


def _change_rate(meta: Any, time: float, now: float) -> float | None:
    """모르면 None. 장 시작 뒤 새 시세가 없는데 등락이 0 이면 야후가 전일 종가를 현재값으로 바꿔 둔 것이라
    보합과 구별할 수 없다(ADR 0026)"""
    percent = _number(meta.get("regularMarketChangePercent"))
    if percent is None or percent <= -100:
        return None
    start = _session_start(meta)
    if percent == 0 and start is not None and time < start <= now:
        return None
    return percent / 100


def to_quote(row: Any, now: datetime) -> Quote | None:
    """현재값이나 시각이 없거나 모양이 다른 행은 None. 등락은 등락률만 읽는다 — 전일 종가(chartPreviousClose)는
    하루 더 앞의 종가일 때가 있다(ADR 0012)"""
    try:
        meta = row["response"][0]["meta"]
        price = _number(meta.get("regularMarketPrice"))
        time = _number(meta.get("regularMarketTime"))
        if price is None or time is None:
            return None
        return Quote(
            code=row["symbol"],
            price=price,
            change_rate=_change_rate(meta, time, now.timestamp()),
            at=datetime.fromtimestamp(time, UTC),
        )
    except (LookupError, TypeError, AttributeError, ValueError, ArithmeticError, OSError):
        return None


def to_quotes(body: Any, now: datetime | None = None) -> dict[str, Quote]:
    """행 하나가 깨져도 그 종목만 뺀다"""
    rows = body.get("spark") if isinstance(body, dict) else None
    rows = rows.get("result") if isinstance(rows, dict) else None
    if not isinstance(rows, list):
        raise YahooResponseError("응답 모양이 다르다")
    now = now or datetime.now(UTC)
    return {quote.code: quote for row in rows if (quote := to_quote(row, now))}


class YahooQuotes:
    name = "yahoo-quote"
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

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        def load() -> dict[str, Quote]:
            return to_quotes(self._fetch(tuple(codes), self._timeout))

        return await self._caller.run(load)

    def close(self) -> None:
        self._caller.close()
