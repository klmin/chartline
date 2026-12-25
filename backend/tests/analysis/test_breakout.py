"""돌파 매수 골든 테스트(ADR 0022): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Entry, Ohlcv
from app.analysis.formulas.breakout import BREAKOUT

from . import reference as ref
from .test_pullback import flat_range, prices, rising
from .test_support_resistance import make_ohlcv, ticked

NAN = math.nan
SMALL = {"lookback": 5}


def flat_with_high(at: int, high: float, n: int = 40) -> Ohlcv:
    """종가 100, 고가 101, 저가 99 인 봉에서 at 번째 고가만 바꾼다"""
    data = flat_range([100.0] * n)
    data.high[at] = high
    return data


# ── 손 계산 ──


def test_buys_at_highest_high_hand() -> None:
    # 종가 100~139, 고가는 종가 + 1. 최근 5봉 최고가 140, ATR 2(test_pullback 과 같은 봉)
    # 매수 140, 손절 140 - 1.5·2 = 137, 목표 140 + 2·3 = 146
    lines = BREAKOUT(flat_range(rising()), SMALL)
    assert prices(lines) == [140, 137, 146]
    buy, stop, target = lines
    assert [x.kind for x in lines] == ["buy", "stop", "target"]
    assert (buy.entry, stop.entry, target.entry) == (Entry("high", 5), None, None)
    assert (buy.loss_rate, buy.gain_rate, buy.buy) == (None, None, None)
    assert (stop.loss_rate, stop.gain_rate) == (pytest.approx(3 / 140), None)
    assert (target.loss_rate, target.gain_rate) == (None, pytest.approx(6 / 140))
    for x in lines:
        assert (x.valid_from, x.touches, x.first_touch, x.last_touch) == (39, None, None, None)


@pytest.mark.parametrize(
    ("at", "expected"),
    [(39, 110), (35, 110), (34, 101)],  # 구간의 끝, 처음, 바로 앞(보지 않는다)
)
def test_window_edges(at: int, expected: float) -> None:
    assert BREAKOUT(flat_with_high(at, 110), SMALL)[0].price == expected


def test_close_above_every_high_becomes_the_price() -> None:
    """시세 데이터에 종가가 고가보다 높은 봉이 있어도 매수가는 종가 아래로 내려가지 않는다"""
    data = flat_range([100.0] * 40)
    data.close[-1] = 101.5
    assert BREAKOUT(data, SMALL)[0].price == 101.5


def test_halted_price() -> None:
    """거래정지로 고가·저가·종가가 같아져도 ATR 이 남아 있는 동안은 멈춘 값을 매수가로 한다"""
    moving = flat_range(rising())
    halted = np.full(10, 139.0)
    data = Ohlcv(
        *(
            np.append(x, halted)
            for x in (moving.open, moving.high, moving.low, moving.close, moving.volume)
        )
    )
    assert BREAKOUT(data, SMALL)[0].price == 139
    assert BREAKOUT(flat_range([139.0] * 400, half=0.0), SMALL) == []


@pytest.mark.parametrize(
    "data",
    [
        flat_range([]),
        flat_range([NAN] * 40),
        flat_range(rising(14)),  # ATR 부족
        flat_range(rising(40, step=0.001), half=0.001),  # ATR 이 종가의 0.05% 아래
        flat_range([*rising(35), 0.5, *rising(4)]),  # 구간 안에 0 이하 저가
    ],
)
def test_no_lines(data: Ohlcv) -> None:
    assert BREAKOUT(data, SMALL) == []


def test_enough_bars_and_nonpositive_price_outside_window() -> None:
    assert BREAKOUT(flat_range(rising(29)), {"lookback": 30}) == []
    assert len(BREAKOUT(flat_range(rising(30)), {"lookback": 30})) == 3
    assert len(BREAKOUT(flat_range([*rising(34), 0.5, *rising(5)]), SMALL)) >= 1


def test_only_buy_line_when_stop_is_not_positive() -> None:
    # 고가 9, ATR 8. 손절 폭 5·8 = 40 이라 손절가가 음수
    data = flat_range([5.0] * 40, half=4.0)
    assert [x.kind for x in BREAKOUT(data, {**SMALL, "stop": 5})] == ["buy"]


def test_missing_bars_are_dropped_and_indices_restored() -> None:
    close = rising()
    lines = BREAKOUT(flat_range([*close[:37], NAN, *close[37:], NAN]), SMALL)
    assert prices(lines) == [140, 137, 146]
    assert {x.valid_from for x in lines} == {40}


# ── 독립 구현 교차·미래 데이터 없음 ──


@pytest.mark.parametrize(
    "params",
    [
        {"lookback": 20, "stop": 1.5, "reward": 2.0},
        {"lookback": 5, "stop": 0.25, "reward": 10.0},
        {"lookback": 250, "stop": 5.0, "reward": 0.5},
    ],
)
@pytest.mark.parametrize("tick", [False, True])
def test_no_lookahead_and_matches_reference(params: dict[str, float], tick: bool) -> None:
    """t 까지 자른 입력의 결과 = 전체 이력에서 t 까지만 보는 독립 구현"""
    walk = make_ohlcv(900, 20261225)
    data = ticked(walk, missing=[]) if tick else walk
    high, low, close = data.high.tolist(), data.low.tolist(), data.close.tolist()
    found = 0
    for t in range(0, len(data), 3):
        got = BREAKOUT(data.upto(t), params)
        expected = ref.breakout(high, low, close, t, **params)  # type: ignore[arg-type]
        assert [x.price for x in got] == pytest.approx(expected, abs=1e-9), t
        found += bool(got)
    assert found > 200


@pytest.mark.parametrize("params", [{}, {"lookback": 5}, {"lookback": 250}])
def test_history_bars_is_enough(params: dict[str, float]) -> None:
    need = BREAKOUT.history_bars(BREAKOUT.resolve(params))
    found = 0
    for seed in range(20):
        data = make_ohlcv(1500, seed)
        whole = BREAKOUT(data, params)
        recent = BREAKOUT(data.take(slice(len(data) - need, len(data))), params)
        assert [x.price for x in recent] == pytest.approx([x.price for x in whole], rel=1e-5)
        found += bool(whole)
    assert found >= 15  # 0 이하로 내려간 시계열은 선이 없다


# ── 레지스트리 ──


def test_registered() -> None:
    assert formulas.get("breakout") is BREAKOUT
    assert BREAKOUT.version == 1
    assert BREAKOUT.resolve() == {"lookback": 20, "stop": 1.5, "reward": 2}
