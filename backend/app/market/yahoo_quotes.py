"""야후 현재값·등락률 어댑터(ADR 0012, 0026). 여러 종목을 한 번의 요청(spark)으로 받는다.
미국 주식의 프리마켓과 애프터마켓에만, 그 종목들의 5분봉을 한 번 더 받아 시간외 가격을 붙인다."""

import asyncio
import logging
import math
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from app.market.fixed import PRICE_SCALE
from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.schemas import ExtendedQuote, Quote, Session
from app.market.session import Window, is_regular_close, last_trade, window_at
from app.market.threaded import ThreadedCaller
from app.market.yahoo_session import YahooResponseError, get, read_json, retryable

log = logging.getLogger(__name__)

SPARK_URL = "https://query1.finance.yahoo.com/v7/finance/spark"
MAX_CODES = 20  # 21개부터 400 으로 거절한다(ADR 0018)
NOT_FOUND = "No data found for spark symbols"
EXTENDED_TIMEOUT_SECONDS = 3.0  # 시간외 가격 때문에 기존 시세를 오래 기다리게 하지 않는다

Fetch = Callable[[tuple[str, ...], float, str], Any]  # 종목, 시한, 기간(range)
FetchExtended = Callable[[tuple[str, ...], float], Any]


def _spark(codes: tuple[str, ...], timeout: float, params: dict[str, str]) -> Any:
    response = get(SPARK_URL, {"symbols": ",".join(codes), **params}, timeout)
    if response.status_code == 404 and NOT_FOUND in response.text:
        return {"spark": {"result": []}}  # 모두 없는 종목이다. 장애가 아니다
    return read_json(response)


def fetch_quotes(codes: tuple[str, ...], timeout: float, period: str) -> Any:
    return _spark(codes, timeout, {"range": period, "interval": "1d"})


def fetch_extended(codes: tuple[str, ...], timeout: float) -> Any:
    return _spark(codes, timeout, {"range": "1d", "interval": "5m", "includePrePost": "true"})


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _scaled(code: str, price: float) -> float:
    scale = PRICE_SCALE.get(code)
    return round(price * scale, 6) if scale else price  # 8.141 * 100 이 814.1000000000001 이 된다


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


def _session(code: str, meta: Any, time: float, now: float) -> Session | None:
    """프리마켓과 애프터마켓은 시간외 거래를 봐야 알아 여기서는 None 이다"""
    window = window_at(code, meta, now)
    if window is None or window.session in ("pre", "post"):
        return None
    # 정규장 시각인데 거래가 없으면 휴장일이거나 첫 거래 전이다
    return window.session if window.holds(time) else "closed"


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
            price=_scaled(row["symbol"], price),
            change_rate=_change_rate(meta, time, now.timestamp()),
            at=datetime.fromtimestamp(time, UTC),
            session=_session(row["symbol"], meta, time, now.timestamp()),
        )
    except (LookupError, TypeError, AttributeError, ValueError, ArithmeticError, OSError):
        return None


def _rows(body: Any) -> list[Any]:
    rows = body.get("spark") if isinstance(body, dict) else None
    rows = rows.get("result") if isinstance(rows, dict) else None
    if not isinstance(rows, list):
        raise YahooResponseError("응답 모양이 다르다")
    return rows


def to_quotes(body: Any, now: datetime | None = None) -> dict[str, Quote]:
    """행 하나가 깨져도 그 종목만 뺀다"""
    now = now or datetime.now(UTC)
    return {quote.code: quote for row in _rows(body) if (quote := to_quote(row, now))}


def extended_windows(body: Any, quotes: dict[str, Quote], now: datetime) -> dict[str, Window]:
    """시간외 가격을 받을 종목: 지금이 프리마켓이나 애프터마켓이고, 받은 현재값이 정규장 종가다"""
    result: dict[str, Window] = {}
    for row in _rows(body):
        try:
            code, meta = row["symbol"], row["response"][0]["meta"]
        except (LookupError, TypeError):
            continue
        quote, window = quotes.get(code), window_at(code, meta, now.timestamp())
        if quote and window and is_regular_close(window, quote.at.timestamp()):
            result[code] = window
    return result


def with_extended(quote: Quote, window: Window, row: Any) -> Quote:
    """시간외 가격을 붙인다. 구간 안에 거래가 없으면 장 마감이다(휴장일에도 구간은 온다). 모양이 다르면 그대로 둔다"""
    try:
        response = row["response"][0]
        times = response.get("timestamp") or []
        closes = response["indicators"]["quote"][0].get("close") or []
        trade = last_trade(window, times, [_number(close) for close in closes])
        if trade is None:
            return quote.model_copy(update={"session": "closed"})
        at, price = trade
        extended = ExtendedQuote(
            price=price,
            change_rate=round(price / quote.price - 1, 6),
            at=datetime.fromtimestamp(at, UTC),
        )
        return quote.model_copy(update={"session": window.session, "extended": extended})
    except (LookupError, TypeError, AttributeError, ValueError, ArithmeticError, OSError):
        return quote


def to_closes(body: Any) -> dict[str, list[float]]:
    """날짜순 종가. 값이 빈 날은 건너뛴다(ADR 0012 의 빈 봉). 모양이 다른 행은 그 종목만 뺀다"""
    result: dict[str, list[float]] = {}
    for row in _rows(body):
        try:
            closes = row["response"][0]["indicators"]["quote"][0]["close"]
            code = row["symbol"]
            result[code] = [_scaled(code, c) for x in closes if (c := _number(x)) is not None]
        except (LookupError, TypeError):
            continue
    return result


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
        fetch_extended: FetchExtended = fetch_extended,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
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
        self._fetch_extended = fetch_extended
        self._now = now

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        def load() -> tuple[dict[str, Quote], dict[str, Window]]:
            now = self._now()
            body = self._fetch(tuple(codes), self._timeout, "1d")
            quotes = to_quotes(body, now)
            return quotes, extended_windows(body, quotes, now)

        quotes, windows = await self._caller.run(load)
        return quotes | await self._extended(quotes, windows) if windows else quotes

    async def _extended(
        self, quotes: dict[str, Quote], windows: dict[str, Window]
    ) -> dict[str, Quote]:
        """시간외 가격을 붙인 시세. 받지 못하면 비어 있어 기존 시세만 보인다"""

        def load() -> dict[str, Quote]:
            rows = _rows(self._fetch_extended(tuple(windows), self._timeout))
            return {
                code: with_extended(quotes[code], windows[code], row)
                for row in rows
                if isinstance(row, dict) and (code := row.get("symbol")) in windows
            }

        try:
            async with asyncio.timeout(EXTENDED_TIMEOUT_SECONDS):
                return await self._caller.run(load)
        except (ProviderError, TimeoutError) as error:
            log.warning("시간외 가격을 받지 못했다: %s", error or "timeout")
            return {}

    async def month_closes(self, codes: Sequence[str]) -> dict[str, list[float]]:
        def load() -> dict[str, list[float]]:
            return to_closes(self._fetch(tuple(codes), self._timeout, "1mo"))

        return await self._caller.run(load)

    def close(self) -> None:
        self._caller.close()
