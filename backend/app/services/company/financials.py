"""국내 회사의 정기보고서에서 최근 실적을 모은다(ADR 0054)."""

import asyncio
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import islice
from weakref import WeakValueDictionary

from app.analysis.financials import trailing
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import StatementSource
from app.market.schemas import ReportKind, Results, Statement
from app.services.company.feeds import DailyLimit

# 공시(feeds.py)와 한도를 나눠 쓴다. 보고서 하나에 많으면 두 번(연결, 별도) 부른다
STATEMENTS_PER_IP = 300
STATEMENTS_PER_DAY = 2_000
RETRY_SECONDS = 300.0  # 실패한 회사는 이만큼 다시 부르지 않는다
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

    @property
    def comparable(self) -> bool:
        """두 보고서를 함께 쓸 수 있는지. 연결과 별도가 섞이거나 통화가 바뀌었으면 거짓"""
        annual = self.annual
        return annual is not None and (self.latest.consolidated, self.latest.currency) == (
            annual.consolidated,
            annual.currency,
        )

    def trailing(self) -> Results | None:
        """최근 12개월. 더할 수 없으면 None"""
        latest, annual = self.latest, self.annual
        if annual is None or not self.comparable:
            return None
        if latest is annual:
            return latest.results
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
        cache: TtlCache[tuple[str, int, ReportKind], tuple[Statement | None]],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.source_name = source.name
        self._source = source
        self._cache = cache
        self._now = now
        self._limit = DailyLimit(STATEMENTS_PER_IP, STATEMENTS_PER_DAY, now)
        self._failed: TtlCache[str, ProviderError] = TtlCache(RETRY_SECONDS, clock=clock)
        self._loading: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def results(self, code: str, ip: str) -> CompanyResults | None:
        """code 는 국내 종목(005930.KS). 보고서를 내지 않으면(ETF 등) None, 다 썼으면 DailyLimitError"""
        company = await self._source.reporter(code.partition(".")[0])
        if company is None:
            return None
        async with self._loading.setdefault(company, asyncio.Lock()):
            if failure := self._failed.get(company):  # 기다리던 요청도 같은 결과를 받는다
                raise ProviderError(str(failure))
            try:
                return await self._load(company, exchange_today(code, self._now()), ip)
            except ProviderError as error:
                self._failed.set(company, error)
                raise

    async def _load(self, company: str, today: date, ip: str) -> CompanyResults | None:
        for year, kind in islice(reports_before(today), TRIES):
            latest = await self._statement(company, year, kind, ip)
            if latest is None:
                continue
            if kind == "year":
                return CompanyResults(latest, latest)
            return CompanyResults(latest, await self._statement(company, year - 1, "year", ip))
        return None

    async def _statement(
        self, company: str, year: int, kind: ReportKind, ip: str
    ) -> Statement | None:
        key = (company, year, kind)
        cached = self._cache.get(key)
        if cached is None:
            self._limit.spend(ip)
            cached = (await self._source.statement(company, year, kind),)  # 없다는 것도 기억한다
            self._cache.set(key, cached)
        return cached[0]
