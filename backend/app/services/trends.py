"""시황판·관심종목 카드의 작은 추세선에 쓰는 최근 한 달 종가(phase11-ui.md 11-12)."""

import asyncio
import logging
from collections.abc import Sequence
from itertools import batched

from pydantic import BaseModel

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.port import TrendSource

log = logging.getLogger(__name__)

RETRY_SECONDS = 300.0  # 받지 못한 종목은 이만큼 다시 부르지 않는다. 없는 종목과 구별하지 못한다


class Trend(BaseModel):
    """closes 는 날짜순이다. 없는 종목이거나 받지 못했으면 비어 있다"""

    code: str
    closes: list[float]


class Trends(BaseModel):
    source: str
    items: list[Trend]


class TrendService:
    """곁들이는 그림이라 제공처가 실패해도 오류로 알리지 않고 비운다"""

    def __init__(self, source: TrendSource, cache: TtlCache[str, Trend]) -> None:
        self._source = source
        self._cache = cache
        self._refreshing = asyncio.Lock()

    async def trends(self, codes: Sequence[str]) -> Trends:
        """codes 는 중복 없는 대문자 코드"""
        items = self._cached(codes)
        if len(items) < len(codes):
            async with self._refreshing:  # 기다린 요청은 앞 요청이 받은 것을 쓴다
                items |= self._cached([c for c in codes if c not in items])
                missing = [c for c in codes if c not in items]
                batches = batched(missing, self._source.max_codes, strict=False)
                for loaded in await asyncio.gather(*map(self._load, batches)):
                    items |= loaded
        return Trends(source=self._source.name, items=[items[c] for c in codes])

    def _cached(self, codes: Sequence[str]) -> dict[str, Trend]:
        return {code: item for code in codes if (item := self._cache.get(code))}

    async def _load(self, codes: tuple[str, ...]) -> dict[str, Trend]:
        try:
            closes = await self._source.month_closes(codes)
        except ProviderError as error:
            log.warning("추세선에 쓸 종가를 받지 못했다: %s", error)
            closes = {}
        items = {code: Trend(code=code, closes=closes.get(code, [])) for code in codes}
        for code, item in items.items():
            self._cache.set(code, item, ttl_seconds=None if item.closes else RETRY_SECONDS)
        return items
