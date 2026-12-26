"""과매도 반등 매수 골든 테스트(ADR 0023): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Entry, Ohlcv
from app.analysis.formulas.oversold import OVERSOLD
from app.analysis.indicators import rsi

from . import reference as ref
from .test_pullback import flat_range, prices, rising
from .test_support_resistance import make_ohlcv, ticked

NAN = math.nan
SMALL = {"period": 5}


def falling(n: int = 20) -> list[float]:
    return [200.0 - i for i in range(n)]


# ── 손 계산 ──


def test_price_that_brings_rsi_back_to_level_hand() -> None:
    # 종가가 1씩 내려 181. 평균 상승 0, 평균 하락 1, ATR 2(고가 +1, 저가 -1)
    # RSI 30: 상승 = 하락 · 30/70. 매수 181 + 4·(3/7·1 - 0) = 182.714286, 손절 -3, 목표 +6
    lines = OVERSOLD(flat_range(falling()), SMALL)
    assert prices(lines) == [182.714286, 179.714286, 188.714286]
    buy, stop, target = lines
    assert [x.kind for x in lines] == ["buy", "stop", "target"]
    assert (buy.entry, stop.entry, target.entry) == (Entry("rsi", 5), None, None)
    assert (buy.loss_rate, buy.gain_rate, buy.buy) == (None, None, None)
    assert (stop.loss_rate, stop.gain_rate) == (pytest.approx(3 / buy.price), None)
    assert (target.loss_rate, target.gain_rate) == (None, pytest.approx(6 / buy.price))
    for x in lines:
        assert (x.valid_from, x.touches, x.first_touch, x.last_touch) == (19, None, None, None)


def test_level_changes_price_hand() -> None:
    # RSI 20: 181 + 4·(20/80) = 182
    assert OVERSOLD(flat_range(falling()), {**SMALL, "level": 20})[0].price == pytest.approx(182)


@pytest.mark.parametrize("period", [5, 14, 30])
@pytest.mark.parametrize("level", [10, 30, 40])
def test_next_close_at_price_makes_rsi_level(period: int, level: float) -> None:
    """화면 지표와 같은 rsi() 로 되짚는다. 과매도 판정도 그 함수와 같다"""
    params = {"period": period, "level": level}
    data = make_ohlcv(900, 20261226)
    found = 0
    for t in range(period + 14, len(data)):
        close = data.close[: t + 1]
        lines = OVERSOLD(data.upto(t), params)
        assert bool(lines) == (rsi(close, period)[-1] < level), t
        if lines:
            after = rsi(np.append(close, lines[0].price), period)[-1]
            assert after == pytest.approx(level, abs=1e-6), t
            found += 1
    assert found or (period, level) in {(14, 10), (30, 10), (30, 30)}  # 드문 조합


@pytest.mark.parametrize("scale", [0.1, 0.2, 0.4, 0.5])
def test_rsi_exactly_at_level_is_not_oversold_while_halted(scale: float) -> None:
    """상승 합과 하락 합이 3:7 이면 RSI 가 꼭 30 이다. 거래가 멈춰도 부동소수 오차로 과매도가 되지 않는다"""

    def halted(bars: int) -> Ohlcv:
        steps = np.array([5.0, 3.0, -7.0, *[0.0] * (12 + bars)])  # 5 에서 시작해 1 로 내려온다
        return flat_range((np.cumsum(steps) * scale).tolist(), half=0.1 * scale)

    assert [n for n in range(60) if OVERSOLD(halted(n))] == []
    assert OVERSOLD(halted(1), {"level": 31}) != []


@pytest.mark.parametrize(
    "data",
    [
        flat_range([]),
        flat_range([NAN] * 40),
        flat_range(falling(5)),  # RSI 부족
        flat_range(falling(14)),  # ATR 부족
        flat_range([100.0] * 40),  # 한 번도 움직이지 않음
        flat_range(rising()),  # 과매도가 아님
        flat_range([200 - 0.001 * i for i in range(40)], half=0.001),  # ATR 이 종가의 0.05% 아래
        flat_range([20.5 - i for i in range(21)]),  # 최근 봉에 0 이하 저가
    ],
)
def test_no_lines(data: Ohlcv) -> None:
    assert OVERSOLD(data, SMALL) == []


def test_only_buy_line_when_stop_is_not_positive() -> None:
    data = flat_range([24.0 - i for i in range(20)], half=3.5)  # 종가 5, ATR 7, 손절 폭 35
    assert [x.kind for x in OVERSOLD(data, {**SMALL, "stop": 5})] == ["buy"]


def test_missing_bars_are_dropped_and_indices_restored() -> None:
    close = falling()
    lines = OVERSOLD(flat_range([*close[:17], NAN, *close[17:], NAN]), SMALL)
    assert prices(lines) == [182.714286, 179.714286, 188.714286]
    assert {x.valid_from for x in lines} == {20}


# ── 독립 구현 교차·미래 데이터 없음 ──


@pytest.mark.parametrize(
    "params",
    [
        {"period": 14, "level": 30, "stop": 1.5, "reward": 2.0},
        {"period": 5, "level": 20, "stop": 0.25, "reward": 10.0},
        {"period": 30, "level": 40, "stop": 5.0, "reward": 0.5},
    ],
)
@pytest.mark.parametrize("tick", [False, True])
def test_no_lookahead_and_matches_reference(params: dict[str, float], tick: bool) -> None:
    """t 까지 자른 입력의 결과 = 전체 이력에서 t 까지만 보는 독립 구현"""
    walk = make_ohlcv(900, 20261226)
    data = ticked(walk, missing=[]) if tick else walk
    high, low, close = data.high.tolist(), data.low.tolist(), data.close.tolist()
    found = 0
    for t in range(len(data)):
        got = OVERSOLD(data.upto(t), params)
        expected = ref.oversold(high, low, close, t, **params)  # type: ignore[arg-type]
        assert [x.price for x in got] == pytest.approx(expected, abs=1e-8), t
        found += bool(got)
    assert 5 < found < 600


@pytest.mark.parametrize("params", [{}, {"period": 5}, {"period": 30, "level": 40}])
def test_history_bars_is_enough(params: dict[str, float]) -> None:
    need = OVERSOLD.history_bars(OVERSOLD.resolve(params))
    found = 0
    for seed in range(20):
        data = make_ohlcv(1500, seed)
        for t in range(need + 100, len(data), 25):
            whole = OVERSOLD(data.upto(t), params)
            recent = OVERSOLD(data.take(slice(t + 1 - need, t + 1)), params)
            assert [x.price for x in recent] == pytest.approx([x.price for x in whole], rel=1e-5)
            found += bool(whole)
    assert found > 10


# ── 레지스트리 ──


def test_registered() -> None:
    assert formulas.get("oversold") is OVERSOLD
    assert OVERSOLD.version == 1
    assert OVERSOLD.resolve() == {"period": 14, "level": 30, "stop": 1.5, "reward": 2}
