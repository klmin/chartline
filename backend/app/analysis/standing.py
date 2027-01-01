"""종목이 지금 어디쯤 있는지: RSI, 이동평균과의 거리. 정의는 차트의 지표와 같다."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from app.analysis.indicators import rsi, sma

RSI_PERIOD = 14


@dataclass(frozen=True)
class Standing:
    """거리는 마지막 종가가 그 평균에서 얼마나 떨어져 있는지다(0.1 = 10% 위). 봉이 모자라면 None"""

    rsi: float | None
    from_ma20: float | None
    from_ma60: float | None


def standing(closes: Sequence[float]) -> Standing:
    """closes 는 날짜순이고 0 보다 크다"""
    values = np.array(closes, dtype=np.float64)

    def last(series: np.ndarray) -> float | None:
        return float(series[-1]) if len(series) and np.isfinite(series[-1]) else None

    def from_ma(period: int) -> float | None:
        average = last(sma(values, period))
        return float(values[-1]) / average - 1 if average else None

    return Standing(rsi=last(rsi(values, RSI_PERIOD)), from_ma20=from_ma(20), from_ma60=from_ma(60))
