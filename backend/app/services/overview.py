"""글로벌 시황판: 정해 둔 항목의 현재값과 전 거래일 대비 등락(ADR 0012, phase6-market-overview.md)."""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from itertools import batched
from typing import Literal

from pydantic import BaseModel

from app.core.cache import TtlCache
from app.market.fixed import FIXED_SYMBOLS
from app.market.http import ProviderError
from app.market.port import QuoteSource
from app.market.schemas import Quote

Unit = Literal["price", "percent"]  # percent: 값 자체가 % 인 금리. 등락은 bp 로 보여 준다


@dataclass(frozen=True)
class Entry:
    code: str
    unit: Unit = "price"

    @property
    def name(self) -> str:
        return FIXED_SYMBOLS[self.code].name


GROUPS: tuple[tuple[str, tuple[Entry, ...]], ...] = (
    ("미국", (Entry("^GSPC"), Entry("^IXIC"), Entry("^DJI"), Entry("^RUT"), Entry("^VIX"))),
    ("아시아", (Entry("^KS11"), Entry("^KQ11"), Entry("^N225"), Entry("^HSI"))),
    ("환율", (Entry("KRW=X"), Entry("DX-Y.NYB"))),
    ("미 국채 금리", (Entry("^TNX", "percent"), Entry("^TYX", "percent"))),
    (
        "원자재",
        (
            Entry("CL=F"),
            Entry("BZ=F"),
            Entry("NG=F"),
            Entry("GC=F"),
            Entry("SI=F"),
            Entry("HG=F"),
        ),
    ),
    ("코인", (Entry("BTC-USD"), Entry("ETH-USD"), Entry("SOL-USD"), Entry("XRP-USD"))),
)
UNITS: dict[str, Unit] = {e.code: e.unit for _, entries in GROUPS for e in entries}
CODES = tuple(e.code for _, entries in GROUPS for e in entries)


class OverviewQuote(BaseModel):
    """change 는 전 거래일 종가 대비 등락폭(등락률에서 계산), change_rate 는 비율(0.01 = 1%). 등락을 모르면 둘 다 null"""

    price: float
    change: float | None
    change_rate: float | None
    at: datetime


class OverviewItem(BaseModel):
    """quote 가 null 이면 제공처가 이 항목을 주지 않았다"""

    code: str
    name: str
    unit: Unit
    quote: OverviewQuote | None


class OverviewGroup(BaseModel):
    name: str
    items: list[OverviewItem]


class MarketOverview(BaseModel):
    source: str
    groups: list[OverviewGroup]


def to_overview_quote(quote: Quote) -> OverviewQuote:
    rate = quote.change_rate
    change = None if rate is None else quote.price - quote.price / (1 + rate)
    return OverviewQuote(
        price=quote.price,
        change=None if change is None else round(change, 6),
        change_rate=None if rate is None else round(rate, 6),
        at=quote.at,
    )


class OverviewService:
    def __init__(self, source: QuoteSource, cache: TtlCache[str, MarketOverview]) -> None:
        self._source = source
        self._cache = cache
        self._refreshing: asyncio.Task[MarketOverview] | None = None
        self._last: dict[str, Quote] = {}  # 모두 받은 마지막 갱신의 값

    async def overview(self) -> MarketOverview:
        """받지 못한 항목은 비워 둔다. 하나도 받지 못하면 ProviderError(캐시하지 않는다).
        갱신은 한 번에 하나만 돌고, 그동안 온 요청은 같은 결과를 기다린다"""
        cached = self._cache.get(self._key)
        if cached is not None:
            return cached
        if self._refreshing is None:
            self._refreshing = asyncio.create_task(self._refresh())
            self._refreshing.add_done_callback(self._refreshed)
        # 한 요청이 끊겨도 함께 기다리는 요청을 위해 갱신은 계속한다
        return await asyncio.shield(self._refreshing)

    @property
    def _key(self) -> str:
        return f"overview:{self._source.name}"

    def _refreshed(self, task: asyncio.Task[MarketOverview]) -> None:
        self._refreshing = None
        if not task.cancelled():
            task.exception()  # 기다리던 요청이 모두 끊겨도 "처리하지 않은 예외" 경고를 남기지 않는다

    async def _quotes(self) -> tuple[dict[str, Quote], bool]:
        """한 번에 받을 수 있는 만큼 나눠 받는다. 둘째 값은 모든 묶음을 받았는지"""
        batches = batched(CODES, self._source.max_codes, strict=False)
        results = await asyncio.gather(*map(self._source.quotes, batches), return_exceptions=True)
        received: dict[str, Quote] = {}
        failures: list[ProviderError] = []
        for result in results:
            if isinstance(result, ProviderError):
                failures.append(result)
            elif isinstance(result, BaseException):
                raise result
            else:
                received |= result
        if not any(code in received for code in CODES):
            raise (
                failures[0] if failures else ProviderError(f"{self._source.name}: 받은 항목이 없다")
            )
        return received, not failures

    async def _refresh(self) -> MarketOverview:
        """일부 묶음만 실패하면 그 항목은 마지막으로 받은 값(기준 시각이 함께 보인다)을 쓰고, 캐시하지 않아
        다음 요청에서 다시 받는다"""
        quotes, complete = await self._quotes()
        if not complete:
            return to_overview(self._source.name, self._last | quotes)
        self._last = quotes
        result = to_overview(self._source.name, quotes)
        self._cache.set(self._key, result)
        return result


def to_overview(source: str, quotes: dict[str, Quote]) -> MarketOverview:
    def item(entry: Entry) -> OverviewItem:
        quote = quotes.get(entry.code)
        return OverviewItem(
            code=entry.code,
            name=entry.name,
            unit=entry.unit,
            quote=quote and to_overview_quote(quote),
        )

    return MarketOverview(
        source=source,
        groups=[OverviewGroup(name=name, items=[item(e) for e in es]) for name, es in GROUPS],
    )
