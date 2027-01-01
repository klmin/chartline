"""종목의 월별·기간별 수익률(수정주가, 그 종목의 통화 기준). 차트가 받아 둔 전체 일봉을 함께 쓴다."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.monthly import Month, month_return, month_stats, year_return
from app.analysis.periods import (
    PeriodReturn,
    annualized,
    monthly_buy_return,
    months_before,
    return_since,
)
from app.market.calendar import exchange_today
from app.market.schemas import Candle
from app.services.chart.bars import resample
from app.services.chart.chart import EARLIEST, ChartService

MONTHS = range(1, 13)
PERIODS = (1, 3, 6, 12, 36, 60, 120)  # 개월


class YearReturns(BaseModel):
    year: int
    months: list[float | None] = Field(description="1~12월. 0.1 = 10%")
    total: float | None = Field(description="지난해 12월 마지막 종가 대비. 없으면(상장한 해) null")


class MonthSummary(BaseModel):
    """해마다의 같은 달을 모은 값. 아직 끝나지 않은 달은 넣지 않는다"""

    count: int
    mean: float | None
    up_ratio: float | None = Field(description="오른 해의 비율")


class PeriodReturns(BaseModel):
    """마지막 봉에서 거슬러 잰 수익률. 그만큼의 시세가 없으면 값이 모두 null"""

    months: int | None = Field(
        description="거스른 개월 수. null 은 마지막 봉이 든 해(그 전해 마지막 종가부터)"
    )
    base: date | None = Field(description="견준 종가의 날짜")
    total: float | None
    annual: float | None = Field(description="연평균(복리). 1년을 넘는 기간에만 있다")
    monthly_buy: float | None = Field(
        description="기간 동안 달마다 같은 금액을 샀을 때 넣은 돈 대비 수익률. 1년 이상의 기간에만 있다"
    )
    max_drawdown: float | None = Field(description="기간 안의 고점(종가) 대비 가장 크게 내린 폭")


class MonthlyReturns(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    source: str
    years: list[YearReturns] = Field(description="최근 해부터")
    summary: list[MonthSummary] = Field(description="1~12월")
    periods: list[PeriodReturns]
    ongoing: date | None = Field(description="마지막 달이 끝나지 않았으면 그 마지막 봉의 날짜")


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


def _period(
    months: int | None, found: PeriodReturn | None, monthly_buy: float | None
) -> PeriodReturns:
    if found is None:
        return PeriodReturns(
            months=months, base=None, total=None, annual=None, monthly_buy=None, max_drawdown=None
        )
    years = (months or 0) // 12
    return PeriodReturns(
        months=months,
        base=found.base,
        total=round(found.total, 6),
        annual=round(annualized(found.total, years), 6) if years > 1 else None,
        monthly_buy=_round(monthly_buy),
        max_drawdown=round(found.max_drawdown, 6),
    )


def period_returns(candles: list[Candle]) -> list[PeriodReturns]:
    if not candles:
        return []
    days, closes = [c.t for c in candles], [c.c for c in candles]
    last = days[-1]
    starts = {months: months_before(last, months) for months in PERIODS}
    this_year = date(last.year - 1, 12, 31)

    def monthly_buy(months: int | None) -> float | None:
        return monthly_buy_return(days, closes, months) if months and months >= 12 else None

    return [
        _period(months, return_since(days, closes, start), monthly_buy(months))
        for months, start in [*starts.items(), (None, this_year)]
    ]


class MonthlyService:
    def __init__(
        self, charts: ChartService, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._charts = charts
        self._now = now

    async def returns(self, code: str, end: date) -> MonthlyReturns:
        """없는 종목이면 CandlesNotFoundError, 제공처 장애면 ProviderError"""
        daily = await self._charts.candles(code, EARLIEST, end)
        candles = resample(daily, "1mo").candles
        closes: dict[Month, float] = {(c.t.year, c.t.month): c.c for c in candles}
        returns = {m: r for m in closes if (r := month_return(closes, m)) is not None}
        last = candles[-1].t if candles else None
        # end 가 달 가운데면 그 달은 잘린 것이라 끝나지 않은 달로 본다
        today = min(exchange_today(code, self._now()), end + timedelta(days=1))
        # 시간대를 모르는 거래소는 뉴욕 날짜로 보므로 다음 달 봉이 먼저 나올 수 있다. 그러면 그 달이 이번 달이다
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
            periods=period_returns(daily.candles),
            ongoing=ongoing,
        )
