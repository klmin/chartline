"""업종 ETF 의 세기(ADR 0039). 참고값이고 매매 신호가 아니다."""

from bisect import bisect_right
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

import numpy as np

from app.analysis.breadth import RSI_PERIOD
from app.analysis.indicators import Series, rsi
from app.analysis.sentiment import distance, excess_return

SHORT_DAYS, LONG_DAYS = 20, 60
AVERAGE_PERIOD = 50


@dataclass(frozen=True)
class Strength:
    """비율은 0.01 = 1%. 봉이 모자라면 NaN"""

    relative_20: float
    relative_60: float
    rsi: float
    from_average: float


def strength(close: Mapping[date, float], base: Mapping[date, float], last: date) -> Strength:
    """last 에는 둘 다 종가가 있어야 한다. last 뒤의 종가는 쓰지 않는다"""
    days = sorted(day for day in close if day <= last)
    shared = [day for day in days if day in base]
    trading_days = sorted(day for day in {*close, *base} if day <= last)

    def relative(period: int) -> float:
        """한쪽에 봉이 빠진 날도 거래일로 센다. 안 세면 하루 더 앞과 견주게 된다. 시작일의 봉이 빠졌으면 둘 다
        그 앞의 날로 옮긴다"""
        if len(trading_days) <= period:
            return float("nan")
        start = bisect_right(shared, trading_days[-1 - period]) - 1
        if start < 0:
            return float("nan")
        ends = [shared[start], last]
        return float(excess_return(_series(close, ends), _series(base, ends), 1)[-1])

    own = _series(close, days)
    return Strength(
        relative_20=relative(SHORT_DAYS),
        relative_60=relative(LONG_DAYS),
        rsi=float(rsi(own, RSI_PERIOD)[-1]),
        from_average=float(distance(own, AVERAGE_PERIOD)[-1]),
    )


def _series(close: Mapping[date, float], days: list[date]) -> Series:
    return np.array([close[day] for day in days], dtype=np.float64)
