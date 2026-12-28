"""종목의 월별 수익률(수정주가, 그 종목의 통화 기준). 차트가 받아 둔 전체 일봉을 함께 쓴다."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.monthly import Month, month_return, month_stats, year_return
from app.market.calendar import exchange_today
from app.services.bars import resample
from app.services.chart import EARLIEST, ChartService

MONTHS = range(1, 13)


class YearReturns(BaseModel):
    year: int
    months: list[float | None] = Field(description="1~12월. 0.1 = 10%")
    total: float | None = Field(description="지난해 12월 마지막 종가 대비. 없으면(상장한 해) null")


class MonthSummary(BaseModel):
    """해마다의 같은 달을 모은 값. 아직 끝나지 않은 달은 넣지 않는다"""

    count: int
    mean: float | None
    up_ratio: float | None = Field(description="오른 해의 비율")


class MonthlyReturns(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    source: str
    years: list[YearReturns] = Field(description="최근 해부터")
    summary: list[MonthSummary] = Field(description="1~12월")
    ongoing: date | None = Field(description="마지막 달이 끝나지 않았으면 그 마지막 봉의 날짜")


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


class MonthlyService:
    def __init__(
        self, charts: ChartService, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._charts = charts
        self._now = now

    async def returns(self, code: str, end: date) -> MonthlyReturns:
        """없는 종목이면 CandlesNotFoundError, 제공처 장애면 ProviderError"""
        candles = resample(await self._charts.candles(code, EARLIEST, end), "1mo").candles
        closes: dict[Month, float] = {(c.t.year, c.t.month): c.c for c in candles}
        returns = {m: r for m in closes if (r := month_return(closes, m)) is not None}
        last = candles[-1].t if candles else None
        # end 가 달 가운데면 그 달은 잘린 것이라 끝나지 않은 달로 본다
        today = min(exchange_today(code, self._now()), end + timedelta(days=1))
        # 환율·중국 종목은 뉴욕 날짜로 보므로 다음 달 봉이 먼저 나올 수 있다. 그러면 그 달이 이번 달이다
        this_month = max([(today.year, today.month), *closes])
        ongoing = last if last and (last.year, last.month) == this_month else None
        done = {m: r for m, r in returns.items() if m < this_month}
        stats = [month_stats(done, number) for number in MONTHS]
        return MonthlyReturns(
            source=self._charts.source,
            years=[
                YearReturns(
                    year=year,
                    months=[_round(returns.get((year, number))) for number in MONTHS],
                    total=_round(year_return(closes, year)),
                )
                for year in sorted({year for year, _ in returns}, reverse=True)
            ],
            summary=[
                MonthSummary(count=s.count, mean=_round(s.mean), up_ratio=_round(s.up_ratio))
                for s in stats
            ],
            ongoing=ongoing,
        )
