"""yfinance 일봉 어댑터(ADR 0003). yfinance 는 동기 라이브러리라 스레드에서 돌리고, 동시 수·타임아웃·재시도를 여기서 건다."""

import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pandas as pd
import yfinance as yf

from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles
from app.market.threaded import ThreadedCaller

# yfinance 는 기본으로 오류를 로그만 남기고 빈 표를 돌려준다. 예외로 받아야 재시도·404 를 가를 수 있다
yf.config.debug.hide_exceptions = False

SATURDAY = 5

Fetch = Callable[[str, date, date, float], pd.DataFrame]


def fetch_history(code: str, start: date, end: date, timeout: float) -> pd.DataFrame:
    """end 는 yfinance 에서 제외라 하루 더한다. auto_adjust: 분할·배당을 반영한 수정주가.
    keepna: 기본값이면 거래량까지 0 인 빈 봉(지수)을 yfinance 가 미리 버려 빠진 날을 알 수 없다"""
    frame: pd.DataFrame = yf.Ticker(code).history(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        interval="1d",
        auto_adjust=True,
        actions=False,
        keepna=True,
        timeout=timeout,
    )
    return frame


def _number(value: Any) -> float | None:
    number = float(value)
    return number if math.isfinite(number) else None


def to_daily(frame: pd.DataFrame) -> DailyCandles:
    """인덱스는 거래소 시간대의 자정이라 .date 가 곧 현지 거래일이다. OHLC 가 비거나 무한대이거나 모두 0 인 행은
    봉으로 쓰지 않고(NaN 을 응답에 넣지 않는다) missing 에 날짜만 남긴다. 주말의 빈 행은 거래일이 아니라 뺀다(달러인덱스는 일요일마다 온다).
    같은 날짜가 겹치면(yfinance 가 장중 마지막 봉을 한 번 더 붙이는 경우) 값이 있는 마지막 행만 남긴다"""
    if frame.empty:
        return DailyCandles()
    days = pd.DatetimeIndex(frame.index).date
    volumes = frame["Volume"] if "Volume" in frame else pd.Series([None] * len(frame))
    candles: dict[date, Candle] = {}
    empty: set[date] = set()
    for day, *ohlc, volume in zip(
        days, frame["Open"], frame["High"], frame["Low"], frame["Close"], volumes, strict=True
    ):
        o, h, l, c = (_number(x) for x in ohlc)  # noqa: E741
        if o is None or h is None or l is None or c is None or not (o or h or l or c):
            empty.add(day)
            continue
        candles[day] = Candle(
            t=day, o=o, h=h, l=l, c=c, v=None if volume is None else _number(volume)
        )
    return DailyCandles(
        candles=[candles[day] for day in sorted(candles)],
        missing=sorted(day for day in empty - candles.keys() if day.weekday() < SATURDAY),
    )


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
        self._caller = ThreadedCaller(
            name=self.name,
            timeout_seconds=timeout_seconds * 2,
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=lambda error: classify(error) == "retry",
        )
        self._fetch = fetch

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        try:
            frame = await self._caller.run(self._fetch, code, start, end, self._timeout)
        except ProviderError:
            raise
        except Exception as error:  # 재시도하지 않는 예외: 종목이 없거나 그 기간에 봉이 없다
            if classify(error) == "not-found":
                raise CandlesNotFoundError(code) from None
            return DailyCandles()
        return to_daily(frame)

    def close(self) -> None:
        self._caller.close()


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
