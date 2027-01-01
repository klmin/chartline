"""시황판·관심종목 카드의 작은 추세선에 쓰는 최근 한 달 종가(phase11-ui.md 11-12)."""

from collections.abc import Sequence

from pydantic import BaseModel

from app.core.cache import TtlCache
from app.market.port import TrendSource
from app.services.batches import Batches, Found


class Trend(BaseModel):
    """closes 는 날짜순이다. 없는 종목이거나 받지 못했으면 비어 있다"""

    code: str
    closes: list[float]


class Trends(BaseModel):
    source: str
    items: list[Trend]


class TrendService:
    def __init__(self, source: TrendSource, cache: TtlCache[str, Found[list[float]]]) -> None:
        self._source = source
        self._batches = Batches("추세선", self._load, max_codes=source.max_codes, cache=cache)

    async def trends(self, codes: Sequence[str]) -> Trends:
        """codes 는 중복 없는 대문자 코드"""
        found = await self._batches.get(codes)
        # 비어 있으면 화면이 5분 뒤에 다시 묻는다. 옛 선을 주면 한 시간 동안 묻지 않는다
        items = [
            Trend(code=code, closes=[] if item.failed else item.value or [])
            for code, item in found.items()
        ]
        return Trends(source=self._source.name, items=items)

    async def _load(self, codes: Sequence[str]) -> dict[str, list[float]]:
        found = await self._source.month_closes(codes)
        return {code: closes for code, closes in found.items() if closes}
