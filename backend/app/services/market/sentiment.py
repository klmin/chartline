"""시장 심리 게이지를 일봉으로 계산해 준다(ADR 0029, 0047)."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

from app.analysis import sentiment
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.services.chart.chart import ChartService, to_calendar_days

log = logging.getLogger(__name__)

MarketKey = Literal["us", "kr"]
GAUGES: dict[MarketKey, sentiment.Gauge] = {"us": sentiment.US, "kr": sentiment.KOREA}

WEEK_BARS, MONTH_BARS = 5, 21
RETRY_SECONDS = 300.0  # 실패하면 마지막 값을 주며 이만큼 다시 부르지 않는다
FIRST_RETRY_SECONDS = 60.0  # 줄 값이 없을 때


class SentimentFactor(BaseModel):
    name: str
    basis: str = Field(description="value 가 무엇인지")
    value: float = Field(description="비율(0.01 = 1%)")
    score: float = Field(description="최근 1년(252거래일) 중 위치. 0 공포 ~ 10 탐욕")


class MarketSentiment(BaseModel):
    """매매 신호가 아닌 참고값이다. as_of 는 계산에 쓴 마지막 봉(확정된 봉만 쓴다)"""

    source: str
    as_of: date
    score: float = Field(description="factors 의 score 평균")
    week_ago: float
    month_ago: float
    factors: list[SentimentFactor]


class SentimentService:
    def __init__(
        self,
        charts: ChartService,
        cache: TtlCache[str, MarketSentiment | ProviderError],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._charts = charts
        self._cache = cache
        self._now = now
        self._last: dict[MarketKey, MarketSentiment] = {}
        self._refreshing: defaultdict[MarketKey, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def current(self, market: MarketKey = "us") -> MarketSentiment:
        """새로 받지 못하면 마지막 값(as_of 가 함께 보인다)을 준다. 그것도 없으면 ProviderError"""
        async with self._refreshing[market]:  # 함께 온 요청은 한 번 받은 것을 나눠 쓴다
            result = self._cache.get(market) or await self._refresh(market)
        if isinstance(result, ProviderError):
            raise ProviderError(str(result))
        return result

    async def _refresh(self, market: MarketKey) -> MarketSentiment | ProviderError:
        """실패도 잠시 기억한다 — 기다리던 요청이 차례로 여러 종목을 다시 부르지 않게"""
        last = self._last.get(market)
        try:
            result = self._last[market] = await self._compute(GAUGES[market])
        except (ProviderError, CandlesNotFoundError) as error:
            log.warning("심리 게이지(%s)를 계산하지 못했다: %s", market, error)
            failed = last or ProviderError("심리 게이지에 쓸 시세를 받지 못했다")
            ttl = RETRY_SECONDS if last else FIRST_RETRY_SECONDS
            self._cache.set(market, failed, ttl_seconds=ttl)
            return failed
        self._cache.set(market, result)
        return result

    async def _compute(self, gauge: sentiment.Gauge) -> MarketSentiment:
        # 거래소마다 오늘이 다르다. 아직 끝나지 않은 봉을 종목마다 뺀다
        todays = {code: exchange_today(code, self._now()) for code in gauge.symbols}
        start = min(todays.values()) - to_calendar_days(sentiment.MIN_BARS + MONTH_BARS)
        histories = await asyncio.gather(
            *(self._charts.candles(code, start, today) for code, today in todays.items())
        )
        closes = [
            {c.t: c.c for c in history.candles if c.t < today}
            for history, today in zip(histories, todays.values(), strict=True)
        ]
        days = sorted(set.intersection(*(set(close) for close in closes)))  # 모두 봉이 있는 날만
        if len(days) < sentiment.MIN_BARS + MONTH_BARS:
            raise ProviderError(f"심리 게이지에 쓸 봉이 모자라다: {len(days)}")
        parts = gauge.factors(
            {
                code: np.array([close[day] for day in days], dtype=np.float64)
                for code, close in zip(gauge.symbols, closes, strict=True)
            }
        )
        total = sentiment.total_score(parts)
        return MarketSentiment(
            source=self._charts.source,
            as_of=days[-1],
            score=round(float(total[-1]), 1),
            week_ago=round(float(total[-1 - WEEK_BARS]), 1),
            month_ago=round(float(total[-1 - MONTH_BARS]), 1),
            factors=[
                SentimentFactor(
                    name=part.name,
                    basis=part.basis,
                    value=round(float(part.value[-1]), 6),
                    score=round(float(part.score[-1]), 1),
                )
                for part in parts
            ],
        )
