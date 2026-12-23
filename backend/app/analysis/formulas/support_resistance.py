"""지지선·저항선(ADR 0009): 확정된 피벗을 ATR 폭으로 묶어 여러 번 반응한 가격대를 찾는다."""

from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from app.analysis.indicators import SEED_DECAY, atr
from app.analysis.pivots import Pivot, confirmed_pivots

from .bars import on_complete_bars
from .contract import Formula, Ohlcv, Params, ParamSpec, PriceLine

ATR_PERIOD = 14


class Snapshot(NamedTuple):
    """기준 봉(마지막 봉) 시점에 선을 정하는 데 필요한 값"""

    pivots: Sequence[Pivot]
    end: int
    atr_end: float
    close_end: float


def snapshot(ohlcv: Ohlcv, params: Params) -> Snapshot:
    """빠진 봉이 없는, 비어 있지 않은 입력의 마지막 봉 시점"""
    vol = atr(ohlcv.high, ohlcv.low, ohlcv.close, ATR_PERIOD)
    pivots = confirmed_pivots(
        ohlcv.high,
        ohlcv.low,
        vol,
        left=int(params["left"]),
        right=int(params["right"]),
        k=params["k"],
    )
    end = len(ohlcv) - 1
    return Snapshot(pivots, end, float(vol[end]), float(ohlcv.close[end]))


def grouped_lines(
    pivots: Sequence[Pivot], *, end: int, atr_end: float, close_end: float, params: Params
) -> list[PriceLine]:
    """end 봉 시점의 모든 선(낮은 가격부터): 최근 lookback 봉의 피벗을 낮은 가격부터 묶는다. 묶음의 가장 낮은 가격과 tol·ATR
    이하로 차이 나면 같은 묶음이다(묶음 폭이 tol·ATR 을 넘지 않는다. 이웃끼리만 비교하면 촘촘한 구간이 끝없이 이어진다).

    반응이 min_touches 번 이상인 묶음의 평균 가격이 선이다. 종가 이하는 지지, 위는 저항"""
    if not (np.isfinite(atr_end) and np.isfinite(close_end)):
        return []
    recent = sorted(
        (p for p in pivots if p.confirmed_at <= end and p.index > end - params["lookback"]),
        key=lambda p: (p.price, p.index),
    )
    groups: list[list[Pivot]] = []
    for p in recent:
        if groups and p.price - groups[-1][0].price <= params["tol"] * atr_end:
            groups[-1].append(p)
        else:
            groups.append([p])
    min_touches = int(params["min_touches"])
    return [_line(g, close_end, min_touches) for g in groups if len(g) >= min_touches]


def lines_from_pivots(
    pivots: Sequence[Pivot], *, end: int, atr_end: float, close_end: float, params: Params
) -> list[PriceLine]:
    """화면에 보일 선: grouped_lines 에서 지지·저항 각각 종가에 가까운 순으로 max_lines 개"""
    lines = grouped_lines(pivots, end=end, atr_end=atr_end, close_end=close_end, params=params)
    nearest = sorted(lines, key=lambda line: (abs(line.price - close_end), line.price))
    limit = int(params["max_lines"])
    return [
        line
        for kind in ("support", "resistance")
        for line in [x for x in nearest if x.kind == kind][:limit]
    ]


def _line(group: Sequence[Pivot], close_end: float, min_touches: int) -> PriceLine:
    price = sum(p.price for p in group) / len(group)
    return PriceLine(
        price=price,
        kind="support" if price <= close_end else "resistance",
        touches=len(group),
        first_touch=min(p.index for p in group),
        last_touch=max(p.index for p in group),
        valid_from=sorted(p.confirmed_at for p in group)[
            min_touches - 1
        ],  # min_touches 번째 반응이 확정된 봉
    )


def support_resistance(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 지지·저항선"""
    return on_complete_bars(
        ohlcv, lambda bars: lines_from_pivots(**snapshot(bars, params)._asdict(), params=params)
    )


def history_bars(params: dict[str, float]) -> int:
    """lookback + 피벗 창 + ATR 워밍업(Wilder 평활 시작점 영향이 1e-6 아래)"""
    return int(params["lookback"] + params["left"] + params["right"]) + SEED_DECAY * ATR_PERIOD


# 피벗·묶기 파라미터. 이 정의를 함께 쓰는 계산식(분할매수)도 같은 이름·기본값으로 노출한다
PIVOT_PARAMS = (
    ParamSpec("left", 5, 2, 20, "피벗 왼쪽 창(봉)", integer=True),
    ParamSpec("right", 5, 2, 20, "피벗 오른쪽 창 = 확정까지 기다리는 봉 수", integer=True),
    ParamSpec("k", 1.0, 0.0, 5.0, f"피벗 최소 폭(ATR{ATR_PERIOD} 배수)"),
    ParamSpec("tol", 0.5, 0.1, 2.0, f"묶음 폭(마지막 봉 ATR{ATR_PERIOD} 배수)"),
    ParamSpec("min_touches", 2, 1, 10, "선이 되는 최소 반응 횟수", integer=True),
    ParamSpec("lookback", 250, 50, 1000, "피벗을 찾는 최근 봉 수", integer=True),
)

# 피벗·묶기 정의를 바꾸면 split_buy 의 version 도 함께 올린다(ADR 0011 6항)
SUPPORT_RESISTANCE = Formula(
    name="support_resistance",
    version=1,
    title="지지선·저항선",
    params=(
        *PIVOT_PARAMS,
        ParamSpec("max_lines", 3, 1, 10, "지지·저항 각각 최대 개수", integer=True),
    ),
    compute=support_resistance,
    history_bars=history_bars,
)
