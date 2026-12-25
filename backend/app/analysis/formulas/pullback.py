"""눌림목 매수(ADR 0021): 상승 추세일 때 종가 아래 가장 가까운 이동평균에서 산다."""

from app.analysis.indicators import atr, sma

from .bars import on_complete_bars
from .contract import Entry, Formula, Ohlcv, Params, ParamSpec, PriceLine
from .support_resistance import ATR_PERIOD
from .trade import ATR_BARS, TRADE_PARAMS, trade_lines

# 종가의 이 비율까지는 같은 값으로 본다. 거래정지로 종가가 멈추면 이동평균의 부동소수 오차가 추세로 보인다
SAME_RATIO = 1e-6


def pullback(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 매수·손절·목표선. 상승 추세가 아니면 빈 목록"""
    return on_complete_bars(ohlcv, lambda bars: _lines(bars, params))


def _lines(bars: Ohlcv, params: Params) -> list[PriceLine]:
    fast, slow, slope = (int(params[name]) for name in ("fast", "slow", "slope"))
    window = slow + slope
    if fast >= slow or len(bars) < window or bars.low[-window:].min() <= 0:
        return []
    end = len(bars) - 1
    close = float(bars.close[end])
    slow_ma = sma(bars.close, slow)
    fast_end, slow_end = float(sma(bars.close, fast)[end]), float(slow_ma[end])
    same = close * SAME_RATIO
    if min(close - slow_end, fast_end - slow_end, slow_end - slow_ma[end - slope]) <= same:
        return []
    price, period = (fast_end, fast) if fast_end <= close + same else (slow_end, slow)
    return trade_lines(
        price,
        Entry("ma", period),
        end=end,
        atr_end=float(atr(bars.high, bars.low, bars.close, ATR_PERIOD)[end]),
        close_end=close,
        params=params,
    )


PULLBACK = Formula(
    name="pullback",
    version=1,
    title="눌림목 매수",
    params=(
        ParamSpec("fast", 20, 5, 60, "짧은 이동평균(봉). slow 보다 작아야 한다", integer=True),
        ParamSpec("slow", 60, 20, 240, "긴 이동평균(봉)", integer=True),
        ParamSpec("slope", 20, 1, 60, "긴 이동평균이 올랐는지 견줄 봉 수", integer=True),
        *TRADE_PARAMS,
    ),
    compute=pullback,
    history_bars=lambda params: max(int(params["slow"] + params["slope"]), ATR_BARS),
)
