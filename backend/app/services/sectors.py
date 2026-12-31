"""미국 업종 ETF 의 오늘 등락과 최근 흐름(ADR 0039)."""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime

import numpy as np
from pydantic import BaseModel, Field

from app.analysis.breadth import RSI_BARS
from app.analysis.indicators import Series, to_nullable
from app.analysis.sectors import strength
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError, CandleSource
from app.services.breadth import HOLIDAY_RETRY_SECONDS, last_weekday
from app.services.chart import to_calendar_days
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
CONCURRENCY = 2
RETRY_SECONDS = 300.0  # 실패하면 마지막 값을 주며 이만큼 다시 부르지 않는다


class SectorTrend(BaseModel):
    """비율은 0.01 = 1%. as_of 까지의 수정주가(분할·배당 반영) 종가로 계산하고, 봉이 모자라면 null"""

    code: str
    name: str
    relative_20: float | None = Field(description="20거래일 수익률에서 SPY 의 수익률을 뺀 것")
    relative_60: float | None
    rsi: float | None = Field(description="RSI(14)")
    from_average: float | None = Field(description="50일 이동평균에서 떨어진 비율")


class Sector(SectorTrend):
    change_rate: float | None = Field(description="지금 값의 전 거래일 종가 대비. 모르면 null")


class MarketSectors(BaseModel):
    """업종 ETF 기준의 참고값이다.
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
        source: CandleSource,
        quotes: QuoteService,
        cache: TtlCache[date, Trends | ProviderError],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._quotes = quotes
        self._cache = cache
        self._now = now
        self._last: Trends | None = None
        self._refreshing = asyncio.Lock()
        # 제공처의 스레드 풀에서 기다리는 시간은 시한에 든다. 차례가 온 것만 넘긴다
        self._slots = asyncio.Semaphore(CONCURRENCY)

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
        """기준일이 될 거래일마다 한 번만 받는다"""
        today = exchange_today(BASE, self._now())
        target = last_weekday(today)
        async with self._refreshing:  # 함께 온 요청은 한 번 받은 것을 나눠 쓴다
            result = self._cache.get(target) or await self._refresh(today, target)
        if isinstance(result, ProviderError):
            raise ProviderError(str(result))
        return result

    async def _refresh(self, today: date, target: date) -> Trends | ProviderError:
        try:
            self._last = to_trends(await self._load(today))
        except (ProviderError, CandlesNotFoundError) as error:
            log.warning("업종 표를 계산하지 못했다: %s", error)
            result = self._last or ProviderError("업종 표에 쓸 시세를 받지 못했다")
            self._cache.set(target, result, ttl_seconds=RETRY_SECONDS)
            return result
        # 새 거래일이 없으면 휴장일이거나 제공처가 늦는 것이다
        late = self._last[0] < target
        self._cache.set(target, self._last, ttl_seconds=HOLIDAY_RETRY_SECONDS if late else None)
        return self._last

    async def _load(self, today: date) -> dict[str, dict[date, float]]:
        start = today - to_calendar_days(RSI_BARS)

        async def closes(code: str) -> dict[date, float]:
            async with self._slots:
                daily = await self._source.daily(code, start, today)
            return {candle.t: candle.c for candle in daily.candles if candle.t < today}

        try:
            async with asyncio.TaskGroup() as group:  # 하나가 실패하면 나머지는 부르지 않는다
                tasks = {code: group.create_task(closes(code)) for code in (*SECTORS, BASE)}
        except ExceptionGroup as errors:
            raise errors.exceptions[0] from None
        return {code: task.result() for code, task in tasks.items()}


def to_trends(closes: dict[str, dict[date, float]]) -> Trends:
    """모든 ETF 에 종가가 있는 날만 쓴다. 하루 늦게 오는 ETF 가 있어도 같은 날끼리 견준다"""
    days = sorted(set.intersection(*map(set, closes.values())))
    if not days:
        raise ProviderError("모든 ETF 에 종가가 있는 날이 없다")

    def series(code: str) -> Series:
        return np.array([closes[code][day] for day in days], dtype=np.float64)

    def trend(code: str, name: str) -> SectorTrend:
        s = strength(series(code), series(BASE))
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
    return days[-1], trends
