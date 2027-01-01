"""국내 회사의 정기보고서에서 최근 실적을 모은다(ADR 0054)."""

import asyncio
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from weakref import WeakValueDictionary

from app.analysis.financials import trailing
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.port import StatementSource
from app.market.schemas import ReportKind, Results, Statement
from app.services.company.feeds import DailyLimit

# 공시(feeds.py)와 한도를 나눠 쓴다. 보고서 하나에 많으면 두 번(연결, 별도) 부른다
STATEMENTS_PER_IP = 300
STATEMENTS_PER_DAY = 2_000
TRIES = 4  # 새 보고서가 늦은 회사도 여기까지 거슬러 찾는다
# 기간이 끝나고 보고서가 나오기 시작하는 때. 기한은 분기와 반기가 45일, 사업보고서가 90일이다
ENDS: tuple[tuple[ReportKind, int, int, timedelta], ...] = (
    ("year", 12, 31, timedelta(days=45)),
    ("q3", 9, 30, timedelta(days=30)),
    ("half", 6, 30, timedelta(days=30)),
    ("q1", 3, 31, timedelta(days=30)),
)


def reports_before(today: date) -> Iterator[tuple[int, ReportKind]]:
    """나왔을 만한 보고서를 최근 것부터"""
    for year in range(today.year, today.year - 3, -1):
        for kind, month, day, wait in ENDS:
            if date(year, month, day) + wait <= today:
                yield year, kind


@dataclass(frozen=True)
class CompanyResults:
    latest: Statement
    annual: Statement | None  # latest 가 사업보고서면 같은 것이다

    def trailing(self) -> Results | None:
        """최근 12개월. 연결과 별도가 섞였거나 통화가 바뀌었으면 더할 수 없다"""
        latest, annual = self.latest, self.annual
        if annual is None or latest is annual:
            return latest.results if latest is annual else None
        if (latest.consolidated, latest.currency) != (annual.consolidated, annual.currency):
            return None
        return Results(
            **{
                name: trailing(
                    getattr(annual.results, name),
                    getattr(latest.results, name),
                    getattr(latest.year_ago, name),
                )
                for name in Results.model_fields
            }
        )


class StatementService:
    def __init__(
        self,
        source: StatementSource,
        cache: TtlCache[str, tuple[CompanyResults | None]],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.source_name = source.name
        self._source = source
        self._cache = cache
        self._now = now
        self._limit = DailyLimit(STATEMENTS_PER_IP, STATEMENTS_PER_DAY, now)
        self._loading: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def results(self, code: str, ip: str) -> CompanyResults | None:
        """code 는 국내 종목(005930.KS). 보고서를 내지 않으면(ETF 등) None, 다 썼으면 DailyLimitError"""
        stock = code.partition(".")[0]
        async with self._loading.setdefault(stock, asyncio.Lock()):
            cached = self._cache.get(stock)
            if cached is None:
                today = exchange_today(code, self._now())
                cached = (await self._load(stock, today, ip),)  # 없다는 것도 기억한다
                self._cache.set(stock, cached)
            return cached[0]

    async def _load(self, stock: str, today: date, ip: str) -> CompanyResults | None:
        for _, (year, kind) in zip(range(TRIES), reports_before(today), strict=False):
            latest = await self._statement(stock, year, kind, ip)
            if latest is None:
                continue
            if kind == "year":
                return CompanyResults(latest, latest)
            return CompanyResults(latest, await self._statement(stock, year - 1, "year", ip))
        return None

    async def _statement(
        self, stock: str, year: int, kind: ReportKind, ip: str
    ) -> Statement | None:
        self._limit.spend(ip)
        return await self._source.statement(stock, year, kind)
