"""과매도 반등 매수(ADR 0023): RSI 가 과매도 기준을 다시 넘는 가격에서 산다."""

import numpy as np

from app.analysis.indicators import SEED_DECAY, Series, atr

from .bars import on_complete_bars
from .contract import Entry, Formula, Ohlcv, Params, ParamSpec, PriceLine
from .support_resistance import ATR_PERIOD
from .trade import ATR_BARS, SAME_RATIO, TRADE_PARAMS, trade_lines


def oversold(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 매수·손절·목표선. 과매도가 아니면 빈 목록"""
    return on_complete_bars(ohlcv, lambda bars: _lines(bars, params))


def _lines(bars: Ohlcv, params: Params) -> list[PriceLine]:
    period = int(params["period"])
    if len(bars) <= period or bars.low[-period - 1 :].min() <= 0:
        return []
    end = len(bars) - 1
    close = float(bars.close[end])
    price = close + _gain_to_level(bars.close, period, params["level"])
    if price <= close * (1 + SAME_RATIO):  # RSI 가 level 이상이다
        return []
    return trade_lines(
        price,
        Entry("rsi", period),
        end=end,
        atr_end=float(atr(bars.high, bars.low, bars.close, ATR_PERIOD)[end]),
        close_end=close,
        params=params,
    )


def _gain_to_level(close: Series, period: int, level: float) -> float:
    """다음 봉이 이만큼 오르면 RSI(period)가 꼭 level 이 된다. 지금 RSI 가 level 보다 낮을 때만 양수다.

    다음 봉의 평균은 상승 ((n-1)U + x)/n, 하락 (n-1)D/n 이고, RSI = level 은 상승 = 하락·level/(100-level) 이다"""
    change = np.diff(close)
    up, down = (_wilder_mean(np.maximum(x, 0), period) for x in (change, -change))
    return (period - 1) * (level / (100 - level) * down - up)


def _wilder_mean(values: Series, period: int) -> float:
    """RSI 와 같은 Wilder 평활의 마지막 값. 처음 period 개의 단순평균에서 시작한다"""
    mean = float(values[:period].mean())
    for value in values[period:].tolist():
        mean += (value - mean) / period
    return mean


OVERSOLD = Formula(
    name="oversold",
    version=1,
    title="과매도 반등 매수",
    params=(
        ParamSpec("period", 14, 5, 30, "RSI 기간(봉)", integer=True),
        ParamSpec("level", 30, 10, 40, "과매도 기준(RSI). 매수가도 이 값으로 정한다"),
        *TRADE_PARAMS,
    ),
    compute=oversold,
    history_bars=lambda params: max(int(params["period"]) * (SEED_DECAY + 1), ATR_BARS),
    order="stop",
)
