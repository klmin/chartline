"""ETF 의 세기(ADR 0039). 참고값이고 매매 신호가 아니다."""

import math
from dataclasses import dataclass

import numpy as np

from app.analysis.breadth import RSI_PERIOD
from app.analysis.indicators import Series, rsi
from app.analysis.sentiment import distance, excess_return

SHORT_DAYS, LONG_DAYS = 20, 60
AVERAGE_PERIOD = 50


@dataclass(frozen=True)
class Strength:
    """비율은 0.01 = 1%. 봉이 모자라면 NaN"""

    return_20: float
    return_60: float
    rsi: float
    from_average: float


def strength(close: Series, base: Series | None = None) -> Strength:
    """마지막 봉의 값을 준다. base(close 와 같은 날짜로 맞춘 종가)를 주면 수익률에서 base 의 수익률을 뺀다"""
    if base is None:
        base = np.ones(len(close))  # 수익률이 0 이라 빼도 그대로다

    def period_return(period: int) -> float:
        return float(excess_return(close, base, period)[-1]) if len(close) > period else math.nan

    return Strength(
        return_20=period_return(SHORT_DAYS),
        return_60=period_return(LONG_DAYS),
        rsi=float(rsi(close, RSI_PERIOD)[-1]),
        from_average=float(distance(close, AVERAGE_PERIOD)[-1]),
    )
