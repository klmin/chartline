"""종목 비교: 같은 날을 0% 로 놓은 수익률(수정주가, 각 종목의 통화 기준).

거래일이 시장마다 달라 기준일을 종목마다 따로 잡으면 기간이 어긋난다. 모든 종목에 봉이 생긴 첫날을 함께 쓰고,
그날 쉰 종목은 바로 앞 종가를 기준으로 삼는다."""

import asyncio
from bisect import bisect_right
from collections.abc import Sequence
from datetime import date
from itertools import combinations

from pydantic import BaseModel, Field

from app.analysis.backtest import performance
from app.analysis.correlation import return_correlation
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, Symbol
from app.services.chart.bars import period_start
from app.services.chart.chart import EARLIEST, ChartService

MAX_COMPARED = 5


class ReturnPoint(BaseModel):
    t: date
    v: float = Field(description="기준일 종가 대비 수익률(0.1 = 10%)")


class ComparedSymbol(BaseModel):
    symbol: Symbol
    total_return: float = Field(description="마지막 봉까지의 수익률")
    max_drawdown: float = Field(description="기준일 뒤 고점(종가) 대비 가장 크게 내린 폭(양수)")
    points: list[ReturnPoint] = Field(description="기준일부터의 봉. 거래일은 종목마다 다르다")


class PairCorrelation(BaseModel):
    a: str
    b: str
    value: float | None = Field(
        description="기준일부터 주간 수익률의 상관계수(-1~1). 함께 거래한 이어진 주가 모자라거나 가격이 그대로면 null"
    )
    weeks: int = Field(description="계산에 쓴 주간 수익률의 수")


class Comparison(BaseModel):
    """unavailable 은 비교하지 못한 종목의 코드: 없는 종목, 기간에 시세가 없는 종목, 기준일 앞에서 시세가 끝난 종목"""

    source: str
    base_date: date | None
    items: list[ComparedSymbol]
    correlations: list[PairCorrelation] = Field(description="items 의 모든 짝. a 가 앞 종목")
    unavailable: list[str]


def base_date(histories: Sequence[list[Candle]], start: date) -> date | None:
    """start 부터 봉이 있는 종목들이 모두 봉을 가진 첫날"""
    firsts = [next((c.t for c in candles if c.t >= start), None) for candles in histories]
    return max((day for day in firsts if day), default=None)


def compare_to(
    symbol: Symbol, candles: list[Candle], start: date, base: date
) -> ComparedSymbol | None:
    at = bisect_right(candles, base, key=lambda c: c.t) - 1
    # 기준일 앞에서 끝났거나, 기준 가격이 0 이하면(2020년 WTI) 수익률이 뜻을 갖지 못한다
    if at < 0 or candles[at].t < start or candles[-1].t < base or candles[at].c <= 0:
        return None
    period = candles[at:]
    ratios = [c.c / period[0].c for c in period]
    result = performance(ratios)
    return ComparedSymbol(
        symbol=symbol,
        total_return=round(result.total_return, 6),
        max_drawdown=round(result.max_drawdown, 6),
        points=[
            ReturnPoint(t=max(c.t, base), v=round(ratio - 1, 6))
            for c, ratio in zip(period, ratios, strict=True)
        ],
    )


def weekly_closes(candles: list[Candle], base: date) -> dict[int, float]:
    """주 번호 → 그 주의 마지막 종가. base 가 든 주부터"""
    return {period_start(c.t, "1w").toordinal() // 7: c.c for c in candles if c.t >= base}


def correlations(histories: dict[str, list[Candle]], base: date) -> list[PairCorrelation]:
    weekly = {code: weekly_closes(candles, base) for code, candles in histories.items()}
    pairs = [(a, b, return_correlation(weekly[a], weekly[b])) for a, b in combinations(weekly, 2)]
    return [
        PairCorrelation(
            a=a, b=b, value=None if c.value is None else round(c.value, 4), weeks=c.count
        )
        for a, b, c in pairs
    ]


class CompareService:
    def __init__(self, charts: ChartService) -> None:
        self._charts = charts

    async def compare(self, codes: Sequence[str], start: date, end: date) -> Comparison:
        """codes 는 중복 없는 대문자 코드. 제공처 장애면 ProviderError — 일부만 비교해 보이지 않는다"""
        histories, symbols = await asyncio.gather(
            asyncio.gather(*(self._history(code, end) for code in codes)),
            asyncio.gather(*(self._charts.symbol(code) for code in codes)),
        )
        base = base_date(histories, start)
        found = [
            base and compare_to(symbol, candles, start, base)
            for symbol, candles in zip(symbols, histories, strict=True)
        ]
        compared = {
            code: candles
            for code, candles, item in zip(codes, histories, found, strict=True)
            if item
        }
        return Comparison(
            source=self._charts.source,
            base_date=base,
            items=[item for item in found if item],
            correlations=correlations(compared, base) if base else [],
            unavailable=[code for code, item in zip(codes, found, strict=True) if not item],
        )

    async def _history(self, code: str, end: date) -> list[Candle]:
        """차트가 받아 둔 전체 이력을 함께 쓴다 — 캐시가 남은 동안은 기간을 바꿔도 다시 받지 않는다"""
        try:
            return (await self._charts.candles(code, EARLIEST, end)).candles
        except CandlesNotFoundError:
            return []
