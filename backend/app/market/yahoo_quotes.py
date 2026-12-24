"""야후 현재값·등락률 어댑터(ADR 0012). 여러 종목을 한 번의 요청(spark)으로 받는다.

야후는 일반 HTTP 클라이언트를 429 로 거절해 yfinance 의 세션(내부 클래스 YfData)으로 부른다 — 이 파일에서만 쓴다."""

import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from yfinance.data import YfData

from app.market.http import DEFAULT_RETRY, RetryPolicy
from app.market.schemas import Quote
from app.market.threaded import ThreadedCaller

SPARK_URL = "https://query1.finance.yahoo.com/v7/finance/spark"
MAX_CODES = 20  # 21개부터 400 으로 거절한다(ADR 0018)
NOT_FOUND = "No data found for spark symbols"

Fetch = Callable[[tuple[str, ...], float], Any]


class QuoteResponseError(Exception):
    """응답이 오류이거나 모양이 다르다. 일시적일 수 있어 재시도한다"""


def fetch_quotes(codes: tuple[str, ...], timeout: float) -> Any:
    params = {"symbols": ",".join(codes), "range": "1d", "interval": "1d"}
    response = YfData().get(SPARK_URL, params=params, timeout=timeout)
    if response.status_code == 404 and NOT_FOUND in response.text:
        # 모두 없는 종목이다. 장애가 아니라 재시도하지 않는다. YfData 는 오류 응답이면 쿠키를 바꿔 스스로 한 번
        # 더 부르지만, crumb 없이도 되는 주소(spark·일봉)만 써서 다른 호출은 막히지 않는다
        return {"spark": {"result": []}}
    if response.status_code != 200:  # YfData 는 429 말고는 오류 응답을 그대로 돌려준다
        raise QuoteResponseError(f"HTTP {response.status_code}")
    return response.json()


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def to_quote(row: Any) -> Quote | None:
    """현재값이나 시각이 없거나 모양이 다른 행은 None. 등락은 등락률만 읽는다 — 전일 종가(chartPreviousClose)는
    하루 더 앞의 종가일 때가 있다(ADR 0012)"""
    try:
        meta = row["response"][0]["meta"]
        price = _number(meta.get("regularMarketPrice"))
        time = _number(meta.get("regularMarketTime"))
        percent = _number(meta.get("regularMarketChangePercent"))
        if price is None or time is None:
            return None
        return Quote(
            code=row["symbol"],
            price=price,
            change_rate=None if percent is None or percent <= -100 else percent / 100,
            at=datetime.fromtimestamp(time, UTC),
        )
    except (LookupError, TypeError, AttributeError, ValueError, ArithmeticError, OSError):
        return None


def to_quotes(body: Any) -> dict[str, Quote]:
    """행 하나가 깨져도 그 종목만 뺀다"""
    rows = body.get("spark") if isinstance(body, dict) else None
    rows = rows.get("result") if isinstance(rows, dict) else None
    if not isinstance(rows, list):
        raise QuoteResponseError("응답 모양이 다르다")
    return {quote.code: quote for row in rows if (quote := to_quote(row))}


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
            timeout_seconds=timeout_seconds * 2,  # 첫 호출은 yfinance 가 쿠키를 먼저 받는다
            max_concurrency=max_concurrency,
            retry=retry,
        )
        self._fetch = fetch

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        def load() -> dict[str, Quote]:
            return to_quotes(self._fetch(tuple(codes), self._timeout))

        return await self._caller.run(load)

    def close(self) -> None:
        self._caller.close()
