"""매매 방식 백테스트 골든 테스트(ADR 0024): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.backtest import AnyDay, BacktestResult, Rules, can_backtest, run_backtest
from app.analysis.formulas import Formula, Ohlcv, Order, Params, PriceLine
from app.analysis.formulas.breakout import BREAKOUT
from app.analysis.formulas.oversold import OVERSOLD
from app.analysis.formulas.pullback import PULLBACK
from app.analysis.formulas.support_resistance import ATR_PERIOD
from app.analysis.formulas.trade import TRADE_PARAMS

from . import reference as ref
from .test_backtest import FLAT, Bar, exit_of, only, to_ohlcv
from .test_backtest import walk as loose_walk

FREE = Rules(take=None, cost=0)
TRADES = [PULLBACK, BREAKOUT, OVERSOLD]
Plan = dict[int, list[float]]  # 봉 번호 → 그 봉까지 보고 낸 [매수가, 손절가, 목표가]
ONCE: Plan = {0: [100, 97, 106]}


def scripted(plan: Plan, order: Order) -> Formula:
    """정해 둔 선을 내는 계산식. 늘 처음부터의 봉을 받으므로 길이로 마지막 봉을 안다"""

    def compute(ohlcv: Ohlcv, _: Params) -> list[PriceLine]:
        end = len(ohlcv) - 1
        kinds = ("buy", "stop", "target")
        return [
            PriceLine(price, kind, None, None, None, end)
            for kind, price in zip(kinds, plan.get(end, []), strict=False)
        ]

    return Formula("scripted", 1, "", TRADE_PARAMS, compute, lambda _: 10_000, order)


def run(
    bars: list[Bar], order: Order = "stop", plan: Plan = ONCE, rules: Rules = FREE
) -> BacktestResult:
    """첫 봉(FLAT) 다음부터 bars"""
    formula = scripted(plan, order)
    result = run_backtest(to_ohlcv([FLAT, *bars]), formula, formula.resolve(), rules, 1)
    assert result
    return result


# ── 손 계산 ── 매수 100, 손절 97, 목표 106


def test_buy_stop_order_fills_at_price_or_gap_open() -> None:
    inside = only(run([(99, 101, 98, 100), (100, 106, 99, 105)]))
    gap = only(run([(102, 103, 101, 102), (102, 107, 101, 105)]))
    assert [(f.bar, f.step, f.price, f.weight) for f in inside.fills] == [(1, 1, 100, 1)]
    assert gap.fills[0].price == 102
    # 비싸게 사도 손절가와 목표가는 그대로다
    assert exit_of(inside) == exit_of(gap) == (2, 106, "take")
    assert gap.return_rate == pytest.approx(106 / 102 - 1)


def test_limit_order_fills_at_price_or_gap_open() -> None:
    inside = only(run([(101, 102, 100, 101), (101, 106, 99, 105)], "limit"))
    gap = only(run([(98, 99, 97.5, 98), (98, 106, 98, 105)], "limit"))
    assert (inside.fills[0].price, gap.fills[0].price) == (100, 98)
    assert exit_of(inside) == exit_of(gap) == (2, 106, "take")


@pytest.mark.parametrize(
    ("order", "bar"),
    [
        ("stop", (99, 99.9, 90, 95)),  # 매수가를 넘지 않았다
        ("stop", (106, 110, 95, 100)),  # 시가가 이미 목표가다
        ("limit", (101, 110, 100.1, 105)),  # 매수가까지 내려오지 않았다
    ],
)
def test_order_not_filled_expires_after_one_bar(order: Order, bar: Bar) -> None:
    result = run([bar, (99, 101, 98, 100)], order)
    assert (result.trades, result.open_trade, result.bars_held) == ([], None, 0)


@pytest.mark.parametrize(
    ("order", "bar", "expected", "ambiguous"),
    [
        # 장중에 올라서 샀다
        ("stop", (99, 106, 98, 105), (106, "take"), 0),
        ("stop", (99, 101, 97, 96.5), (97, "stop"), 0),  # 종가가 손절가 아래라 분명하다
        ("stop", (99, 101, 97, 98), (97, "stop"), 1),
        ("stop", (99, 106, 97, 96), (97, "stop"), 1),
        ("stop", (90, 101, 89, 100), (97, "stop"), 1),  # 시가 90 은 사기 전의 가격이다
        ("stop", (99, 101, 96, 97), (97, "stop"), 0),  # 종가가 손절가와 같다
        # 시가에 샀다
        ("stop", (100, 102, 96, 99), (97, "stop"), 0),  # 시가가 매수가와 같다
        ("stop", (101, 106, 98, 105), (106, "take"), 0),
        ("stop", (101, 102, 96, 100), (97, "stop"), 0),
        ("stop", (101, 107, 96, 100), (97, "stop"), 1),
        # 내려와서 샀다
        ("limit", (101, 102, 97, 98), (97, "stop"), 0),
        ("limit", (101, 107, 97, 98), (97, "stop"), 1),
        ("limit", (95, 107, 94, 98), (95, "stop"), 0),
        ("limit", (97, 107, 94, 98), (97, "stop"), 0),  # 시가가 손절가와 같다
    ],
)
def test_exit_on_the_day_of_buying(
    order: Order, bar: Bar, expected: tuple[float, str], ambiguous: int
) -> None:
    result = run([bar], order)
    assert exit_of(only(result)) == (1, *expected)
    assert result.ambiguous_bars == ambiguous


def test_limit_order_does_not_take_on_the_day_of_buying() -> None:
    result = run([(101, 107, 99, 101)], "limit")
    assert result.trades == []
    assert result.open_trade
    assert exit_of(result.open_trade) == (1, 101, None)
    assert result.ambiguous_bars == 1


@pytest.mark.parametrize(
    ("bar", "expected", "ambiguous"),
    [
        ((107, 108, 90, 95), (107, "take"), 0),
        ((106, 108, 96, 100), (106, "take"), 0),
        ((97, 107, 96, 100), (97, "stop"), 0),
        ((95, 107, 94, 100), (95, "stop"), 0),
        ((100, 107, 96, 100), (97, "stop"), 1),
    ],
)
def test_exit_after_the_day_of_buying(
    bar: Bar, expected: tuple[float, str], ambiguous: int
) -> None:
    result = run([(99, 101, 98, 100), bar])
    assert exit_of(only(result)) == (2, *expected)
    assert result.ambiguous_bars == ambiguous


def test_order_follows_the_latest_lines_until_bought_then_stays() -> None:
    plan: Plan = {0: [105, 102, 111], 1: [100, 97, 106], 2: [120, 110, 140], 3: []}
    result = run([(99, 101, 98, 99), (99, 101, 98, 100), (100, 102, 98, 100)], plan=plan)
    assert result.open_trade
    assert result.open_trade.fills[0].price == 100
    later = run(
        [(99, 101, 98, 99), (99, 101, 98, 100), (100, 102, 98, 100), (99, 99, 96, 96)], plan=plan
    )
    assert exit_of(only(later)) == (4, 97, "stop")


@pytest.mark.parametrize("lines", [[], [100]])  # 선이 없거나 손절선이 없다
def test_no_order_without_a_stop(lines: list[float]) -> None:
    assert run([(99, 101, 98, 100)], plan={0: lines}).open_trade is None


def test_new_order_uses_the_close_of_the_day_of_selling() -> None:
    plan: Plan = {0: [100, 97, 106], 1: [100, 97, 106], 2: [110, 107, 116]}
    result = run([(99, 101, 98, 100), (100, 106, 99, 106), (108, 111, 108, 110)], plan=plan)
    assert result.open_trade
    assert (result.open_trade.fills[0].bar, result.open_trade.fills[0].price) == (3, 110)


def test_time_exit_and_cost() -> None:
    still: Bar = (99, 101, 98, 100.5)
    trade = only(run([still] * 5, rules=Rules(take=None, max_hold=5, cost=0.01)))
    assert exit_of(trade) == (5, 100.5, "time")
    assert trade.return_rate == pytest.approx(100.5 * 0.99 / (100 * 1.01) - 1)


# ── 아무 날이나 샀다면(5항) ── ATR 2 → 손절 시가 - 3, 목표 시가 + 6


@pytest.fixture
def atr_two(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.analysis.backtest.atr", lambda high, *_: np.full(len(high), 2.0))


@pytest.mark.usefixtures("atr_two")
def test_any_day_buys_at_every_open_while_out() -> None:
    # 100 에 사서 다음 날 106 익절, 그다음 날 107 에 사서 104 손절, 마지막은 보유 중이라 세지 않는다
    bars: list[Bar] = [
        (100, 101, 98, 100),
        (100, 106, 99, 106),
        (107, 108, 104, 105),
        (105, 106, 104, 105),
    ]
    result = run(bars, plan={}, rules=Rules(take=None, cost=0.01))
    keep = 0.99 / 1.01
    mean = ((106 / 100 * keep - 1) + (104 / 107 * keep - 1)) / 2
    assert result.trades == []
    assert result.any_day == AnyDay(2, pytest.approx(mean))


def test_any_day_skips_when_price_does_not_move(monkeypatch: pytest.MonkeyPatch) -> None:
    bars: list[Bar] = [(96, 1000, 1, 100)] * 3  # 사면 그날 손절이나 익절로 끝난다
    for vol, count in (
        (0.05, 3),
        (0.049, 0),
        (np.nan, 0),
        (67.0, 0),
        (64.0, 0),
    ):  # 67: 손절가가 0 아래
        monkeypatch.setattr(
            "app.analysis.backtest.atr", lambda high, *_, v=vol: np.full(len(high), v)
        )
        result = run(bars, plan={})
        assert result.any_day
        assert result.any_day.trade_count == count


@pytest.mark.parametrize(
    ("before", "today", "close", "expected"),
    [
        (2.0, 50.0, 100, AnyDay(1, pytest.approx(-0.03))),  # 손절 폭
        (2.0, 0.01, 100, AnyDay(1, pytest.approx(-0.03))),  # 거의 움직이지 않았는지
        (0.01, 2.0, 100, AnyDay(0, None)),
        (2.0, 2.0, 5000, AnyDay(1, pytest.approx(-0.03))),
        (0.06, 0.06, 100, AnyDay(1, pytest.approx(-0.0009))),
        (0.049, 0.049, 90, AnyDay(0, None)),
    ],
)
def test_any_day_uses_only_the_day_before(
    monkeypatch: pytest.MonkeyPatch, before: float, today: float, close: float, expected: AnyDay
) -> None:
    monkeypatch.setattr("app.analysis.backtest.atr", lambda *_: np.array([before, today]))
    assert run([(100, 100, 97, close)], plan={}).any_day == expected


@pytest.mark.usefixtures("atr_two")
def test_any_day_buys_at_open_above_the_high() -> None:
    """시세 데이터에 시가가 고가보다 높은 봉이 있어도 시가에 산다"""
    assert run([(100, 99.9, 96, 96.5)], plan={}).any_day == AnyDay(1, pytest.approx(-0.03))


# ── 등록된 계산식 ──


def walk(seed: int) -> Ohlcv:
    """시가가 늘 고가와 저가 사이에 있는 랜덤워크"""
    w = loose_walk(seed)
    return Ohlcv(w.open, np.maximum(w.high, w.open), np.minimum(w.low, w.open), w.close, w.volume)


def test_formulas_that_can_be_backtested() -> None:
    able = [f for f in formulas.all_formulas() if can_backtest(f)]
    assert [(f.name, f.order) for f in able] == [
        ("split_buy", None),
        ("pullback", "limit"),
        ("breakout", "stop"),
        ("oversold", "stop"),
    ]
    for f in able:
        if f.order:
            assert {"stop", "reward"} <= set(f.resolve())


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize(
    ("overrides", "rules"),
    [({}, Rules(take=None)), ({"stop": 0.5, "reward": 0.8}, Rules(None, 6, 0.01))],
)
@pytest.mark.parametrize("formula", TRADES, ids=lambda f: f.name)
def test_matches_reference(
    formula: Formula, overrides: dict[str, float], rules: Rules, seed: int
) -> None:
    data, start = walk(seed), 300
    params = formula.resolve(overrides)
    vol = ref.atr(list(data.high), list(data.low), list(data.close), ATR_PERIOD)
    columns = (data.open, data.high, data.low, data.close)
    bars: list[Bar] = list(zip(*(a.tolist() for a in columns), strict=True))

    def plan(t: int) -> list[float]:
        return [x.price for x in formula(data.upto(t - 1), overrides)]  # 처음부터 다시 계산한다

    def at_open(t: int) -> list[float]:
        risk = params["stop"] * (vol[t - 1] or 0)
        return [bars[t][0], bars[t][0] - risk, bars[t][0] + params["reward"] * risk]

    assert formula.order
    expected, unsure = ref.trade_backtest(
        bars, plan, formula.order, start, rules.max_hold, rules.cost
    )
    result = run_backtest(data, formula, params, rules, start)

    assert result
    got = [*result.trades, *([result.open_trade] if result.open_trade else [])]
    assert len(got) == len(expected) > 0
    for trade, (first, paid, end, price, reason, rate) in zip(got, expected, strict=True):
        assert (trade.fills[0].bar, trade.end_bar, trade.reason or "open") == (first, end, reason)
        assert (trade.fills[0].price, trade.end_price, trade.return_rate) == (
            pytest.approx(paid, rel=1e-5),
            pytest.approx(price, rel=1e-5),
            pytest.approx(rate, abs=1e-5),
        )
    assert result.ambiguous_bars == unsure

    every, _ = ref.trade_backtest(bars, at_open, "open", start, rules.max_hold, rules.cost)
    done = [rate for *_, reason, rate in every if reason != "open"]
    assert result.any_day == AnyDay(len(done), pytest.approx(sum(done) / len(done)))


@pytest.mark.parametrize("formula", TRADES, ids=lambda f: f.name)
def test_no_lookahead(formula: Formula) -> None:
    """cut 뒤의 봉을 전혀 다른 값으로 바꿔도 cut 까지 끝난 거래와 산 거래는 같다"""
    data = walk(1)
    params, rules = formula.resolve({"stop": 0.5}), Rules(take=None)
    seen = 0
    for cut in range(420, 690, 15):
        scale = np.where(np.arange(len(data)) <= cut, 1, 1.7)
        changed = Ohlcv(
            data.open * scale, data.high * scale, data.low * scale, data.close * scale, data.volume
        )
        results = [
            run_backtest(x, formula, params, rules, 300) for x in (data, changed, data.upto(cut))
        ]
        done = [[t for t in r.trades if t.end_bar <= cut] for r in results if r]
        bought = [
            [t.fills for t in (*r.trades, *([r.open_trade] if r.open_trade else []))
             if t.fills[0].bar <= cut]
            for r in results if r
        ]  # fmt: skip
        assert done[0] == done[1] == done[2]
        assert bought[0] == bought[1] == bought[2]
        seen += len(done[0])
    assert seen
