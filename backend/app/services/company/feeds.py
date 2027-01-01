"""종목의 공시와 뉴스(ADR 0050). 키를 넣은 것만 켜진다."""

import asyncio
import logging
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import FilingSource, NewsSource
from app.market.schemas import Filing, NewsItem
from app.services.chart.chart import ChartService

log = logging.getLogger(__name__)

FILINGS_SHOWN = 10
FILINGS_SINCE = timedelta(days=365)
RECENT = timedelta(days=7)
RECENT_LIMIT = 100  # 한 번에 받을 수 있는 수. 큰 회사는 임원의 지분 보고만 하루에 여러 건이다
RECENT_CONCURRENCY = 2
MAX_FAILURES = 3  # 잇달아 이만큼 실패하면 제공처 장애로 보고 나머지는 부르지 않는다
NEWS_SHOWN = 10
NEWS_PER_IP = 200
NEWS_PER_DAY = 4_500  # 제공처의 한도는 하루 5,000번이다. 배포하면 다시 세므로 조금 남긴다
SEOUL = ZoneInfo("Asia/Seoul")


class FeedInfo(BaseModel):
    """꺼진 것은 화면에 자리를 만들지 않는다"""

    filings: bool = Field(description="국내 종목의 공시")
    news: bool


class Filings(BaseModel):
    source: str
    items: list[Filing] = Field(description="최근 1년, 최근 것부터. ETF 처럼 공시가 없으면 빈다")


class RecentFiling(BaseModel):
    code: str
    filing: Filing = Field(description="제목이 같은 것 가운데 마지막에 낸 것")
    count: int = Field(description="제목이 같은 공시의 수")


class RecentFilings(BaseModel):
    source: str
    days: int = Field(description="오늘부터 며칠 전까지인지")
    items: list[RecentFiling] = Field(description="최근 것부터")
    failed: int = Field(description="받지 못한 종목의 수")


class News(BaseModel):
    source: str
    query: str = Field(description="찾은 말. 같은 이름의 다른 것이 섞일 수 있어 화면에 적는다")
    items: list[NewsItem] = Field(description="제공처가 준 차례 그대로. 바꾸거나 빼지 않는다")


class FilingService:
    def __init__(
        self,
        source: FilingSource,
        cache: TtlCache[tuple[str, int], list[Filing]],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._cache = cache
        self._now = now

    async def filings(self, code: str) -> Filings:
        """code 는 국내 종목(005930.KS)"""
        items = await self._load(code, FILINGS_SINCE, FILINGS_SHOWN)
        return Filings(source=self._source.name, items=items)

    async def _load(self, code: str, span: timedelta, limit: int) -> list[Filing]:
        key = (code, span.days)
        items = self._cache.get(key)
        if items is None:
            since = exchange_today(code, self._now()) - span
            items = await self._source.filings(code.partition(".")[0], since, limit)
            self._cache.set(key, items)
        return items

    async def recent(self, codes: Sequence[str]) -> RecentFilings:
        """여러 국내 종목의 최근 공시. 받지 못한 종목은 수만 알리고 나머지를 준다"""
        slots = asyncio.Semaphore(RECENT_CONCURRENCY)  # 차트에서 부르는 것을 막지 않는다
        failures = 0  # 잇달아 실패한 수

        async def load(code: str) -> list[Filing] | None:
            nonlocal failures
            async with slots:
                if failures >= MAX_FAILURES:
                    return None
                try:
                    found = await self._load(code, RECENT, RECENT_LIMIT)
                except ProviderError as error:
                    log.warning("공시를 받지 못했다: %s", error)
                    failures += 1
                    return None
                failures = 0
                return found

        loaded = await asyncio.gather(*map(load, codes))
        items: list[RecentFiling] = []
        seen: set[str] = set()  # 보통주와 우선주는 같은 공시가 온다
        for code, filings in zip(codes, loaded, strict=True):
            groups: dict[str, list[Filing]] = {}
            for filing in filings or []:
                if filing.url not in seen:
                    seen.add(filing.url)
                    groups.setdefault(filing.title, []).append(filing)
            items += [RecentFiling(code=code, filing=g[0], count=len(g)) for g in groups.values()]
        # 같은 날이면 접수번호가 큰 것이 나중이다
        items.sort(key=lambda item: (item.filing.day, item.filing.url), reverse=True)
        return RecentFilings(
            source=self._source.name,
            days=RECENT.days,
            items=items,
            failed=sum(filings is None for filings in loaded),
        )


class NewsLimitError(Exception):
    """오늘 부를 만큼 불렀다"""


class NewsService:
    def __init__(
        self,
        source: NewsSource,
        chart: ChartService,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._chart = chart
        self._now = now
        self._day: date | None = None
        self._spent: Counter[str] = Counter()

    async def news(self, code: str, ip: str) -> News | None:
        """종목의 이름으로 찾는다. 약관 때문에 캐시하지 않는다. 아는 주식이 아니면 None, 다 썼으면 NewsLimitError"""
        symbol = await self._chart.symbol(code)
        if symbol.kind != "stock" or not symbol.market:  # 찾지 못한 코드는 시장이 비어 있다
            return None
        self._spend(ip)
        # 이름만으로 찾으면 "기아"에 야구 기사가 온다
        query = f"{symbol.name} 주가"
        items = await self._source.search(query, NEWS_SHOWN)
        return News(source=self._source.name, query=query, items=items)

    def _spend(self, ip: str) -> None:
        """한 사람이 하루 한도를 다 쓰지 못하게 한다. 날이 바뀌면 IP 를 모두 버린다"""
        today = self._now().astimezone(SEOUL).date()
        if today != self._day:
            self._day = today
            self._spent.clear()
        if self._spent[ip] >= NEWS_PER_IP or self._spent.total() >= NEWS_PER_DAY:
            raise NewsLimitError
        self._spent[ip] += 1
