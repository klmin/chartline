"""피보나치 되돌림(ADR 0015): 최근 lookback 봉의 최고가와 최저가를 잇고 정해진 비율로 나눈다."""

import numpy as np
import numpy.typing as npt

from .bars import on_complete_bars
from .contract import Formula, Ohlcv, Params, ParamSpec, PriceLine, Swing

RATIOS = (0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0)  # 0 은 도착점, 1 은 시작점
MIN_WIDTH = 0.01  # 종가 대비 구간 폭. 이보다 좁으면 선이 사실상 겹친다


def fibonacci(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 되돌림 선(비율 순서). 낼 수 없으면 빈 목록"""
    return on_complete_bars(ohlcv, lambda bars: _levels(bars, int(params["lookback"])))


def _levels(bars: Ohlcv, lookback: int) -> list[PriceLine]:
    first = len(bars) - lookback
    if first < 0:
        return []
    high, low = bars.high[first:], bars.low[first:]
    top, bottom = _latest(high, high.max()), _latest(low, low.min())
    highest, lowest = float(high[top]), float(low[bottom])
    if top == bottom or lowest <= 0 or highest - lowest < MIN_WIDTH * bars.close[-1]:
        return []
    (start, start_price), (end, end_price) = sorted([(top, highest), (bottom, lowest)])
    return [
        PriceLine(
            price=end_price - ratio * (end_price - start_price),
            kind="fibonacci",
            touches=None,
            first_touch=None,
            last_touch=None,
            valid_from=first + end,
            swing=Swing(
                ratio=ratio,
                start=first + start,
                start_price=start_price,
                end=first + end,
                end_price=end_price,
                truncated=start == 0,
            ),
        )
        for ratio in RATIOS
    ]


def _latest(values: npt.NDArray[np.float64], target: np.float64) -> int:
    """같은 값이 여럿이면 가장 최근 봉"""
    return int(np.flatnonzero(values == target)[-1])


FIBONACCI = Formula(
    name="fibonacci",
    version=1,
    title="피보나치 되돌림",
    params=(ParamSpec("lookback", 120, 20, 500, "최고가·최저가를 찾는 최근 봉 수", integer=True),),
    compute=fibonacci,
    history_bars=lambda params: int(params["lookback"]),
)
