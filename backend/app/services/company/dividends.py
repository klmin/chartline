"""종목의 배당금(한 주 기준, 세전). 차트가 받아 둔 일봉 응답에 함께 들어 있어 제공처를 다시 부르지 않는다."""

from collections.abc import Callable
from datetime import date, timedelta

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.dividends import by_year, trailing_year
from app.market.schemas import Dividend
from app.services.chart.chart import EARLIEST, ChartService

RECENT = 8
# 받아 둔 종가는 그 뒤의 배당까지 뺀 수정주가다. 끝일이 이보다 오래면 그때의 주가와 달라 비율을 내지 않는다
MAX_AGE = timedelta(days=7)


class YearDividends(BaseModel):
    year: int
    amount: float
    count: int


class Dividends(BaseModel):
    """배당이 없는 종목은 years 와 recent 가 비고 나머지는 null 이다"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    source: str
    years: list[YearDividends] = Field(description="배당락일이 든 해의 합. 마지막 봉의 해부터")
    recent: list[Dividend] = Field(description=f"최근 {RECENT}번. 최근 것부터")
    last: date | None = Field(description="마지막 봉의 날짜")
    trailing: float | None = Field(description="마지막 봉까지 1년 동안의 합")
    trailing_count: int | None = Field(description="trailing 에 든 배당의 횟수")
    trailing_yield: float | None = Field(
        description="trailing ÷ 마지막 종가. 0.02 = 2%. 지난 날짜까지만 물으면 null"
    )


class DividendService:
    def __init__(self, charts: ChartService, today: Callable[[], date] = date.today) -> None:
        self._charts = charts
        self._today = today

    async def dividends(self, code: str, end: date) -> Dividends:
        """없는 종목이면 CandlesNotFoundError, 제공처 장애면 ProviderError"""
        daily = await self._charts.candles(code, EARLIEST, end)
        paid = [(d.t, d.amount) for d in daily.dividends]
        if not paid or not daily.candles:
            return Dividends(
                source=self._charts.source,
                years=[],
                recent=[],
                last=None,
                trailing=None,
                trailing_count=None,
                trailing_yield=None,
            )
        last = daily.candles[-1]
        year = trailing_year(paid, last.t)
        trailing = sum(amount for _, amount in year)
        known = last.c > 0 and end >= self._today() - MAX_AGE
        return Dividends(
            source=self._charts.source,
            years=[
                YearDividends(year=y.year, amount=round(y.amount, 6), count=y.count)
                for y in by_year(paid, last.t)
            ],
            recent=daily.dividends[: -RECENT - 1 : -1],
            last=last.t,
            trailing=round(trailing, 6),
            trailing_count=len(year),
            trailing_yield=round(trailing / last.c, 6) if known else None,
        )
