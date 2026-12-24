"""빠진 봉 처리: 계산식이 공통으로 쓴다."""

from collections.abc import Callable
from dataclasses import replace

import numpy as np

from .contract import Ohlcv, PriceLine


def on_complete_bars(ohlcv: Ohlcv, compute: Callable[[Ohlcv], list[PriceLine]]) -> list[PriceLine]:
    """고가·저가·종가가 빠진 봉은 빼고 계산하고 봉 번호는 원래대로 돌린다
    (TA-Lib ATR 은 NaN 하나로 그 뒤가 전부 NaN 이 된다). 남는 봉이 없으면 빈 목록"""
    kept = np.flatnonzero(
        np.isfinite(ohlcv.high) & np.isfinite(ohlcv.low) & np.isfinite(ohlcv.close)
    )
    if len(kept) == 0:
        return []
    if len(kept) == len(ohlcv):
        return compute(ohlcv)
    at: list[int] = kept.tolist()
    return [
        replace(
            x,
            first_touch=None if x.first_touch is None else at[x.first_touch],
            last_touch=None if x.last_touch is None else at[x.last_touch],
            valid_from=at[x.valid_from],
            swing=x.swing and replace(x.swing, start=at[x.swing.start], end=at[x.swing.end]),
            pivot=x.pivot and replace(x.pivot, start=at[x.pivot.start], end=at[x.pivot.end]),
            profile=x.profile and replace(x.profile, start=at[x.profile.start]),
        )
        for x in compute(ohlcv.take(kept))
    ]
