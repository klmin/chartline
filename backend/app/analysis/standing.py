"""종목이 지금 어디쯤 있는지 종가만으로 본다: RSI, 이동평균과의 거리, 52주 최고가와의 거리."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.analysis.indicators import rsi

RSI_PERIOD = 14
# 마지막 종가가 이만큼 지난 종목(거래정지, 상장폐지)은 "지금"을 말할 수 없다. 설 연휴보다 길게 둔다
STALE = timedelta(days=14)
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
    """closes 는 0 보다 큰 종가. 비었거나 오래됐으면 None"""
    days = sorted(closes)
    if not days or today - days[-1] > STALE:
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
