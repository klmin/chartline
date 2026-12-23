"""분할매수 백테스트(ADR 0013): 전날 확정된 가격에 다음 날 지정가로 사고, 순서를 모르면 불리한 쪽으로 체결한다."""

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from app.analysis.formulas import Ohlcv, Params, PriceLine
from app.analysis.formulas.split_buy import ladder_at
from app.analysis.formulas.support_resistance import ATR_PERIOD, Snapshot
from app.analysis.indicators import atr
from app.analysis.pivots import confirmed_pivots

RULES_VERSION = 1  # 체결·익절·비용 규칙이 바뀌면 올린다(캐시 키)

ExitReason = Literal["take", "stop", "time"]


@dataclass(frozen=True)
class Rules:
    take: float = 2.0  # 익절: 평균단가 위 ATR 배수
    max_hold: int = 60  # 1차가 체결된 봉을 1 로 세어 이 봉의 종가에 판다
    cost: float = 0.0015  # 살 때와 팔 때 각각


@dataclass(frozen=True)
class Fill:
    bar: int
    step: int
    price: float
    weight: float  # 전체 금액 중 비율


@dataclass(frozen=True)
class Trade:
    """묶음 하나. reason 이 None 이면 마지막 봉까지 팔지 않아 그 종가로 평가한 것이다"""

    fills: tuple[Fill, ...]
    end_bar: int
    end_price: float
    reason: ExitReason | None
    return_rate: float  # 준비한 돈 전체 대비, 비용 포함

    @property
    def bars_held(self) -> int:
        return self.end_bar - self.fills[0].bar + 1


@dataclass(frozen=True)
class Performance:
    total_return: float
    max_drawdown: float  # 0.2 = 고점 대비 20% 하락


@dataclass(frozen=True)
class BacktestResult:
    strategy: Performance
    hold: Performance  # 첫 봉 시가에 전액 사서 마지막 종가까지
    trades: list[Trade]  # 끝난 묶음
    open_trade: Trade | None
    first_bar: int
    last_bar: int
    bars: int
    bars_held: int
    ambiguous_bars: int  # 익절가에 닿았지만 순서를 몰라(또는 새로 산 날이라) 불리한 쪽으로 본 봉


@dataclass
class _Position:
    """1차 체결을 기다리거나 보유 중인 묶음. 차수·손절가·ATR 은 1차가 체결된 뒤 바뀌지 않는다"""

    waiting: list[PriceLine]
    stop: float | None
    atr: float
    fills: list[Fill] = field(default_factory=list)

    def fill(self, bar: int, open_: float, low: float) -> bool:
        reached = [x for x in self.waiting if low <= x.price]
        self.waiting = self.waiting[len(reached) :]
        self.fills += [
            Fill(bar, x.buy.step, min(open_, x.price), x.buy.weight) for x in reached if x.buy
        ]
        return bool(reached)

    def target(self, take: float) -> float:
        spent = sum(f.weight for f in self.fills)
        return spent / sum(f.weight / f.price for f in self.fills) + take * self.atr

    def value(self, price: float, cost: float) -> float:
        """모두 price 에 팔았을 때의 돈(체결되지 않은 차수의 현금 포함). 시작 금액이 1 이다"""
        cash = 1 - sum(f.weight for f in self.fills)
        shares = sum(f.weight / (f.price * (1 + cost)) for f in self.fills)
        return cash + shares * price * (1 - cost)

    def close(self, bar: int, price: float, reason: ExitReason | None, cost: float) -> Trade:
        return Trade(tuple(self.fills), bar, price, reason, self.value(price, cost) - 1)


