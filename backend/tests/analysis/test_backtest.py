"""백테스트 골든 테스트(ADR 0013): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import numpy as np
import pytest

from app.analysis.backtest import BacktestResult, Rules, Trade, run_backtest
from app.analysis.formulas import Ohlcv
from app.analysis.formulas.split_buy import SPLIT_BUY
from app.analysis.formulas.support_resistance import ATR_PERIOD
from app.analysis.indicators import atr

from . import reference as ref
from .test_support_resistance import make_ohlcv

Bar = tuple[float, float, float, float]
FLAT: Bar = (100, 100, 100, 100)
FREE = Rules(cost=0)


@pytest.fixture
def atr_two(monkeypatch: pytest.MonkeyPatch) -> None:
    """ATR 2 로 고정. 봉이 적어 피벗이 없으므로 종가 100 이면 매수 98·96·94, 손절 92 다(steps=1 이면 98, 96)"""
    monkeypatch.setattr("app.analysis.backtest.atr", lambda high, *_: np.full(len(high), 2.0))


def to_ohlcv(bars: list[Bar]) -> Ohlcv:
    o, h, low, c = (np.array(x, dtype=np.float64) for x in zip(*bars, strict=True))
    return Ohlcv(o, h, low, c, np.ones(len(bars)))


def run(bars: list[Bar], rules: Rules = FREE, steps: int = 1, start: int = 1) -> BacktestResult:
    """첫 봉(FLAT) 다음부터 bars"""
    result = run_backtest(
        to_ohlcv([FLAT, *bars]), SPLIT_BUY, SPLIT_BUY.resolve({"steps": steps}), rules, start
    )
    assert result
    return result


def only(result: BacktestResult) -> Trade:
    assert len(result.trades) == 1
    return result.trades[0]


def exit_of(trade: Trade) -> tuple[int, float, str | None]:
    return trade.end_bar, round(trade.end_price, 9), trade.reason


pytestmark = pytest.mark.usefixtures("atr_two")

# ── 손 계산 ── steps=1: 매수 98, 손절 96, 익절 98 + 2*2 = 102


def test_buys_at_limit_next_day_and_takes_profit() -> None:
    trade = only(run([(99, 100, 98, 99), (99, 103, 99, 102)]))

    assert [(f.bar, f.step, f.price, f.weight) for f in trade.fills] == [(1, 1, 98, 1)]
    assert exit_of(trade) == (2, 102, "take")
    assert trade.return_rate == pytest.approx(102 / 98 - 1)
    assert trade.bars_held == 2


def test_gap_down_buys_at_open() -> None:
    # 시가 97 < 98 → 97 에 산다. 익절도 97 + 4 = 101
    trade = only(run([(97, 98, 96.5, 97), (98, 101, 98, 100)]))
    assert trade.fills[0].price == 97
    assert exit_of(trade) == (2, 101, "take")


def test_stop_at_price_and_gap_stop_at_open() -> None:
    assert exit_of(only(run([(99, 99, 98, 98), (97, 97, 96, 97)]))) == (2, 96, "stop")
    assert exit_of(only(run([(99, 99, 98, 98), (95, 97, 94, 97)]))) == (2, 95, "stop")


def test_buy_and_stop_on_same_bar() -> None:
    result = run([(99, 99, 95, 98.5)])
    assert exit_of(only(result)) == (1, 96, "stop")
    assert result.ambiguous_bars == 0  # 내려가며 98, 96 을 차례로 지난다


def test_stop_before_take_when_both_touched() -> None:
    result = run([(99, 99, 98, 98), (98, 103, 95, 102)])
    assert exit_of(only(result)) == (2, 96, "stop")
    assert result.ambiguous_bars == 1


def test_open_beyond_a_price_makes_order_clear() -> None:
    take = run([(99, 99, 98, 98), (104, 105, 90, 95)])
    stop = run([(99, 99, 98, 98), (95, 103, 94, 97)])
    assert exit_of(only(take)) == (2, 104, "take")
    assert exit_of(only(stop)) == (2, 95, "stop")
    assert (take.ambiguous_bars, stop.ambiguous_bars) == (0, 0)


def test_gap_below_stop_fills_waiting_steps_first() -> None:
    # 1차(98)만 산 채 손절가 92 아래 90 에 시작: 96·94 지정가도 90 에 체결되고 모두 90 에 판다
    trade = only(run([(99, 99, 98, 98), (90, 91, 89, 90)], Rules(cost=0.02), steps=3))
    assert [(f.step, f.price) for f in trade.fills] == [(1, 98), (2, 90), (3, 90)]
    assert exit_of(trade) == (2, 90, "stop")
    sold = (90 / 98 + 1 + 1) / 3 * 0.98 / 1.02
    assert trade.return_rate == pytest.approx(sold - 1)


@pytest.mark.parametrize(
    ("bar", "expected"),
    [((99, 100, 98.5, 99), (99, "time")), ((104, 105, 100, 101), (104, "take"))],
)
def test_expiry_on_a_skipped_bar_moves_to_the_next(bar: Bar, expected: tuple[float, str]) -> None:
    still: Bar = (99, 99, 98, 98.5)
    trade = only(run([still] * 4 + [(1, 1, -1, 1), bar], Rules(max_hold=5, cost=0)))
    assert exit_of(trade) == (6, *expected)


def test_no_take_on_a_bar_that_bought() -> None:
    # 첫 봉은 98 에 사고 고가가 102 를 넘지만 사기 전이었을 수 있다
    result = run([(99, 103, 98, 101), (101, 101.5, 100, 101)])
    assert result.trades == []
    assert result.open_trade
    assert exit_of(result.open_trade) == (2, 101, None)
    assert result.ambiguous_bars == 1


def test_next_step_lowers_average_and_target() -> None:
    # 98·96·94 에 1/3 씩. 1차 뒤 익절 102. 둘째 봉에서 96 도 사면 평균단가 96.99 → 익절 100.99
    average = 2 / (1 / 98 + 1 / 96)
    trade = only(run([(99, 99, 97, 97), (97, 97, 95, 96), (96, 101.5, 96, 101)], steps=3))
    assert [(f.bar, f.step, f.price) for f in trade.fills] == [(1, 1, 98), (2, 2, 96)]
    assert exit_of(trade) == (3, pytest.approx(average + 4), "take")
    # 3차의 1/3 은 현금으로 남는다
    assert trade.return_rate == pytest.approx((average + 4) / average * 2 / 3 + 1 / 3 - 1)


def test_ladder_is_frozen_after_first_fill() -> None:
    # 1차 뒤 종가가 95 로 내려가도 손절은 92 그대로다(다시 계산하면 95-2·4=87)
    trade = only(run([(99, 99, 98, 98), (97, 97, 95, 95), (94, 94, 91, 91)], steps=3))
    assert [f.price for f in trade.fills] == [98, 96, 94]
    assert exit_of(trade) == (3, 92, "stop")


def test_ladder_is_recomputed_until_first_fill() -> None:
    # 종가 110 → 다음 날 매수가는 108
    trade = only(run([(105, 110, 104, 110), (109, 109, 107, 108), (108, 113, 108, 112)]))
    assert trade.fills[0].price == 108


def test_time_exit_counts_first_fill_bar_as_one() -> None:
    still: Bar = (99, 99, 98, 98.5)
    trade = only(run([still] * 5, Rules(max_hold=5, cost=0)))
    assert exit_of(trade) == (5, 98.5, "time")
    assert trade.bars_held == 5
    assert run([still] * 4, Rules(max_hold=5, cost=0)).trades == []


def test_cost_is_paid_on_both_sides() -> None:
    trade = only(run([(99, 100, 98, 99), (99, 103, 99, 102)], Rules(cost=0.01)))
    assert trade.end_price == pytest.approx(102)  # 익절가는 비용을 넣지 않은 평균단가 기준
    assert trade.return_rate == pytest.approx(102 * 0.99 / (98 * 1.01) - 1)


def test_performance_compounds_and_measures_drawdown() -> None:
    # 98 → 102 익절(+4.08%), 종가 102 → 매수 100, 손절 98(-2%)
    result = run([(99, 100, 98, 98), (99, 103, 99, 102), (101, 101, 100, 100), (99, 99, 97, 97)])
    assert [t.reason for t in result.trades] == ["take", "stop"]
    assert result.strategy.total_return == pytest.approx(102 / 98 * 98 / 100 - 1)
    assert result.strategy.max_drawdown == pytest.approx(0.02)
    # 단순 보유: 첫 봉 시가 99 → 마지막 종가 97. 고점 102
    assert result.hold.total_return == pytest.approx(97 / 99 - 1)
    assert result.hold.max_drawdown == pytest.approx(1 - 97 / 102)
    assert (result.bars, result.bars_held) == (4, 4)


def test_drawdown_counts_open_loss_at_close() -> None:
    result = run([(99, 99, 98, 98), (98, 98, 96.5, 97), (97, 102, 97, 102)])
    assert result.strategy.total_return == pytest.approx(102 / 98 - 1)
    assert result.strategy.max_drawdown == pytest.approx(1 / 98)


def test_drawdown_starts_from_initial_money() -> None:
    result = run([(99, 99, 97, 97)])
    assert result.strategy.max_drawdown == pytest.approx(1 / 98)
    assert result.hold.max_drawdown == pytest.approx(2 / 99)


def test_hold_pays_cost_on_both_sides() -> None:
    result = run([(100, 105, 99, 104)], Rules(cost=0.01))
    assert result.hold.total_return == pytest.approx(104 * 0.99 / (100 * 1.01) - 1)


def test_time_exit_after_untaken_target_is_ambiguous() -> None:
    # 만료일에 2차를 사고 고가가 새 익절가를 넘었다: 익절하지 않고 종가에 판다
    still: Bar = (99, 99, 97.5, 98.5)
    last: Bar = (98, 101.5, 96, 100)
    result = run([still] * 4 + [last], Rules(max_hold=5, cost=0), steps=3)
    assert exit_of(only(result)) == (5, 100, "time")
    assert result.ambiguous_bars == 1


def test_zero_price_bar_is_skipped() -> None:
    result = run([(99, 99, 98, 98), (98, 98, 0, 98), (98, 99, 97, 98)])
    assert (result.trades, result.bars) == ([], 2)


def test_non_positive_bar_is_skipped() -> None:
    # 2020년 4월의 WTI 처럼 음수가 든 봉: 손절도 평가도 하지 않고 다음 봉 시가에 손절한다
    result = run([(99, 99, 98, 98), (90, 95, -40, -37), (50, 55, 45, 50)])
    assert exit_of(only(result)) == (3, 50, "stop")
    assert result.bars == 2
    assert result.strategy.max_drawdown <= 1


def test_nothing_to_trade() -> None:
    params = SPLIT_BUY.resolve()
    assert run_backtest(to_ohlcv([FLAT]), SPLIT_BUY, params, FREE, 0) is None  # 전날이 없다
    assert run_backtest(to_ohlcv([FLAT, FLAT]), SPLIT_BUY, params, FREE, 2) is None
    calm = run([FLAT, FLAT])
    assert (calm.trades, calm.open_trade, calm.strategy.total_return) == ([], None, 0)


def test_missing_bar_is_rejected() -> None:
    with pytest.raises(ValueError, match="NaN"):
        run([(np.nan, 100, 98, 99)])


# ── 독립 구현 교차 · 미래 데이터 ──


@pytest.fixture
def real_atr(monkeypatch: pytest.MonkeyPatch, atr_two: None) -> None:
    monkeypatch.setattr("app.analysis.backtest.atr", atr)


def walk(seed: int, n: int = 700) -> Ohlcv:
    w = make_ohlcv(n, seed)
    return Ohlcv(w.open + 100, w.high + 100, w.low + 100, w.close + 100, w.volume)


@pytest.mark.usefixtures("real_atr")
@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize(
    ("overrides", "rules"),
    [
        ({}, Rules()),
        ({"steps": 5, "gap": 0.5, "ramp": 1, "stop": 0.5}, Rules(take=0.5, max_hold=10, cost=0.01)),
    ],
)
def test_matches_reference(seed: int, overrides: dict[str, float], rules: Rules) -> None:
    data, start = walk(seed), 300
    vol = ref.atr(list(data.high), list(data.low), list(data.close), ATR_PERIOD)

    def plan(t: int) -> ref.Plan | None:
        lines = SPLIT_BUY(data.upto(t), overrides)  # 봉마다 잘라 처음부터 다시 계산한다
        atr_end = vol[t]
        if not lines or atr_end is None:
            return None
        return (
            [(x.price, x.buy.weight) for x in lines if x.buy],
            next((x.price for x in lines if x.kind == "stop"), None),
            atr_end,
        )

    bars = list(
        zip(*(a.tolist() for a in (data.open, data.high, data.low, data.close)), strict=True)
    )
    expected, wealth = ref.backtest(bars, plan, start, rules.take or 0, rules.max_hold, rules.cost)
    result = run_backtest(data, SPLIT_BUY, SPLIT_BUY.resolve(overrides), rules, start)

    assert result
    got = [*result.trades, *([result.open_trade] if result.open_trade else [])]
    assert len(got) == len(expected) > 5
    for trade, (fills, end, price, reason, rate) in zip(got, expected, strict=True):
        assert [(f.bar, f.price) for f in trade.fills] == [
            (bar, pytest.approx(p)) for bar, p in fills
        ]
        assert (trade.end_bar, trade.reason or "open") == (end, reason)
        assert (trade.end_price, trade.return_rate) == (pytest.approx(price), pytest.approx(rate))
    assert result.strategy.total_return == pytest.approx(wealth - 1)


@pytest.mark.usefixtures("real_atr")
@pytest.mark.parametrize("cut", [420, 555, 650])
def test_no_lookahead(cut: int) -> None:
    """cut 뒤의 봉을 전혀 다른 값으로 바꿔도 cut 까지 끝난 거래는 같다"""
    data = walk(7)
    after = data.take(slice(cut + 1, None))
    changed = Ohlcv(
        *(
            np.concatenate([a[: cut + 1], b * 1.7])
            for a, b in zip(
                (data.open, data.high, data.low, data.close, data.volume),
                (after.open, after.high, after.low, after.close, after.volume),
                strict=True,
            )
        )
    )
    params = SPLIT_BUY.resolve()
    results = [
        run_backtest(x, SPLIT_BUY, params, Rules(), 300) for x in (data, changed, data.upto(cut))
    ]
    done = [[t for t in r.trades if t.end_bar <= cut] for r in results if r]
    assert len(done) == 3
    assert done[0] == done[1] == done[2]
    assert done[0]
