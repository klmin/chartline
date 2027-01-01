"""분봉(ADR 0051). 기간마다 봉의 길이가 정해져 있다."""

from enum import StrEnum

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.port import MinuteSource
from app.market.schemas import MinuteBar


class Span(StrEnum):
    DAY = "1d"
    WEEK = "5d"
    MONTH = "1mo"


MINUTES = {Span.DAY: 5, Span.WEEK: 15, Span.MONTH: 60}


class MinuteChart(BaseModel):
    source: str
    minutes: int = Field(description="봉 하나의 길이(분)")
    bars: list[MinuteBar] = Field(
        description="오래된 것부터. 정규장만 있고 배당은 반영하지 않았다. 최근 거래가 없으면 빈다"
    )


class MinuteService:
    def __init__(
        self, source: MinuteSource, cache: TtlCache[tuple[str, Span], list[MinuteBar]]
    ) -> None:
        self._source = source
        self._cache = cache

    async def chart(self, code: str, span: Span) -> MinuteChart:
        """종목이 없으면 CandlesNotFoundError, 제공처 장애면 ProviderError"""
        bars = self._cache.get((code, span))
        if bars is None:
            bars = await self._source.bars(code, span, MINUTES[span])
            if bars:  # 장애가 빈 결과로 올 때가 있다
                self._cache.set((code, span), bars)
        return MinuteChart(source=self._source.name, minutes=MINUTES[span], bars=bars)
