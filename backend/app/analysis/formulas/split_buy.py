"""분할매수 가격(ADR 0011): 종가 아래 지지선을 ATR 간격으로 고르고, 없으면 ATR 로 채운다."""

from collections.abc import Sequence
from itertools import accumulate

import numpy as np

from .bars import on_complete_bars
from .contract import BuyStep, Formula, Ohlcv, Params, ParamSpec, PriceLine
from .support_resistance import (
    ATR_PERIOD,
    PIVOT_PARAMS,
    Snapshot,
    grouped_lines,
    history_bars,
    snapshot,
)

# ATR 이 종가의 이 비율보다 작으면 내지 않는다. Wilder ATR 은 거래정지로 가격이 멈춰도 0 이 되지 않고 줄기만 해,
# 모든 차수가 사실상 같은 가격이 된다
MIN_ATR_RATIO = 0.0005
# 종가의 이 비율 이하는 0 으로 본다(0.4 에서 0.1 을 네 번 빼면 부동소수 오차로 양수가 남는다)
ZERO_RATIO = 1e-6


def ladder(
    supports: Sequence[PriceLine], *, end: int, atr_end: float, close_end: float, params: Params
) -> list[PriceLine]:
    """1차부터의 매수선과 손절선. 차수마다 이전 가격(1차는 종가)의 gap~max_gap·ATR 아래에서 가장 가까운 지지선을 쓰고,
    없으면 딱 gap·ATR 아래로 한다. 0 이하 가격은 내지 않는다"""
    if not (np.isfinite(close_end) and np.isfinite(atr_end) and close_end > 0):
        return []
    if atr_end < close_end * MIN_ATR_RATIO:
        return []
    zero = close_end * ZERO_RATIO
    picked: list[tuple[float, PriceLine | None]] = []
    previous = close_end
    for _ in range(int(params["steps"])):
        limit = previous - params["gap"] * atr_end
        floor = previous - params["max_gap"] * atr_end
        support = max(
            (s for s in supports if floor <= s.price <= limit), key=lambda s: s.price, default=None
        )
        previous = support.price if support else limit
        if previous <= zero:
            break
        picked.append((previous, support))
    if not picked:
        return []

    shares = [1 + params["ramp"] * i for i in range(len(picked))]
    # 비중은 금액 기준이라 평균단가 = 쓴 금액 / 산 수량(가격의 가중 조화평균)
    spent = accumulate(shares)
    bought = accumulate(share / price for share, (price, _) in zip(shares, picked, strict=True))
    averages = [money / count for money, count in zip(spent, bought, strict=True)]
    lines = [
        PriceLine(
            price=price,
            kind="buy",
            touches=support.touches if support else None,
            first_touch=support.first_touch if support else None,
            last_touch=support.last_touch if support else None,
            valid_from=support.valid_from if support else end,
            buy=BuyStep(
                step=i + 1,
                weight=shares[i] / sum(shares),
                average_price=averages[i],
                source="support" if support else "atr",
            ),
        )
        for i, (price, support) in enumerate(picked)
    ]
    stop = picked[-1][0] - params["stop"] * atr_end
    if stop > zero:
        lines.append(
            PriceLine(stop, "stop", None, None, None, end, loss_rate=1 - stop / averages[-1])
        )
    return lines


def ladder_at(at: Snapshot, params: Params) -> list[PriceLine]:
    """at 시점까지 확정된 피벗으로 낸 매수선과 손절선(백테스트가 봉마다 부른다)"""
    lines = grouped_lines(**at._asdict(), params=params)
    return ladder(
        [x for x in lines if x.kind == "support"],
        end=at.end,
        atr_end=at.atr_end,
        close_end=at.close_end,
        params=params,
    )


def split_buy(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 매수선(1차부터)과 손절선"""
    return on_complete_bars(ohlcv, lambda bars: ladder_at(snapshot(bars, params), params))


SPLIT_BUY = Formula(
    name="split_buy",
    version=1,
    title="분할매수 가격",
    params=(
        ParamSpec("steps", 3, 1, 5, "차수", integer=True),
        ParamSpec("gap", 1.0, 0.25, 5.0, f"차수 사이 최소 간격(ATR{ATR_PERIOD} 배수)"),
        ParamSpec("max_gap", 3.0, 0.25, 20.0, f"지지선을 찾는 최대 간격(ATR{ATR_PERIOD} 배수)"),
        ParamSpec("ramp", 0.0, 0.0, 2.0, "비중 증가(0 = 균등, 1 = 1:2:3)"),
        ParamSpec("stop", 1.0, 0.25, 5.0, f"손절: 마지막 차수 아래(ATR{ATR_PERIOD} 배수)"),
        *PIVOT_PARAMS,
    ),
    compute=split_buy,
    history_bars=history_bars,
)
