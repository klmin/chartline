"""백테스트: 전날 확정된 가격으로 다음 날 사고, 하루 안의 순서를 모르면 불리한 쪽으로 체결한다.

분할매수는 ADR 0013, 매매 방식 계산식(Formula.order 가 있는 것)은 ADR 0024."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import numpy.typing as npt

from app.analysis.formulas import Formula, Ohlcv, Order, Params, PriceLine
from app.analysis.formulas.split_buy import MIN_ATR_RATIO, SPLIT_BUY, ladder_at
from app.analysis.formulas.support_resistance import ATR_PERIOD, Snapshot
from app.analysis.indicators import atr
from app.analysis.pivots import confirmed_pivots

RULES_VERSION = 1  # 체결·익절·비용 규칙이 바뀌면 올린다(캐시 키)

ExitReason = Literal["take", "stop", "time"]


@dataclass(frozen=True)
class Rules:
    take: float | None = (
        2.0  # 분할매수의 익절: 평균단가 위 ATR 배수. 매매 방식은 목표선에 팔아 None 이다
    )
    max_hold: int = 60  # 처음 산 봉을 1 로 세어 이 봉의 종가에 판다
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
class AnyDay:
    """매수 규칙 없이 보유하지 않은 날마다 시가에 샀을 때의 끝난 거래(ADR 0024 5항)"""

    trade_count: int
    average_return: float | None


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
    ambiguous_bars: int  # 하루 안의 순서를 몰라 불리한 쪽으로 본 봉
    any_day: AnyDay | None = None  # 분할매수는 None


@dataclass(frozen=True)
class _Bar:
    t: int
    open: float
    high: float
    low: float
    close: float


@dataclass
class _Position(ABC):
    """매수를 기다리거나 보유 중인 묶음. 한 번 사면 주문은 끝날 때까지 바뀌지 않는다"""

    fills: list[Fill] = field(default_factory=list, init=False)

    @abstractmethod
    def step(self, bar: _Bar, rules: Rules) -> tuple[Trade | None, bool]:
        """한 봉을 지난다: (끝난 묶음, 순서를 알 수 없었는지)"""

    def value(self, price: float, cost: float) -> float:
        """모두 price 에 팔았을 때의 돈(체결되지 않은 차수의 현금 포함). 시작 금액이 1 이다"""
        cash = 1 - sum(f.weight for f in self.fills)
        shares = sum(f.weight / (f.price * (1 + cost)) for f in self.fills)
        return cash + shares * price * (1 - cost)

    def close(self, bar: int, price: float, reason: ExitReason | None, cost: float) -> Trade:
        return Trade(tuple(self.fills), bar, price, reason, self.value(price, cost) - 1)

    def expired(self, bar: _Bar, rules: Rules) -> bool:
        return bar.t - self.fills[0].bar + 1 >= rules.max_hold


@dataclass
class _Ladder(_Position):
    """분할매수(ADR 0013). 차수·손절가·ATR 은 1차가 체결된 뒤 바뀌지 않는다"""

    waiting: list[PriceLine]
    stop: float | None
    take: float  # 평균단가 위로 익절하는 폭(가격)

    def step(self, bar: _Bar, rules: Rules) -> tuple[Trade | None, bool]:
        """순서는 시가 익절 → 매수 → 손절 → 익절 → 기간 만료(ADR 0013 3항)"""

        def close_at(price: float, reason: ExitReason) -> Trade:
            return self.close(bar.t, price, reason, rules.cost)

        before = self._target() if self.fills else None
        if before is not None and bar.open >= before:
            return close_at(bar.open, "take"), False
        # 시가가 손절가 아래로 갭 하락해도 남은 지정가가 시가에 함께 체결되므로 매수가 먼저다
        bought = self._fill(bar)
        if not self.fills:
            return None, False
        # 새로 사면 평균단가가 내려가 익절가도 내려간다. 둘 중 낮은 쪽에 닿았으면 익절이 먼저였을 수도 있다
        took = bar.high >= self._target()
        stopped = self.stop is not None and bar.low <= self.stop
        unclear = took and (bought or stopped)
        if stopped and self.stop is not None:
            # 시가가 이미 손절가 아래면 손절이 익절보다 먼저인 것이 분명하다
            return close_at(min(bar.open, self.stop), "stop"), unclear and bar.open > self.stop
        if took and not bought and before is not None:
            return close_at(before, "take"), False
        if self.expired(bar, rules):
            return close_at(bar.close, "time"), unclear
        return None, unclear

    def _fill(self, bar: _Bar) -> bool:
        reached = [x for x in self.waiting if bar.low <= x.price]
        self.waiting = self.waiting[len(reached) :]
        self.fills += [
            Fill(bar.t, x.buy.step, min(bar.open, x.price), x.buy.weight) for x in reached if x.buy
        ]
        return bool(reached)

    def _target(self) -> float:
        spent = sum(f.weight for f in self.fills)
        return spent / sum(f.weight / f.price for f in self.fills) + self.take


@dataclass
class _Single(_Position):
    """매매 방식(ADR 0024): 한 번에 사고, 살 때의 손절선과 목표선에 판다"""

    order: Order
    entry: float
    stop: float
    target: float

    def step(self, bar: _Bar, rules: Rules) -> tuple[Trade | None, bool]:
        """순서는 시가 익절 → 매수 → 손절 → 익절 → 기간 만료(ADR 0024 4항)"""

        def close_at(price: float, reason: ExitReason) -> Trade:
            return self.close(bar.t, price, reason, rules.cost)

        bought = not self.fills
        if bought:
            price = self._fill_price(bar)
            if price is None:
                return None, False
            self.fills.append(Fill(bar.t, 1, price, 1))
        elif bar.open >= self.target:
            return close_at(bar.open, "take"), False
        # 장중에 올라서 샀다: 시가는 사기 전의 가격이고, 저가도 사기 전이었을 수 있다. 고가의 목표는 산 뒤다
        rose = bought and self.order == "stop" and bar.open < self.entry
        took = bar.high >= self.target
        if bar.low <= self.stop:
            if rose:
                return close_at(self.stop, "stop"), took or bar.close > self.stop
            return close_at(min(bar.open, self.stop), "stop"), took and bar.open > self.stop
        # 내려와서 산 날의 고가는 사기 전이었을 수 있어 익절하지 않는다(ADR 0013 3항)
        unclear = took and bought and self.order == "limit"
        if took and not unclear:
            return close_at(self.target, "take"), False
        if self.expired(bar, rules):
            return close_at(bar.close, "time"), unclear
        return None, unclear

    def _fill_price(self, bar: _Bar) -> float | None:
        if self.order == "limit":
            return min(bar.open, self.entry) if bar.low <= self.entry else None
        # 시가가 이미 목표가 이상이면 벌 폭이 없어 사지 않는다
        reached = bar.high >= self.entry and bar.open < self.target
        return max(bar.open, self.entry) if reached else None


Plan = Callable[[int], _Position | None]  # 봉 t 에 낼 주문. t 의 시가와 t-1 까지의 봉만 본다


@dataclass(frozen=True)
class _Run:
    trades: list[Trade]
    open_trade: Trade | None
    equity: list[float]
    bars_held: int
    ambiguous_bars: int


def can_backtest(formula: Formula) -> bool:
    return formula.name == SPLIT_BUY.name or formula.order is not None


def run_backtest(
    ohlcv: Ohlcv, formula: Formula, params: Params, rules: Rules, start: int
) -> BacktestResult | None:
    """start 봉부터 끝까지. 앞의 봉은 가격 계산에만 쓴다. params 는 formula 의 파라미터(Formula.resolve 결과).

    빠진 봉(NaN)이 없는 입력만 받는다. 가격이 0 이하인 봉은 건너뛴다. 쓸 수 있는 봉이 없으면 None"""
    prices = np.array([ohlcv.open, ohlcv.high, ohlcv.low, ohlcv.close])
    if not np.isfinite(prices).all():
        raise ValueError("빠진 봉(NaN)은 빼고 넘긴다")
    # 첫 봉은 전날이 없어 주문을 낼 수 없다
    bars = [
        _Bar(t, *prices[:, t].tolist())
        for t in range(max(start, 1), len(ohlcv))
        if (prices[:, t] > 0).all()
    ]
    if not bars:
        return None

    vol = atr(ohlcv.high, ohlcv.low, ohlcv.close, ATR_PERIOD)
    any_day = None
    if formula.order is None:
        plan = _ladder_plan(ohlcv, vol, params, rules)
    else:
        plan = _trade_plan(ohlcv, formula, formula.order, dict(params))
        any_day = _any_day(_simulate(bars, _any_day_plan(ohlcv, vol, params), rules).trades)
    run = _simulate(bars, plan, rules)

    entry = bars[0].open * (1 + rules.cost)
    return BacktestResult(
        strategy=_performance(run.equity),
        hold=_performance([bar.close * (1 - rules.cost) / entry for bar in bars]),
        trades=run.trades,
        open_trade=run.open_trade,
        first_bar=bars[0].t,
        last_bar=bars[-1].t,
        bars=len(bars),
        bars_held=run.bars_held,
        ambiguous_bars=run.ambiguous_bars,
        any_day=any_day,
    )


def _ladder_plan(ohlcv: Ohlcv, vol: npt.NDArray[np.float64], params: Params, rules: Rules) -> Plan:
    if rules.take is None:
        raise ValueError("분할매수에는 익절 배수(take)가 필요하다")
    take = rules.take
    # 피벗은 확정 봉까지의 값에만 달려 있어 한 번만 찾는다. grouped_lines 가 그 시점까지 확정된 것만 고른다
    pivots = confirmed_pivots(
        ohlcv.high,
        ohlcv.low,
        vol,
        left=int(params["left"]),
        right=int(params["right"]),
        k=params["k"],
    )

    def plan(t: int) -> _Position | None:
        at = Snapshot(pivots, t - 1, float(vol[t - 1]), float(ohlcv.close[t - 1]))
        lines = ladder_at(at, params)
        buys = [x for x in lines if x.kind == "buy"]
        stop = next((x.price for x in lines if x.kind == "stop"), None)
        return _Ladder(buys, stop, take * at.atr_end) if buys else None

    return plan


def _trade_plan(ohlcv: Ohlcv, formula: Formula, order: Order, params: dict[str, float]) -> Plan:
    """화면과 같은 계산식을 봉마다 다시 부른다. 손절선이 없으면 주문하지 않는다"""
    history = formula.history_bars(params)

    def plan(t: int) -> _Position | None:
        lines = formula.compute(ohlcv.take(slice(max(t - history, 0), t)), params)
        price = {x.kind: x.price for x in lines}
        if "stop" not in price:
            return None
        return _Single(order, price["buy"], price["stop"], price["target"])

    return plan


def _any_day_plan(ohlcv: Ohlcv, vol: npt.NDArray[np.float64], params: Params) -> Plan:
    """매수가가 0 인 예약 매수라 늘 시가에 산다(시가가 고가보다 높은 어긋난 봉에서도)"""

    def plan(t: int) -> _Position | None:
        open_, risk = float(ohlcv.open[t]), params["stop"] * float(vol[t - 1])
        moving = vol[t - 1] >= ohlcv.close[t - 1] * MIN_ATR_RATIO  # ATR 이 없으면(NaN) 거짓
        if not moving or open_ <= risk:
            return None
        return _Single("stop", 0, open_ - risk, open_ + params["reward"] * risk)

    return plan


def _any_day(trades: Sequence[Trade]) -> AnyDay:
    returns = [x.return_rate for x in trades]
    return AnyDay(len(returns), sum(returns) / len(returns) if returns else None)


def _simulate(bars: Sequence[_Bar], plan: Plan, rules: Rules) -> _Run:
    """한 번에 한 묶음만 들고 봉을 차례로 지난다. 사기 전에는 날마다 주문을 다시 낸다"""
    trades: list[Trade] = []
    position: _Position | None = None
    capital = 1.0
    equity: list[float] = []
    bars_held = ambiguous = 0
    for bar in bars:
        if position is None or not position.fills:
            position = plan(bar.t)
        if position is not None:
            trade, unclear = position.step(bar, rules)
            ambiguous += unclear
            bars_held += bool(position.fills)
            if trade:
                trades.append(trade)
                capital *= 1 + trade.return_rate
                position = None
        equity.append(capital * (position.value(bar.close, rules.cost) if position else 1))
    held = position if position and position.fills else None
    last = bars[-1]
    return _Run(
        trades,
        held.close(last.t, last.close, None, rules.cost) if held else None,
        equity,
        bars_held,
        ambiguous,
    )


def _performance(equity: list[float]) -> Performance:
    """시작 금액 1 에서 봉마다 종가로 평가한 금액(팔 때 비용 포함)"""
    curve = np.array([1.0, *equity])
    peak = np.maximum.accumulate(curve)
    return Performance(float(curve[-1] - 1), float((1 - curve / peak).max()))
