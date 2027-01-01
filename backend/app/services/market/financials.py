"""국내 회사의 실적과 PER·PBR(ADR 0054)."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.financials import growth, ratios
from app.market.schemas import ReportKind, Results, Statement
from app.services.company.financials import StatementService
from app.services.market.ranking import RankingService

KEYS = tuple(Results.model_fields)
NOTHING = Results()


class Period(BaseModel):
    """한 해, 또는 그해 첫날부터 그 분기까지"""

    year: int
    kind: ReportKind
    results: Results
    growth: Results = Field(
        description="1년 전 같은 기간보다 늘어난 비율. 0.1 = 10%. 그때 적자였으면 null"
    )


class Financials(BaseModel):
    """모르는 값은 null 이다"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    source: str
    url: str = Field(description="가장 최근 정기보고서의 원문")
    currency: str
    consolidated: bool = Field(description="거짓이면 자회사를 합치지 않은 값")
    latest: Period | None = Field(description="사업보고서 뒤에 나온 분기·반기보고서")
    years: list[Period] = Field(
        description="최근 해부터 3년까지. 연결 여부나 통화가 최근 보고서와 다르면 빈다"
    )
    trailing: Results | None = Field(description="최근 12개월")
    per: float | None = Field(description="최근 12개월 순이익 기준. 적자면 null")
    pbr: float | None
    roe: float | None = Field(description="최근 12개월 순이익 ÷ 자본. 0.1 = 10%")
    debt_ratio: float | None = Field(description="부채 ÷ 자본. 1 = 100%")
    price_day: date | None = Field(description="PER 과 PBR 에 쓴 시가총액의 날짜")


def _period(year: int, kind: ReportKind, now: Results, before: Results) -> Period:
    changed = {name: growth(getattr(now, name), getattr(before, name)) for name in KEYS}
    return Period(year=year, kind=kind, results=now, growth=Results(**changed))


def _years(annual: Statement) -> list[Period]:
    """사업보고서 하나에 3년 치가 있다. 가장 오래된 해는 그 전해를 몰라 늘어난 비율이 없다"""
    by_year = [annual.results, annual.year_ago, annual.two_years_ago]
    return [
        _period(annual.year - i, "year", now, before)
        for i, (now, before) in enumerate(zip(by_year, [*by_year[1:], NOTHING], strict=True))
        if now != NOTHING
    ]


class FinancialsService:
    def __init__(self, statements: StatementService, ranking: RankingService) -> None:
        self._statements = statements
        self._ranking = ranking

    async def financials(self, code: str, ip: str) -> Financials | None:
        """보고서를 내지 않는 종목이면 None. 장애면 ProviderError, 다 썼으면 DailyLimitError"""
        found = await self._statements.results(code, ip)
        if found is None:
            return None
        latest, annual, trailing = found.latest, found.annual, found.trailing()
        # 시가총액은 원화다
        cap = await self._ranking.company_cap(code) if latest.currency == "KRW" else None
        value = ratios(
            cap=cap[0] if cap else None,
            net=trailing.net if trailing else None,
            equity=latest.equity,
            total_equity=latest.total_equity,
            liabilities=latest.liabilities,
        )
        return Financials(
            source=self._statements.source_name,
            url=latest.url,
            currency=latest.currency,
            consolidated=latest.consolidated,
            latest=None
            if latest.kind == "year"
            else _period(latest.year, latest.kind, latest.results, latest.year_ago),
            years=_years(annual) if annual and found.comparable else [],
            trailing=trailing,
            per=value.per,
            pbr=value.pbr,
            roe=value.roe,
            debt_ratio=value.debt,
            price_day=cap[1] if cap else None,
        )
