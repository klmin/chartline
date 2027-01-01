"""종목이 지금 어디쯤 있는지 종가만으로 본다: RSI, 이동평균과의 거리, 52주 최고가와의 거리."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise

import numpy as np

from app.analysis.indicators import rsi

RSI_PERIOD = 14
# 이만큼 봉이 없었으면 거래가 멈췄던 것으로 보고 그 앞의 봉을 쓰지 않는다. 가장 긴 연휴보다 길다.
# 야후는 멈춘 종목에도 옛 가격으로 최근 날짜의 봉을 하나 붙인다
GAP = timedelta(days=14)
YEAR = timedelta(weeks=52)


@dataclass(frozen=True)
class Standing:
    """거리는 마지막 종가가 그 값에서 얼마나 떨어져 있는지다(0.1 = 10% 위). 봉이 모자라면 None"""

    as_of: date
    rsi: float | None
    from_ma20: float | None
    from_ma60: float | None
    from_high: float | None  # 52주 가운데 가장 높은 종가. 오늘이면 0


def standing(closes: Mapping[date, float], today: date) -> Standing | None:
    """closes 는 0 보다 큰 종가. 오래 거래가 없었으면 None"""
    days = _unbroken(sorted(closes))
    if len(days) < 2 or today - days[-1] > GAP:
        return None
    last = days[-1]
    values = np.array([closes[day] for day in days], dtype=np.float64)

    def from_ma(period: int) -> float | None:
        return float(values[-1] / values[-period:].mean() - 1) if len(values) >= period else None

    # 1년이 안 된 종목의 최고가는 52주 최고가가 아니다
    full = days[0] <= last - YEAR
    strength = float(rsi(values, RSI_PERIOD)[-1]) if len(values) > RSI_PERIOD else np.nan
    return Standing(
        as_of=last,
        rsi=None if np.isnan(strength) else strength,
        from_ma20=from_ma(20),
        from_ma60=from_ma(60),
        from_high=float(values[-1] / max(closes[d] for d in days if d > last - YEAR) - 1)
        if full
        else None,
    )


def _unbroken(days: list[date]) -> list[date]:
    """마지막으로 오래 멈춘 뒤의 날들"""
    breaks = [i for i, (before, after) in enumerate(pairwise(days), 1) if after - before > GAP]
    return days[breaks[-1] :] if breaks else days
