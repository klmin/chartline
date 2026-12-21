"""확정된 고점·저점(피벗). 정의는 ADR 0009.

피벗은 좌우 창(left·right)에서 가장 높은 고가·가장 낮은 저가이고, 오른쪽 확인 봉(right)이 지난 봉에서 확정된다.
잡음 거르기(폭 ≥ k·ATR)도 확정 봉까지의 값만 쓴다 — 어떤 피벗이 있는지는 확정 봉까지의 데이터에만 달려 있다.
`scipy.signal.find_peaks` 의 돌출도는 뒤쪽 봉을 보므로 쓰지 않는다.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

Side = Literal["high", "low"]


@dataclass(frozen=True, order=True)
class Pivot:
    index: int  # 고점·저점 봉
    side: Side
    price: float
    confirmed_at: int  # 이 봉부터 쓸 수 있다(index + right)


def _windows(values: npt.NDArray[np.float64], size: int) -> npt.NDArray[np.float64]:
    return np.lib.stride_tricks.sliding_window_view(values, size)


def confirmed_pivots(
    high: npt.ArrayLike,
    low: npt.ArrayLike,
    atr: npt.ArrayLike,
    *,
    left: int,
    right: int,
    k: float,
) -> list[Pivot]:
    """확정된 피벗을 봉 순서로. 창 안에 같은 최고가·최저가가 여럿이면 가장 왼쪽 봉만 피벗이다(같은 반응을 두 번 세지 않는다).

    창 안에 값이 빠진 봉(NaN)이 있거나 확정 봉의 ATR 이 없으면 그 피벗은 판단하지 않는다."""
    hi = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    vol = np.asarray(atr, dtype=np.float64)
    size = left + right + 1
    if len(hi) < size:
        return []
    hw, lw = _windows(hi, size), _windows(lo, size)
    complete = ~(np.isnan(hw).any(axis=1) | np.isnan(lw).any(axis=1))
    centers = np.arange(left, len(hi) - right)
    threshold = k * vol[centers + right]
    known = complete & np.isfinite(threshold)
    with np.errstate(invalid="ignore"):  # 판단하지 않는 창(NaN)은 known 으로 거른다
        is_high = (
            known & (np.argmax(hw, axis=1) == left) & (hi[centers] - lw.min(axis=1) >= threshold)
        )
        is_low = (
            known & (np.argmin(lw, axis=1) == left) & (hw.max(axis=1) - lo[centers] >= threshold)
        )
    pivots = [Pivot(int(i), "high", float(hi[i]), int(i) + right) for i in centers[is_high]]
    pivots += [Pivot(int(i), "low", float(lo[i]), int(i) + right) for i in centers[is_low]]
    return sorted(pivots)