def run_backtest(ohlcv: Ohlcv, params: Params, rules: Rules, start: int) -> BacktestResult | None:
    """start 봉부터 끝까지. 앞의 봉은 가격 계산에만 쓴다. params 는 split_buy 의 파라미터(Formula.resolve 결과).

    빠진 봉(NaN)이 없는 입력만 받는다. 가격이 0 이하인 봉은 건너뛴다. 쓸 수 있는 봉이 없으면 None"""
    prices = np.array([ohlcv.open, ohlcv.high, ohlcv.low, ohlcv.close])
    if not np.isfinite(prices).all():
        raise ValueError("빠진 봉(NaN)은 빼고 넘긴다")
    vol = atr(ohlcv.high, ohlcv.low, ohlcv.close, ATR_PERIOD)
    # 피벗은 확정 봉까지의 값에만 달려 있어 한 번만 찾는다. grouped_lines 가 그 시점까지 확정된 것만 고른다
    pivots = confirmed_pivots(
        ohlcv.high,
        ohlcv.low,
        vol,
        left=int(params["left"]),
        right=int(params["right"]),
        k=params["k"],
    )

    def orders(bar: int) -> _Position | None:
        """bar 의 종가까지로 정한 주문"""
        at = Snapshot(pivots, bar, float(vol[bar]), float(ohlcv.close[bar]))
        lines = ladder_at(at, params)
        buys = [x for x in lines if x.kind == "buy"]
        stop = next((x.price for x in lines if x.kind == "stop"), None)
        return _Position(buys, stop, at.atr_end) if buys else None

    # 첫 봉은 전날이 없어 주문을 낼 수 없다
    tradable = [t for t in range(max(start, 1), len(ohlcv)) if (prices[:, t] > 0).all()]
    if not tradable:
        return None

    trades: list[Trade] = []
    position: _Position | None = None
    capital = 1.0
    equity: list[float] = []
    bars_held = ambiguous = 0
    for t in tradable:
        open_, high, low, close = (float(x) for x in prices[:, t])
        if position is None or not position.fills:
            position = orders(t - 1)
        if position is not None:
            trade, unclear = _step(position, t, open_, high, low, close, rules)
            ambiguous += unclear
            bars_held += bool(position.fills)
            if trade:
                trades.append(trade)
                capital *= 1 + trade.return_rate
                position = None
        equity.append(capital * (position.value(close, rules.cost) if position else 1))

    first, last = tradable[0], tradable[-1]
    entry = float(ohlcv.open[first]) * (1 + rules.cost)
    held = [float(ohlcv.close[t]) * (1 - rules.cost) / entry for t in tradable]
    return BacktestResult(
        strategy=_performance(equity),
        hold=_performance(held),
        trades=trades,
        open_trade=position.close(last, float(ohlcv.close[last]), None, rules.cost)
        if position and position.fills
        else None,
        first_bar=first,
        last_bar=last,
        bars=len(tradable),
        bars_held=bars_held,
        ambiguous_bars=ambiguous,
    )


def _step(
    position: _Position, t: int, open_: float, high: float, low: float, close: float, rules: Rules
) -> tuple[Trade | None, bool]:
    """한 봉을 지난다: (끝난 묶음, 순서를 알 수 없었는지). 순서는 시가 익절 → 매수 → 손절 → 익절 → 기간 만료(ADR 0013 3항)"""

    def close_at(price: float, reason: ExitReason) -> Trade:
        return position.close(t, price, reason, rules.cost)

    before = position.target(rules.take) if position.fills else None
    if before is not None and open_ >= before:
        return close_at(open_, "take"), False
    # 시가가 손절가 아래로 갭 하락해도 남은 지정가가 시가에 함께 체결되므로 매수가 먼저다
    bought = position.fill(t, open_, low)
    if not position.fills:
        return None, False
    # 새로 사면 평균단가가 내려가 익절가도 내려간다. 둘 중 낮은 쪽에 닿았으면 익절이 먼저였을 수도 있다
    took = high >= position.target(rules.take)
    stopped = position.stop is not None and low <= position.stop
    unclear = took and (bought or stopped)
    if stopped and position.stop is not None:
        # 시가가 이미 손절가 아래면 손절이 익절보다 먼저인 것이 분명하다
        return close_at(min(open_, position.stop), "stop"), unclear and open_ > position.stop
    if took and not bought and before is not None:
        return close_at(before, "take"), False
    if t - position.fills[0].bar + 1 >= rules.max_hold:
        return close_at(close, "time"), unclear
    return None, unclear


def _performance(equity: list[float]) -> Performance:
    """시작 금액 1 에서 봉마다 종가로 평가한 금액(팔 때 비용 포함)"""
    curve = np.array([1.0, *equity])
    peak = np.maximum.accumulate(curve)
    return Performance(float(curve[-1] - 1), float((1 - curve / peak).max()))
