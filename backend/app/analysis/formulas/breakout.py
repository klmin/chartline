"""돌파 매수(ADR 0022): 최근 최고가를 넘으면 산다."""

from app.analysis.indicators import atr

from .bars import on_complete_bars
from .contract import Entry, Formula, Ohlcv, Params, ParamSpec, PriceLine
from .support_resistance import ATR_PERIOD
from .trade import ATR_BARS, TRADE_PARAMS, trade_lines


def breakout(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 매수·손절·목표선. 다음 봉부터 매수가를 넘으면 산다"""
    return on_complete_bars(ohlcv, lambda bars: _lines(bars, params))


def _lines(bars: Ohlcv, params: Params) -> list[PriceLine]:
    lookback = int(params["lookback"])
    if len(bars) < lookback or bars.low[-lookback:].min() <= 0:
        return []
    end = len(bars) - 1
    close = float(bars.close[end])
    return trade_lines(
        max(float(bars.high[-lookback:].max()), close),  # 종가가 고가보다 높은 봉이 드물게 있다
        Entry("high", lookback),
        end=end,
        atr_end=float(atr(bars.high, bars.low, bars.close, ATR_PERIOD)[end]),
        close_end=close,
        params=params,
    )


BREAKOUT = Formula(
    name="breakout",
    version=1,
    title="돌파 매수",
    params=(
        ParamSpec("lookback", 20, 5, 250, "최고가를 찾는 봉 수", integer=True),
        *TRADE_PARAMS,
    ),
    compute=breakout,
    history_bars=lambda params: max(int(params["lookback"]), ATR_BARS),
    order="stop",
)
