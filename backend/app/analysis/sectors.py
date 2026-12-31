"""업종 ETF 의 세기(ADR 0039). 참고값이고 매매 신호가 아니다."""

import math
from dataclasses import dataclass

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


def strength(close: Series, base: Series) -> Strength:
    """close 와 base 는 같은 날짜로 맞춘 종가. 마지막 봉의 값을 준다"""

    def relative(period: int) -> float:
        return float(excess_return(close, base, period)[-1]) if len(close) > period else math.nan

    return Strength(
        relative_20=relative(SHORT_DAYS),
        relative_60=relative(LONG_DAYS),
        rsi=float(rsi(close, RSI_PERIOD)[-1]),
        from_average=float(distance(close, AVERAGE_PERIOD)[-1]),
    )
