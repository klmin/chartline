"""눌림목 매수 골든 테스트(ADR 0021): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Entry, Ohlcv, PriceLine
from app.analysis.formulas.pullback import PULLBACK

from . import reference as ref
from .test_support_resistance import make_ohlcv, ticked

NAN = math.nan
SMALL = {"fast": 5, "slow": 20, "slope": 5}


def flat_range(close: list[float], half: float = 1.0) -> Ohlcv:
    """고가·저가가 종가에서 half 만큼 떨어진 봉"""
    c = np.array(close, dtype=np.float64)
    return Ohlcv(c, c + half, c - half, c, np.full(len(c), NAN))


def rising(n: int = 40, step: float = 1.0) -> list[float]:
    return [100 + step * i for i in range(n)]


def prices(lines: list[PriceLine]) -> list[float]:
    return [round(x.price, 6) for x in lines]


# ── 손 계산 ──


def test_buys_at_fast_average_hand() -> None:
    # 종가 100~139. 5봉 평균 137, 20봉 평균 129.5. TR 은 늘 2(고가 +1, 저가 -1, 전날 종가와 2 차이) → ATR 2
    # 매수 137, 손절 137 - 1.5·2 = 134, 목표 137 + 2·3 = 143
    lines = PULLBACK(flat_range(rising()), SMALL)
    assert prices(lines) == [137, 134, 143]
    buy, stop, target = lines
    assert [x.kind for x in lines] == ["buy", "stop", "target"]
    assert (buy.entry, stop.entry, target.entry) == (Entry("ma", 5), None, None)
    assert (buy.loss_rate, buy.gain_rate, buy.buy) == (None, None, None)
    assert (stop.loss_rate, stop.gain_rate) == (pytest.approx(3 / 137), None)
    assert (target.loss_rate, target.gain_rate) == (None, pytest.approx(6 / 137))
    for x in lines:
        assert (x.valid_from, x.touches, x.first_touch, x.last_touch) == (39, None, None, None)


def test_buys_at_slow_average_after_falling_below_fast_hand() -> None:
    # 마지막 종가만 132: 5봉 평균 (135+136+137+138+132)/5 = 135.6 은 종가 위 → 20봉 평균 (2590-7)/20 = 129.15
    lines = PULLBACK(flat_range([*rising(39), 132.0]), SMALL)
    assert lines[0].entry == Entry("ma", 20)
    assert lines[0].price == pytest.approx(129.15)


def test_close_on_fast_average_buys_there() -> None:
    # 마지막 5봉 135·136·137·138 과 136.5: 평균 136.5 = 종가
    lines = PULLBACK(flat_range([*rising(39), 136.5]), SMALL)
    assert lines[0].entry == Entry("ma", 5)
    assert lines[0].price == pytest.approx(136.5)


# 세 조건이 하나씩만 깨진 경우. 옆의 식으로 나머지 둘은 성립함을 확인한다
BELOW_SLOW = [*rising(39), 125.0]  # 종가 125 < 20봉 평균 128.8 < 5봉 평균 134.2
FAST_BELOW_SLOW = [*rising(35), *[115.0] * 4, 135.0]  # 5봉 평균 119 < 20봉 평균 < 종가
SLOPE_DOWN = [*[130.0] * 20, *[100.0] * 15, *[125.0] * 5]  # 20봉 평균 106.25, 5봉 전 107.5


def averages(close: list[float]) -> tuple[float, float, float, float]:
    return close[-1], sum(close[-5:]) / 5, sum(close[-20:]) / 20, sum(close[-25:-5]) / 20


def test_each_condition_is_required() -> None:
    close, fast, slow, before = averages(BELOW_SLOW)
    assert close < slow
    assert fast > slow > before
    assert PULLBACK(flat_range(BELOW_SLOW), SMALL) == []

    close, fast, slow, before = averages(FAST_BELOW_SLOW)
    assert fast < slow
    assert close > slow > before
    assert PULLBACK(flat_range(FAST_BELOW_SLOW), SMALL) == []

    close, fast, slow, before = averages(SLOPE_DOWN)
    assert slow < before
    assert close > slow
    assert fast > slow
    assert PULLBACK(flat_range(SLOPE_DOWN), SMALL) == []


@pytest.mark.parametrize(
    "data",
    [
        flat_range(rising(24)),  # 봉 부족(slow + slope = 25)
        flat_range([]),
        flat_range([NAN] * 40),
        flat_range(rising(40, step=0.001), half=0.001),  # ATR 이 종가의 0.05% 아래
        flat_range([0.5 + i for i in range(25)]),  # 창 안에 0 이하 저가
    ],
)
def test_no_lines(data: Ohlcv) -> None:
    assert PULLBACK(data, SMALL) == []


def test_enough_bars_and_nonpositive_price_outside_window() -> None:
    assert len(PULLBACK(flat_range(rising(25)), SMALL)) == 3
    assert len(PULLBACK(flat_range([0.5 + i for i in range(26)]), SMALL)) == 3


def test_no_lines_when_fast_is_not_shorter() -> None:
    data = flat_range(rising(100))
    assert PULLBACK(data, {"fast": 20, "slow": 20}) == []
    assert PULLBACK(data, {"fast": 30, "slow": 20}) == []


def test_only_buy_line_when_stop_is_not_positive() -> None:
    # 종가 5, 폭 ±4 → ATR 8. 손절 폭 5·8 = 40 이라 손절가가 음수
    data = flat_range([4.5 + 0.02 * i for i in range(40)], half=4.0)
    assert [x.kind for x in PULLBACK(data, {**SMALL, "stop": 5})] == ["buy"]


@pytest.mark.parametrize("seed", range(20))
def test_halted_price_is_not_an_uptrend(seed: int) -> None:
    """거래정지로 종가가 멈추면 이동평균의 부동소수 오차가 상승 추세로 보일 수 있다"""
    rng = np.random.default_rng(seed)
    moving = 255 * np.exp(np.cumsum(rng.normal(0, 0.04, 300)))
    # 멈춘 지 65봉: 세 값은 모두 같지만 20봉 전의 60일선에는 옛 가격이 남아 있어, 오차만으로 상승 추세가 될 수 있다
    data = flat_range([*moving, *[float(moving[-1])] * 65], half=1.0)
    assert PULLBACK(data) == []


def test_missing_bars_are_dropped_and_indices_restored() -> None:
    close = rising()
    data = flat_range([*close[:30], NAN, *close[30:], NAN])
    lines = PULLBACK(data, SMALL)
    assert prices(lines) == [137, 134, 143]
    assert {x.valid_from for x in lines} == {40}


# ── 독립 구현 교차·미래 데이터 없음 ──


@pytest.mark.parametrize(
    "params",
    [
        {"fast": 20, "slow": 60, "slope": 20, "stop": 1.5, "reward": 2.0},
        {"fast": 5, "slow": 20, "slope": 1, "stop": 0.25, "reward": 10.0},
        {"fast": 60, "slow": 240, "slope": 60, "stop": 5.0, "reward": 0.5},
    ],
)
@pytest.mark.parametrize("tick", [False, True])
def test_no_lookahead_and_matches_reference(params: dict[str, float], tick: bool) -> None:
    """t 까지 자른 입력의 결과 = 전체 이력에서 t 까지만 보는 독립 구현"""
    walk = make_ohlcv(900, 20261225)
    data = ticked(walk, missing=[]) if tick else walk
    high, low, close = data.high.tolist(), data.low.tolist(), data.close.tolist()
    periods = set()
    for t in range(10, len(data), 3):
        got = PULLBACK(data.upto(t), params)
        expected = ref.pullback(high, low, close, t, **params)  # type: ignore[arg-type]
        if expected is None:
            assert got == [], t
            periods.add(None)
            continue
        period, levels = expected
        assert got[0].entry == Entry("ma", period), t
        assert [x.price for x in got] == pytest.approx(levels, abs=1e-9), t
        periods.add(period)
    assert periods == {None, params["fast"], params["slow"]}  # 세 경우가 모두 나온다


@pytest.mark.parametrize("params", [{}, {"fast": 5, "slow": 20}, {"slow": 240, "slope": 60}])
def test_history_bars_is_enough(params: dict[str, float]) -> None:
    resolved = PULLBACK.resolve(params)
    need = PULLBACK.history_bars(resolved)
    found = 0
    for seed in range(20):
        data = make_ohlcv(1500, seed)
        whole = PULLBACK(data, params)
        recent = PULLBACK(data.take(slice(len(data) - need, len(data))), params)
        assert [x.entry for x in recent] == [x.entry for x in whole]
        assert [x.price for x in recent] == pytest.approx([x.price for x in whole], rel=1e-5)
        found += bool(whole)
    assert found


# ── 레지스트리 ──


def test_registered() -> None:
    assert formulas.get("pullback") is PULLBACK
    assert PULLBACK.version == 1
    assert PULLBACK.resolve() == {"fast": 20, "slow": 60, "slope": 20, "stop": 1.5, "reward": 2}
