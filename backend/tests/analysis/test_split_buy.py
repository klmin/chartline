"""분할매수 골든 테스트(ADR 0011): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import BuyStep, Ohlcv, PriceLine
from app.analysis.formulas.split_buy import SPLIT_BUY, ladder
from app.analysis.formulas.support_resistance import (
    ATR_PERIOD,
    PIVOT_PARAMS,
    SUPPORT_RESISTANCE,
    grouped_lines,
)
from app.analysis.indicators import atr
from app.analysis.pivots import confirmed_pivots

from . import reference as ref
from .test_support_resistance import make_ohlcv, ticked

DEFAULT = SPLIT_BUY.resolve()


def support(price: float) -> PriceLine:
    return PriceLine(price, "support", 3, 10, 40, 25)


def climb(
    supports: list[float],
    close: float = 100,
    atr_end: float = 2,
    **params: float,
) -> list[PriceLine]:
    return ladder(
        [support(p) for p in supports],
        end=50,
        atr_end=atr_end,
        close_end=close,
        params=SPLIT_BUY.resolve(params),
    )


def prices(lines: list[PriceLine]) -> list[tuple[float, str]]:
    return [(x.price, x.buy.source if x.buy else x.kind) for x in lines]


# ── 손 계산 ── 종가 100, ATR 2 → 간격은 2(gap 1) 이상 6(max_gap 3) 이하


def test_supports_within_range_are_used_nearest_first() -> None:
    # 1차: 94~98 에서 가장 가까운 97 · 2차: 91~95 → 94 · 3차: 88~92 → 90 · 손절 90-2=88
    assert prices(climb([90, 94, 97])) == [
        (97, "support"),
        (94, "support"),
        (90, "support"),
        (88, "stop"),
    ]


def test_too_close_supports_are_skipped() -> None:
    # 99(간격 1)는 건너뛰고 97. 96(97 과 1 차이)도 건너뛰고 94
    assert prices(climb([99, 97, 96, 94], steps=2)) == [
        (97, "support"),
        (94, "support"),
        (92, "stop"),
    ]


def test_range_bounds_are_inclusive() -> None:
    assert prices(climb([98], steps=1))[0] == (98, "support")
    assert prices(climb([94], steps=1))[0] == (94, "support")
    assert prices(climb([93.9], steps=1))[0] == (98, "atr")  # 상한 밖


def test_far_support_is_reached_by_filling_with_atr() -> None:
    # 91 은 종가에서 9(>6) → 1차는 98. 2차 범위 92~96 에 없음 → 96. 3차 범위 90~94 → 91
    assert prices(climb([91])) == [(98, "atr"), (96, "atr"), (91, "support"), (89, "stop")]


def test_no_support_fills_with_atr_and_has_no_reaction() -> None:
    lines = climb([])
    assert prices(lines) == [(98, "atr"), (96, "atr"), (94, "atr"), (92, "stop")]
    assert all(x.touches is x.first_touch is x.last_touch is None for x in lines)
    assert [x.valid_from for x in lines] == [50] * 4  # 기준 봉


def test_support_step_keeps_reaction_of_the_line() -> None:
    first = climb([97])[0]
    assert (first.touches, first.first_touch, first.last_touch, first.valid_from) == (3, 10, 40, 25)


def test_max_gap_below_gap_ignores_supports() -> None:
    assert prices(climb([97], gap=2, max_gap=1, steps=1))[0] == (96, "atr")


def test_equal_money_average_is_harmonic() -> None:
    # 종가 75, ATR 25 → 1차 50, 2차 25
    # 100원씩: 50원에 2주, 25원에 4주 → 200원 / 6주 = 33.33(단순 평균 37.5 가 아니다)
    lines = climb([50, 25], close=75, atr_end=25, steps=2, stop=0.5)
    assert prices(lines) == [(50, "support"), (25, "support"), (12.5, "stop")]
    assert [x.buy for x in lines[:2]] == [
        BuyStep(1, 0.5, pytest.approx(50), "support"),  # type: ignore[arg-type]
        BuyStep(2, 0.5, pytest.approx(100 / 3), "support"),  # type: ignore[arg-type]
    ]
    # 손절 12.5: 6주를 팔면 75원 → 200원 대비 62.5% 손실
    assert lines[-1].loss_rate == pytest.approx(0.625)
    assert [x.loss_rate for x in lines[:2]] == [None, None]


def test_ramp_weights() -> None:
    # ramp 1 → 1:2:3
    weights = [x.buy.weight for x in climb([], ramp=1) if x.buy]
    assert weights == pytest.approx([1 / 6, 2 / 6, 3 / 6])


def test_non_positive_prices_are_not_emitted() -> None:
    # 종가 5, ATR 2: 3 · 1 · (-1 → 없음). 비중은 남은 두 차수로 나누고, 손절 1-2 < 0 이라 손절선도 없다
    lines = climb([], close=5)
    assert prices(lines) == [(3, "atr"), (1, "atr")]
    assert [x.buy.weight for x in lines if x.buy] == [0.5, 0.5]
    assert climb([], close=2) == []  # 1차가 0


def test_zero_within_float_error_is_not_a_price() -> None:
    # 0.4 에서 0.1 씩 네 번 빼면 0 이 아니라 2.8e-17 이 남는다
    assert 0 < 0.4 - 0.1 - 0.1 - 0.1 - 0.1 < 1e-15
    # 4차는 0 이라 내지 않고 세 차수에 1/3 씩 나눈다. 손절(0.1 - 0.1)도 없다
    lines = climb([], close=0.4, atr_end=0.1, steps=4)
    assert [(round(x.price, 9), x.kind) for x in lines] == [
        (0.3, "buy"),
        (0.2, "buy"),
        (0.1, "buy"),
    ]
    assert [x.buy.weight for x in lines if x.buy] == pytest.approx([1 / 3] * 3)


def test_long_halt_gives_no_lines() -> None:
    # 거래정지: 같은 가격의 봉이 이어지면 ATR 이 0 으로 줄어들 뿐 0 이 되지 않는다
    walk = make_ohlcv(300, 1)
    assert SPLIT_BUY(walk)
    halted = Ohlcv(
        *(
            np.append(a, np.full(120, walk.close[-1]))
            for a in (walk.open, walk.high, walk.low, walk.close, walk.volume)
        )
    )
    assert atr(halted.high, halted.low, halted.close, ATR_PERIOD)[-1] > 0
    assert SPLIT_BUY(halted) == []


@pytest.mark.parametrize(
    ("close", "atr_end"), [(math.nan, 2), (100, math.nan), (100, 0), (-37.6, 2)]
)
def test_unusable_inputs_give_no_lines(close: float, atr_end: float) -> None:
    assert climb([], close=close, atr_end=atr_end) == []


# ── 독립 구현 교차 ──


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize(
    "overrides",
    [{}, {"steps": 5, "gap": 0.5, "ramp": 1.5, "stop": 2}, {"max_gap": 20, "min_touches": 3}],
)
def test_matches_reference(seed: int, overrides: dict[str, float]) -> None:
    walk = make_ohlcv(600, seed)
    walk = Ohlcv(walk.open + 100, walk.high + 100, walk.low + 100, walk.close + 100, walk.volume)
    p = SPLIT_BUY.resolve(overrides)
    vol = ref.atr(list(walk.high), list(walk.low), list(walk.close), ATR_PERIOD)
    end, atr_end, close_end = len(walk) - 1, vol[-1], float(walk.close[-1])
    assert atr_end is not None
    pivots = ref.pivots(
        list(walk.high), list(walk.low), vol, int(p["left"]), int(p["right"]), p["k"]
    )
    found = ref.lines(
        pivots,
        end,
        atr_end,
        close_end,
        p["tol"],
        int(p["min_touches"]),
        int(p["lookback"]),
        max_lines=10_000,
    )
    steps, stop, loss = ref.split_buy(
        [f[0] for f in found if f[1] == "support"],
        atr_end,
        close_end,
        int(p["steps"]),
        p["gap"],
        p["max_gap"],
        p["ramp"],
        p["stop"],
    )
    *buys, last = SPLIT_BUY(walk, overrides)
    got = [(x.price, x.buy.weight, x.buy.average_price) for x in buys if x.buy]
    assert np.array(got) == pytest.approx(np.array([s[:3] for s in steps]), abs=1e-9)
    assert [x.buy.source for x in buys if x.buy] == [s[3] for s in steps]
    assert (last.kind, last.price, last.loss_rate) == (
        "stop",
        pytest.approx(stop, abs=1e-9),
        pytest.approx(loss, abs=1e-9),
    )


def test_random_walks_cover_both_sources() -> None:
    sources = {x.buy.source for s in range(6) for x in SPLIT_BUY(make_ohlcv(600, s)) if x.buy}
    assert sources == {"support", "atr"}


# ── 미래 데이터·빠진 봉 ──


@pytest.mark.parametrize("t", [150, 333, 480, 599])
def test_no_lookahead(t: int) -> None:
    """t 까지 자른 입력의 결과 = 전체에서 t 까지 확정된 피벗만 쓴 결과"""
    walk = make_ohlcv(600, 20261221)
    vol = atr(walk.high, walk.low, walk.close, ATR_PERIOD)
    full = confirmed_pivots(walk.high, walk.low, vol, left=5, right=5, k=DEFAULT["k"])
    at_t = {"end": t, "atr_end": float(vol[t]), "close_end": float(walk.close[t])}
    lines = grouped_lines(full, **at_t, params=DEFAULT)  # type: ignore[arg-type]
    expected = ladder([x for x in lines if x.kind == "support"], **at_t, params=DEFAULT)  # type: ignore[arg-type]
    got = SPLIT_BUY(walk.upto(t))
    assert got == expected
    assert got
    assert all(x.valid_from <= t for x in got)


def test_missing_bars_are_dropped_and_indices_restored() -> None:
    gaps = [100, 101, 350, 599]  # 마지막 봉도 빠졌다 → 기준 봉은 598
    data = ticked(make_ohlcv(600, 3), missing=gaps)
    kept = [i for i in range(600) if i not in gaps]
    expected = SPLIT_BUY(data.take(np.array(kept)))
    got = SPLIT_BUY(data)
    assert [x.price for x in got] == [x.price for x in expected]
    assert [x.valid_from for x in got] == [kept[x.valid_from] for x in expected]
    assert [x.first_touch for x in got] == [
        None if x.first_touch is None else kept[x.first_touch] for x in expected
    ]
    assert got[-1].valid_from == 598


def test_empty_or_all_missing_input_gives_no_lines() -> None:
    for column in (np.array([]), np.full(30, np.nan)):
        assert SPLIT_BUY(Ohlcv(column, column, column, column, column)) == []


# ── 레지스트리 ──


def test_registry_and_versions() -> None:
    assert formulas.get("split_buy") is SPLIT_BUY
    # 피벗·묶기 정의를 함께 쓴다: 한쪽 버전을 올리면 다른 쪽도 올려야 하는지 확인하고 여기를 고친다(ADR 0011 6항)
    assert (SUPPORT_RESISTANCE.version, SPLIT_BUY.version) == (1, 1)
    assert set(PIVOT_PARAMS) <= set(SPLIT_BUY.params) & set(SUPPORT_RESISTANCE.params)
