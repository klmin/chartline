"""야후의 분봉 어댑터(ADR 0051). 화면에 보이기만 하고 지표나 금액선을 계산하지 않아 수정주가로 바꾸지 않는다."""

import math
from collections.abc import Callable
from datetime import UTC, datetime

import pandas as pd
import yfinance as yf

from app.market.calendar import is_crypto
from app.market.fixed import PRICE_SCALE
from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.port import CandlesNotFoundError
from app.market.schemas import MinuteBar
from app.market.threaded import ThreadedCaller
from app.market.yfinance_candles import classify

Fetch = Callable[[str, str, int, float], pd.DataFrame]


def fetch_minutes(code: str, period: str, minutes: int, timeout: float) -> pd.DataFrame:
    frame: pd.DataFrame = yf.Ticker(code).history(
        period=period, interval=f"{minutes}m", auto_adjust=False, prepost=False, timeout=timeout
    )
    return frame


def to_bars(frame: pd.DataFrame, *, scale: int = 1, volumes: bool = True) -> list[MinuteBar]:
    """인덱스는 거래소 시간대의 봉 시작 시각이다. 가격이 비거나 0 인 봉은 뺀다.
    같은 시각이 겹치면(장중 마지막 봉을 한 번 더 붙이는 경우) 마지막 것만 남긴다"""
    if frame.empty:
        return []
    bars: dict[datetime, MinuteBar] = {}  # 서머타임이 끝날 때 현지 시각은 겹친다
    columns = (frame[name] for name in ("Open", "High", "Low", "Close", "Volume"))
    for at, *values in zip(pd.DatetimeIndex(frame.index).to_pydatetime(), *columns, strict=True):
        o, h, l, c, v = (float(x) if math.isfinite(float(x)) else None for x in values)  # noqa: E741
        if o and h and l and c:
            o, h, l, c = (price * scale for price in (o, h, l, c))  # noqa: E741
            bars[at.astimezone(UTC)] = MinuteBar(t=at, o=o, h=h, l=l, c=c, v=v if volumes else None)
    return [bars[at] for at in sorted(bars)]


class YFinanceMinutes:
    name = "yfinance"

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 2,
        retry: RetryPolicy = DEFAULT_RETRY,
        fetch: Fetch = fetch_minutes,
    ) -> None:
        self._timeout = timeout_seconds
        self._caller = ThreadedCaller(
            name="yfinance-minutes",
            timeout_seconds=timeout_seconds * 2,
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=lambda error: classify(error) == "retry",
        )
        self._fetch = fetch

    async def bars(self, code: str, period: str, minutes: int) -> list[MinuteBar]:
        try:
            frame = await self._caller.run(self._fetch, code, period, minutes, self._timeout)
        except ProviderError:
            raise
        except Exception as error:  # 재시도하지 않는 예외: 종목이 없거나 그 기간에 봉이 없다
            if classify(error) == "not-found":
                raise CandlesNotFoundError(code) from None
            return []
        # 코인의 분봉 거래량은 금액이고 빈 봉이 많아 쓰지 않는다
        return to_bars(frame, scale=PRICE_SCALE.get(code, 1), volumes=not is_crypto(code))

    def close(self) -> None:
        self._caller.close()
