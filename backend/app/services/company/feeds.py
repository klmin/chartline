"""종목의 공시와 뉴스(ADR 0050). 키를 넣은 것만 켜진다."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.port import FilingSource, NewsSource
from app.market.schemas import Filing, NewsItem
from app.services.chart.chart import ChartService

FILINGS_SHOWN = 10
FILINGS_SINCE = timedelta(days=365)
NEWS_SHOWN = 10


class FeedInfo(BaseModel):
    """꺼진 것은 화면에 자리를 만들지 않는다"""

    filings: bool = Field(description="국내 종목의 공시")
    news: bool


class Filings(BaseModel):
    source: str
    items: list[Filing] = Field(description="최근 1년, 최근 것부터. ETF 처럼 공시가 없으면 빈다")


class News(BaseModel):
    source: str
    query: str = Field(description="찾은 말. 같은 이름의 다른 것이 섞일 수 있어 화면에 적는다")
    items: list[NewsItem] = Field(description="제공처가 준 차례 그대로. 바꾸거나 빼지 않는다")


class FilingService:
    def __init__(
        self,
        source: FilingSource,
        cache: TtlCache[str, list[Filing]],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._cache = cache
        self._now = now

    async def filings(self, code: str) -> Filings:
        """code 는 국내 종목(005930.KS)"""
        items = self._cache.get(code)
        if items is None:
            since = exchange_today(code, self._now()) - FILINGS_SINCE
            items = await self._source.filings(code.partition(".")[0], since, FILINGS_SHOWN)
            self._cache.set(code, items)
        return Filings(source=self._source.name, items=items)


class NewsService:
    def __init__(self, source: NewsSource, chart: ChartService) -> None:
        self._source = source
        self._chart = chart

    async def news(self, code: str) -> News:
        """종목의 이름으로 찾는다. 약관 때문에 캐시하지 않는다"""
        # 이름만으로 찾으면 "기아"에 야구 기사가 온다
        query = f"{(await self._chart.symbol(code)).name} 주가"
        items = await self._source.search(query, NEWS_SHOWN)
        return News(source=self._source.name, query=query, items=items)
