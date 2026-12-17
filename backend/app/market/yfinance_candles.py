"""yfinance 일봉 어댑터(ADR 0003). yfinance 는 동기 라이브러리라 스레드에서 돌리고, 동시 수·타임아웃·재시도를 여기서 건다."""

import asyncio
import logging
import math
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any

import pandas as pd
import yfinance as yf

from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle

log = logging.getLogger(__name__)

# yfinance 는 기본으로 오류를 로그만 남기고 빈 표를 돌려준다. 예외로 받아야 재시도·404 를 가를 수 있다
yf.config.debug.hide_exceptions = False

Fetch = Callable[[str, date, date, float], pd.DataFrame]


def fetch_history(code: str, start: date, end: date, timeout: float) -> pd.DataFrame:
    """end 는 yfinance 에서 제외라 하루 더한다. auto_adjust: 분할·배당을 반영한 수정주가"""
    frame: pd.DataFrame = yf.Ticker(code).history(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        interval="1d",
        auto_adjust=True,
        actions=False,
        timeout=timeout,
    )
    return frame


def _number(value: Any) -> float | None:
    number = float(value)
    return number if math.isfinite(number) else None


def to_candles(frame: pd.DataFrame) -> list[Candle]:
    """인덱스는 거래소 시간대의 자정이라 .date 가 곧 현지 거래일이다. OHLC 가 비거나 무한대인 행은 버린다(NaN 을 응답에 넣지 않는다).
    날짜 오름차순으로 돌려주고, 같은 날짜가 겹치면(yfinance 가 장중 마지막 봉을 한 번 더 붙이는 경우) 마지막 행만 남긴다"""
    if frame.empty:
        return []
    days = pd.DatetimeIndex(frame.index).date
    volumes = frame["Volume"] if "Volume" in frame else pd.Series([None] * len(frame))
    candles: dict[date, Candle] = {}
    for day, *ohlc, volume in zip(
        days, frame["Open"], frame["High"], frame["Low"], frame["Close"], volumes, strict=True
    ):
        o, h, l, c = (_number(x) for x in ohlc)  # noqa: E741
        if o is None or h is None or l is None or c is None:
            continue
        candles[day] = Candle(
            t=day, o=o, h=h, l=l, c=c, v=None if volume is None else _number(volume)
        )
    return [candles[day] for day in sorted(candles)]


class YFinanceCandles:
    name = "yfinance"

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 4,
        retry: RetryPolicy = DEFAULT_RETRY,
        fetch: Fetch = fetch_history,
    ) -> None:
        self._timeout = timeout_seconds
        # 기다림을 끊어도 스레드는 끝까지 돈다. 전용 풀로 실제로 도는 호출 수를 묶는다(세마포어만으로는 타임아웃 뒤 스레드가 쌓인다)
        self._pool = ThreadPoolExecutor(max_workers=max_concurrency, thread_name_prefix="yfinance")
        self._retry = retry
        self._fetch = fetch

    async def daily(self, code: str, start: date, end: date) -> list[Candle]:
        last = "unknown"
        for attempt in range(self._retry.attempts):
            try:
                # 스레드는 취소되지 않으므로 기다림만 끊는다. 풀이 차 있으면 기다리는 시간도 시한에 든다
                loop = asyncio.get_running_loop()
                frame = await asyncio.wait_for(
                    loop.run_in_executor(self._pool, self._fetch, code, start, end, self._timeout),
                    self._timeout * 2,
                )
            except TimeoutError:
                last = "timeout"
            except Exception as error:  # yfinance 는 제공처 오류를 여러 예외 타입으로 던진다
                verdict = classify(error)
                if verdict == "not-found":
                    raise CandlesNotFoundError(code) from None
                if verdict == "empty":
                    return []
                last = type(error).__name__
            else:
                return to_candles(frame)
            if attempt + 1 < self._retry.attempts:
                await asyncio.sleep(self._retry.delay(attempt))
        log.warning("yfinance 일봉 실패(%s, %d회 시도)", last, self._retry.attempts)
        raise ProviderError(f"yfinance: {last}")

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


def classify(error: Exception) -> str:
    """yfinance 예외 → not-found(404) | empty(종목은 있고 그 기간에 봉이 없다) | retry

    - YFTzMissingError·YFTickerMissingError: 종목 자체가 없다
    - YFPricesMissingError: 시간대(=종목)는 찾았는데 그 기간 봉이 없다(주말·휴장만 고른 기간).
      다만 yfinance 는 Yahoo 오류 응답(crumb 실패 등)에도 이 예외를 던져 장애와 구별되지 않는다 → 빈 결과는 캐시하지 않는다(ChartService)
    - HTTP 404: 없음. 401 은 쿠키·crumb 인증 실패(일시 장애)에도 오므로 재시도하고, 끝내 실패하면 502 로 둔다
      (없는 종목을 장애로 보이는 편이 장애를 "없는 종목"으로 보이는 것보다 낫다. 없는 티커는 보통 YFTzMissingError 로 온다)
    """
    name = type(error).__name__
    if name in ("YFTzMissingError", "YFTickerMissingError"):
        return "not-found"
    if name == "YFPricesMissingError":
        return "empty"
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status == 404:
        return "not-found"
    return "retry"
