"""매수가 하나에 손절가와 목표가를 붙인다(ADR 0021). 매매 방식 계산식이 함께 쓴다."""

import numpy as np

from app.analysis.indicators import SEED_DECAY

from .contract import Entry, Params, ParamSpec, PriceLine
from .split_buy import MIN_ATR_RATIO, ZERO_RATIO
from .support_resistance import ATR_PERIOD

ATR_BARS = ATR_PERIOD * (SEED_DECAY + 1)  # ATR 워밍업(첫 평균 + 시작점 영향이 사라질 때까지)

# 종가의 이 비율까지는 같은 값으로 본다. 거래정지로 종가가 멈추면 평균의 부동소수 오차가 신호로 보인다
SAME_RATIO = 1e-6

TRADE_PARAMS = (
    ParamSpec("stop", 1.5, 0.25, 5.0, f"손절: 매수가 아래(ATR{ATR_PERIOD} 배수)"),
    ParamSpec("reward", 2.0, 0.5, 10.0, "목표: 매수가 위(손절 폭의 배수)"),
)


def trade_lines(
    price: float, entry: Entry, *, end: int, atr_end: float, close_end: float, params: Params
) -> list[PriceLine]:
    """매수·손절·목표선. 가격이 거의 움직이지 않으면 빈 목록이고, 손절가가 0 이하면 매수선만 낸다"""
    if not (np.isfinite(atr_end) and atr_end >= close_end * MIN_ATR_RATIO):
        return []
    risk = params["stop"] * atr_end
    lines = [PriceLine(price, "buy", None, None, None, end, entry=entry)]
    if price - risk > close_end * ZERO_RATIO:
        gain = params["reward"] * risk
        lines += [
            PriceLine(price - risk, "stop", None, None, None, end, loss_rate=risk / price),
            PriceLine(price + gain, "target", None, None, None, end, gain_rate=gain / price),
        ]
    return lines
