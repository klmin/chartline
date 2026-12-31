"""고른 종목들의 현재값과 전 거래일 대비 등락(ADR 0018). 값의 뜻은 시황판과 같다(ADR 0012)."""

import asyncio
from collections.abc import Sequence
from datetime import date
from itertools import batched

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import QuoteSource
from app.market.schemas import Quote
from app.services.market.overview import UNITS, OverviewQuote, Unit, to_overview_quote

MAX_CODES = 40  # 관심종목 최대 개수


class SymbolQuote(BaseModel):
    """quote 가 null 이면 없는 종목이거나 이번에 받지 못했다"""

    code: str
    unit: Unit
    quote: OverviewQuote | None
    day: date | None = Field(description="그 값의 거래소 현지 날짜. 일봉의 날짜와 견준다")


class SymbolQuotes(BaseModel):
    source: str
    items: list[SymbolQuote]


class QuoteService:
    def __init__(self, source: QuoteSource, cache: TtlCache[str, SymbolQuote]) -> None:
        self._source = source
        self._cache = cache
        self._refreshing = asyncio.Lock()
        self._refreshes = 0  # 끝난 갱신 수
        # 종목 → (실패한 갱신의 번호, 이유). 그 갱신을 기다리던 요청만 본다
        self._failures: TtlCache[str, tuple[int, ProviderError]] = TtlCache(ttl_seconds=300)

    async def quotes(self, codes: Sequence[str]) -> SymbolQuotes:
        """codes 는 중복 없는 대문자 코드. 보여 줄 시세가 하나도 없고 실패한 호출이 있으면 ProviderError"""
        items, failure = self._cached(codes), None
        if len(items) < len(codes):
            arrived = self._refreshes
            async with self._refreshing:  # 기다린 요청은 앞 요청이 받은 것과 실패한 것을 함께 쓴다
                items = self._cached(codes)
                missing = [c for c in codes if c not in items]
                failed = self._failed_since(arrived, missing)
                await self._fetch([c for c in missing if c not in failed])
                items |= self._cached(missing)  # 앞에서 읽은 값은 그사이 만료돼도 쓴다
                failure = next(iter(self._failed_since(arrived, missing).values()), None)
        if failure and not any(item.quote for item in items.values()):
            raise failure
        return SymbolQuotes(
            source=self._source.name, items=[items.get(c) or to_item(c, None) for c in codes]
        )

    def _cached(self, codes: Sequence[str]) -> dict[str, SymbolQuote]:
        return {code: item for code in codes if (item := self._cache.get(code))}

    def _failed_since(self, refresh: int, codes: Sequence[str]) -> dict[str, ProviderError]:
        """refresh 번째 갱신 뒤에 실패한 종목. 실패한 뒤에 온 요청은 다시 부른다"""
        return {
            code: hit[1] for code in codes if (hit := self._failures.get(code)) and hit[0] > refresh
        }

    async def _fetch(self, codes: Sequence[str]) -> None:
        """나눠 불러 캐시에 둔다. 받은 묶음은 없는 종목까지, 실패한 묶음은 이유를 남긴다"""
        refresh = self._refreshes + 1

        async def load(batch: tuple[str, ...]) -> None:
            try:
                quotes = await self._source.quotes(batch)
            except ProviderError as error:
                for code in batch:
                    self._failures.set(code, (refresh, error))
                return
            for code in batch:
                self._cache.set(code, to_item(code, quotes.get(code)))

        await asyncio.gather(*map(load, batched(codes, self._source.max_codes, strict=False)))
        self._refreshes = refresh


def to_item(code: str, quote: Quote | None) -> SymbolQuote:
    return SymbolQuote(
        code=code,
        unit=UNITS.get(code, "price"),
        quote=quote and to_overview_quote(quote),
        day=quote and exchange_today(code, quote.at),
    )
