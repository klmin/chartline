"""종목의 배당금(한 주 기준, 세전). 차트가 받아 둔 일봉 응답에 함께 들어 있어 제공처를 다시 부르지 않는다."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.dividends import by_year, trailing_sum
from app.market.schemas import Dividend
from app.services.chart import EARLIEST, ChartService

RECENT = 8


class YearDividends(BaseModel):
    year: int
    amount: float
    count: int


class Dividends(BaseModel):
    """배당이 없는 종목은 years 와 recent 가 비고 나머지는 null 이다"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    source: str
    years: list[YearDividends] = Field(description="배당락일이 든 해의 합. 최근 해부터")
    recent: list[Dividend] = Field(description=f"최근 {RECENT}번. 최근 것부터")
    last: date | None = Field(description="마지막 봉의 날짜")
    trailing: float | None = Field(description="마지막 봉까지 1년 동안의 합")
    trailing_yield: float | None = Field(description="trailing ÷ 마지막 종가. 0.02 = 2%")


class DividendService:
    def __init__(self, charts: ChartService) -> None:
        self._charts = charts

    async def dividends(self, code: str, end: date) -> Dividends:
        """없는 종목이면 CandlesNotFoundError, 제공처 장애면 ProviderError"""
        daily = await self._charts.candles(code, EARLIEST, end)
        paid = [(d.t, d.amount) for d in daily.dividends]
        last = daily.candles[-1] if paid and daily.candles else None
        trailing = trailing_sum(paid, last.t) if last else None
        return Dividends(
            source=self._charts.source,
            years=[
                YearDividends(year=y.year, amount=round(y.amount, 6), count=y.count)
                for y in by_year(paid)
            ],
            recent=daily.dividends[: -RECENT - 1 : -1],
            last=last and last.t,
            trailing=None if trailing is None else round(trailing, 6),
            trailing_yield=round(trailing / last.c, 6)
            if last and last.c > 0 and trailing is not None
            else None,
        )
