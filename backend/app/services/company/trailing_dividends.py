"""여러 종목의 최근 1년 배당금(한 주 기준, 세전). 보유 종목의 1년 배당에 쓴다(phase11-ui.md 11-18).

차트의 전체 이력을 쓰지 않는다: 종목이 많으면 차트가 받아 둔 일봉을 캐시에서 밀어낸다. 값의 뜻은 차트의 배당과 같다."""

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import date

from pydantic import BaseModel, Field

from app.analysis.dividends import trailing_year
from app.analysis.periods import months_before
from app.core.cache import TtlCache
from app.market.calendar import is_crypto
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError, CandleSource

log = logging.getLogger(__name__)

FETCH_MONTHS = 24  # 거래가 멈춘 종목도 마지막 봉까지 1년이 들게 넉넉히 받는다
RETRY_SECONDS = 300.0  # 받지 못한 종목은 이만큼 다시 부르지 않는다. 없는 종목과 구별하지 못한다


class TrailingDividend(BaseModel):
    code: str
    trailing: float | None = Field(
        description="마지막 봉까지 1년 동안의 합. 배당이 없으면 0, 없는 종목이거나 받지 못했으면 null"
    )


class TrailingDividends(BaseModel):
    source: str
    items: list[TrailingDividend]


class TrailingDividendService:
    """곁들이는 값이라 제공처가 실패해도 오류로 알리지 않고 그 종목만 비운다"""

    def __init__(
        self,
        source: CandleSource,
        cache: TtlCache[str, TrailingDividend],
        *,
        concurrency: int,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._source = source
        self._cache = cache
        self._today = today
        self._refreshing = asyncio.Lock()
        # 제공처의 스레드 풀에서 기다리는 시간은 시한에 든다. 차례가 온 것만 넘긴다
        self._slots = asyncio.Semaphore(concurrency)

    async def trailing(self, codes: Sequence[str]) -> TrailingDividends:
        """codes 는 중복 없는 대문자 코드"""
        items = self._cached(codes)
        if len(items) < len(codes):
            async with self._refreshing:  # 기다린 요청은 앞 요청이 받은 것을 쓴다
                items |= self._cached([c for c in codes if c not in items])
                missing = [c for c in codes if c not in items]
                loaded = await asyncio.gather(*map(self._load, missing))
                items |= {item.code: item for item in loaded}
        return TrailingDividends(source=self._source.name, items=[items[c] for c in codes])

    def _cached(self, codes: Sequence[str]) -> dict[str, TrailingDividend]:
        return {code: item for code in codes if (item := self._cache.get(code))}

    async def _load(self, code: str) -> TrailingDividend:
        item = TrailingDividend(code=code, trailing=await self._sum(code))
        self._cache.set(code, item, ttl_seconds=RETRY_SECONDS if item.trailing is None else None)
        return item

    async def _sum(self, code: str) -> float | None:
        if is_crypto(code):
            return 0.0
        today = self._today()
        start = months_before(today, FETCH_MONTHS)
        try:
            async with self._slots:
                daily = await self._source.daily(code, start, today)
        except CandlesNotFoundError:
            return None
        except ProviderError as error:
            log.warning("최근 1년 배당을 받지 못했다: %s", error)
            return None
        # 마지막 봉이 오래돼 1년이 다 들지 않으면 일부만 더하지 않는다
        if not daily.candles or months_before(last := daily.candles[-1].t, 12) < start:
            return None
        paid = trailing_year([(d.t, d.amount) for d in daily.dividends], last)
        return round(sum(amount for _, amount in paid), 6)
