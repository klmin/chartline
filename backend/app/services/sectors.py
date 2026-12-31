"""미국 업종 ETF 의 오늘 등락과 최근 흐름(ADR 0039)."""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime

import numpy as np
from pydantic import BaseModel, Field

from app.analysis.indicators import to_nullable
from app.analysis.sectors import strength
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import DailyClosesSource
from app.services.quotes import QuoteService

log = logging.getLogger(__name__)

BASE = "SPY"
SECTORS = {
    "XLK": "기술",
    "XLF": "금융",
    "XLV": "헬스케어",
    "XLY": "경기소비재",
    "XLP": "필수소비재",
    "XLE": "에너지",
    "XLI": "산업재",
    "XLB": "소재",
    "XLU": "유틸리티",
    "XLRE": "부동산",
    "XLC": "커뮤니케이션",
}
RETRY_SECONDS = 300.0  # 실패하면 마지막 값을 주며 이만큼 다시 부르지 않는다


class SectorTrend(BaseModel):
    """비율은 0.01 = 1%. as_of 까지의 종가로 계산하고, 봉이 모자라면 null"""

    code: str
    name: str
    relative_20: float | None = Field(description="20거래일 수익률에서 SPY 의 수익률을 뺀 것")
    relative_60: float | None
    rsi: float | None = Field(description="RSI(14)")
    from_average: float | None = Field(description="50일 이동평균에서 떨어진 비율")


class Sector(SectorTrend):
    change_rate: float | None = Field(description="지금 값의 전 거래일 종가 대비. 모르면 null")


class MarketSectors(BaseModel):
    """업종 ETF 기준의 참고값이다. 분할만 반영하고 배당은 반영하지 않은 종가로 계산한다.
    20일 상대 수익률이 높은 순. quoted_at 은 change_rate 가운데 가장 최근 시각"""

    source: str
    as_of: date
    quoted_at: datetime | None
    base_change_rate: float | None = Field(description="SPY 의 change_rate")
    items: list[Sector]


Trends = tuple[date, list[SectorTrend]]


class SectorService:
    def __init__(
        self,
        source: DailyClosesSource,
        quotes: QuoteService,
        cache: TtlCache[str, Trends | ProviderError],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._quotes = quotes
        self._cache = cache
        self._now = now
        self._last: Trends | None = None
        self._refreshing = asyncio.Lock()

    async def current(self) -> MarketSectors:
        """흐름을 새로 받지 못하면 마지막 값(as_of 가 함께 보인다)을 준다. 그것도 없으면 ProviderError.
        오늘 등락만 받지 못하면 그 칸만 비운다"""
        (as_of, trends), changes = await asyncio.gather(self._trends(), self._changes())
        times = [at for _, at in changes.values()]
        rates = {code: rate for code, (rate, _) in changes.items()}
        return MarketSectors(
            source=self._source.name,
            as_of=as_of,
            quoted_at=max(times, default=None),
            base_change_rate=rates.get(BASE),
            items=[Sector(**vars(trend), change_rate=rates.get(trend.code)) for trend in trends],
        )

    async def _changes(self) -> dict[str, tuple[float | None, datetime]]:
        try:
            quotes = await self._quotes.quotes([*SECTORS, BASE])
        except ProviderError:
            return {}
        return {
            item.code: (item.quote.change_rate, item.quote.at)
            for item in quotes.items
            if item.quote and isinstance(item.quote.at, datetime)
        }

    async def _trends(self) -> Trends:
        async with self._refreshing:  # 함께 온 요청은 한 번 받은 것을 나눠 쓴다
            result = self._cache.get("sectors") or await self._refresh()
        if isinstance(result, ProviderError):
            raise ProviderError(str(result))
        return result

    async def _refresh(self) -> Trends | ProviderError:
        try:
            self._last = to_trends(
                await self._source.daily_closes([*SECTORS, BASE]),
                exchange_today(BASE, self._now()),
            )
        except ProviderError as error:
            log.warning("업종 표를 계산하지 못했다: %s", error)
            result = self._last or error
            self._cache.set("sectors", result, ttl_seconds=RETRY_SECONDS)
            return result
        self._cache.set("sectors", self._last)
        return self._last


def to_trends(closes: dict[str, dict[date, float]], today: date) -> Trends:
    """모든 ETF 에 종가가 있는 마지막 날을 기준일로 삼는다. 하루 늦게 오는 ETF 가 있어도 같은 날끼리 견준다"""
    absent = [code for code in (*SECTORS, BASE) if not closes.get(code)]
    if absent:
        raise ProviderError(f"받지 못한 ETF: {', '.join(absent)}")
    shared = set.intersection(*(set(closes[code]) for code in (*SECTORS, BASE)))
    as_of = max((day for day in shared if day < today), default=None)
    if as_of is None:
        raise ProviderError("모든 ETF 에 종가가 있는 날이 없다")

    def trend(code: str, name: str) -> SectorTrend:
        s = strength(closes[code], closes[BASE], as_of)
        values = to_nullable(np.array([s.relative_20, s.relative_60, s.rsi, s.from_average]))
        relative_20, relative_60, rsi, from_average = values
        return SectorTrend(
            code=code,
            name=name,
            relative_20=relative_20,
            relative_60=relative_60,
            rsi=rsi,
            from_average=from_average,
        )

    trends = [trend(code, name) for code, name in SECTORS.items()]
    trends.sort(key=lambda t: -2.0 if t.relative_20 is None else t.relative_20, reverse=True)
    return as_of, trends
