"""일봉을 주봉·월봉·연봉으로 묶는다. 봉 날짜는 묶은 봉 중 마지막 거래일이다.

제공처의 주봉·월봉·연봉을 받지 않는 이유: 배당 반영과 빠진 날 처리가 일봉과 달라지고, 일봉 캐시를 함께 쓸 수 없다."""

from collections.abc import Iterable
from datetime import date, timedelta
from itertools import groupby
from typing import Literal

from app.market.schemas import Candle, DailyCandles, Dividend

Interval = Literal["1d", "1w", "1mo", "1y"]
# 봉 하나에 든 거래일의 상한
TRADING_DAYS: dict[Interval, int] = {"1d": 1, "1w": 5, "1mo": 23, "1y": 262}


def period_start(day: date, interval: Interval) -> date:
    """그 날이 든 봉의 첫 날짜. 주는 월요일부터다"""
    if interval == "1w":
        return day - timedelta(days=day.weekday())
    if interval == "1mo":
        return day.replace(day=1)
    return day.replace(month=1, day=1) if interval == "1y" else day


def _total(values: Iterable[float | None]) -> float | None:
    """아는 날의 합. 하나도 모르면 null"""
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def _merge(days: list[Candle]) -> Candle:
    return Candle(
        t=days[-1].t,
        o=days[0].o,
        h=max(c.h for c in days),
        l=min(c.l for c in days),
        c=days[-1].c,
        v=_total(c.v for c in days),
    )


def dividends_by_bar(
    bars: Iterable[Candle], dividends: Iterable[Dividend], interval: Interval
) -> list[Dividend]:
    """봉마다 그 봉에 든 배당락일의 배당금 합. t 는 봉의 날짜다. 봉이 없는 날의 배당은 다른 봉에 붙이지 않고 뺀다"""
    bar_of = {period_start(bar.t, interval): bar.t for bar in bars}
    sums: dict[date, float] = {}
    for dividend in dividends:
        if (bar := bar_of.get(period_start(dividend.t, interval))) is not None:
            sums[bar] = sums.get(bar, 0) + dividend.amount
    return [Dividend(t=t, amount=round(amount, 6)) for t, amount in sums.items()]


def resample(daily: DailyCandles, interval: Interval) -> DailyCandles:
    """마지막 봉은 그 주·달·해가 끝나지 않았으면 지금까지의 값이다"""
    if interval == "1d":
        return daily
    # 거래대금은 모르면 통째로 비어 온다
    amounts = daily.amounts or [None] * len(daily.candles)
    days = zip(daily.candles, amounts, strict=True)
    groups = [list(g) for _, g in groupby(days, key=lambda day: period_start(day[0].t, interval))]
    return DailyCandles(
        candles=[_merge([candle for candle, _ in group]) for group in groups],
        missing=daily.missing,
        cut=daily.cut,
        amounts=[_total(amount for _, amount in group) for group in groups]
        if daily.amounts
        else [],
    )
