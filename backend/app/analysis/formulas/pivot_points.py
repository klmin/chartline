"""피벗 포인트(ADR 0016): 끝난 지난주·지난달의 고가·저가·종가로 낸 기준 가격 P 와 위아래 가격(고전식).

ADR 0009 의 피벗(오른쪽 봉으로 확정한 고점·저점, analysis/pivots.py)과는 다른 것이다.
"""

from collections.abc import Callable

import numpy as np

from .bars import on_complete_bars
from .contract import Dates, Formula, Ohlcv, PivotLevel, PivotPeriod, PriceLine

type PeriodKey = Callable[[Dates], Dates]  # 날짜 → 그 날이 든 기간의 첫날(주는 월요일, 월은 1일)


def _week(days: Dates) -> Dates:
    weekday = (days.astype("datetime64[D]").astype(np.int64) + 3) % 7  # 1970-01-01 은 목요일(3)
    monday: Dates = days - weekday
    return monday


def _month(days: Dates) -> Dates:
    return days.astype("datetime64[M]").astype("datetime64[D]")


def _levels(bars: Ohlcv, period_of: PeriodKey, history: int) -> list[PriceLine]:
    if bars.dates is None:
        raise ValueError("피벗 포인트에는 봉별 날짜(Ohlcv.dates)가 필요하다")
    first = max(0, len(bars) - history)
    recent = bars.take(slice(first, len(bars)))
    dates = bars.dates[first:]
    if not np.is_busday(dates).all():  # 월~금 시장이 아니면 기간의 끝을 알 수 없다
        return []

    period = period_of(dates)
    # 다음 평일이 다른 기간이면 그 봉에서 기간이 끝난 줄 안다. 그날이 휴장이면 다음 봉에서야 안다
    closes = period_of(np.busday_offset(dates, 1)) != period
    end = len(dates) if closes[-1] else int(np.searchsorted(period, period[-1]))
    if end == 0:
        return []
    start = int(np.searchsorted(period, period[end - 1]))
    if start == 0:  # 앞 기간의 봉이 없어 첫 봉이 기간의 시작인지 알 수 없다
        return []

    high, low = float(recent.high[start:end].max()), float(recent.low[start:end].min())
    close = float(recent.close[end - 1])
    if low <= 0 or high == low:
        return []
    pivot, width = (high + low + close) / 3, high - low
    levels: tuple[tuple[PivotLevel, float], ...] = (
        ("R2", pivot + width),
        ("R1", 2 * pivot - low),
        ("P", pivot),
        ("S1", 2 * pivot - high),
        ("S2", pivot - width),
    )
    return [
        PriceLine(
            price=price,
            kind="pivot_point",
            touches=None,
            first_touch=None,
            last_touch=None,
            valid_from=first + (end - 1 if closes[end - 1] else end),
            pivot=PivotPeriod(level, first + start, first + end - 1, end - start, high, low, close),
        )
        for level, price in levels
        if price > 0
    ]


def _formula(name: str, title: str, period_of: PeriodKey, history: int) -> Formula:
    return Formula(
        name=name,
        version=1,
        title=title,
        params=(),
        compute=lambda ohlcv, _: on_complete_bars(
            ohlcv, lambda bars: _levels(bars, period_of, history)
        ),
        history_bars=lambda _: history,
    )


# 진행 중인 기간 + 끝난 기간 + 그 앞 기간의 봉 하나
PIVOT_WEEK = _formula("pivot_week", "피벗 포인트(주)", _week, 11)
PIVOT_MONTH = _formula("pivot_month", "피벗 포인트(월)", _month, 47)
