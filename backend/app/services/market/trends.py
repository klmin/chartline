"""시황판·관심종목 카드의 작은 추세선에 쓰는 최근 한 달 종가(phase11-ui.md 11-12)."""

from collections.abc import Sequence

from pydantic import BaseModel

from app.core.cache import TtlCache
from app.market.port import TrendSource
from app.services.batches import Batches


class Trend(BaseModel):
    """closes 는 날짜순이다. 없는 종목이거나 받지 못했으면 비어 있다"""

    code: str
    closes: list[float]


class Trends(BaseModel):
    source: str
    items: list[Trend]


class TrendService:
    def __init__(
        self, source: TrendSource, cache: TtlCache[str, tuple[list[float] | None]]
    ) -> None:
        self._source = source
        self._batches = Batches("추세선", self._load, max_codes=source.max_codes, cache=cache)

    async def trends(self, codes: Sequence[str]) -> Trends:
        """codes 는 중복 없는 대문자 코드"""
        found = await self._batches.get(codes)
        items = [Trend(code=code, closes=closes or []) for code, closes in found.items()]
        return Trends(source=self._source.name, items=items)

    async def _load(self, codes: Sequence[str]) -> dict[str, list[float]]:
        found = await self._source.month_closes(codes)
        return {code: closes for code, closes in found.items() if closes}
