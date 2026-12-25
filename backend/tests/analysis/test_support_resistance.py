"""지지·저항선 골든 테스트(ADR 0009): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Ohlcv, PriceLine
from app.analysis.formulas.support_resistance import (
    ATR_PERIOD,
    SUPPORT_RESISTANCE,
    lines_from_pivots,
)
from app.analysis.indicators import atr
from app.analysis.pivots import Pivot, confirmed_pivots

from . import reference as ref

NAN = math.nan

# ── 손 계산 ──
# 15봉, 창 left=right=2, ATR 은 1 로 고정(폭 기준 k·1, 묶음 폭 tol·1)
#   봉:   0   1   2   3   4   5   6   7     8   9  10   11  12  13  14
HIGH = [10, 11, 13, 11, 10, 11, 12, 13.2, 12, 11, 10, 11, 12, 12, 11]
LOW = [9, 10, 12, 10, 8, 9, 10, 12, 11, 10, 8.1, 10, 11, 11, 10]
ONES = [1.0] * 15
# 고점: 2(13, 창 0~4, 폭 13-8=5, 확정 4) · 7(13.2, 창 5~9, 폭 13.2-9=4.2, 확정 9)
#       12(12, 창 10~14. 13 번 봉도 12 지만 가장 왼쪽만 → 같은 반응을 두 번 세지 않는다. 폭 12-8.1=3.9, 확정 14)
# 저점: 4(8, 창 2~6, 폭 13-8=5, 확정 6) · 10(8.1, 창 8~12, 폭 12-8.1=3.9, 확정 12)
HAND_PIVOTS = [
    Pivot(2, "high", 13, 4),
    Pivot(4, "low", 8, 6),
    Pivot(7, "high", 13.2, 9),
    Pivot(10, "low", 8.1, 12),
    Pivot(12, "high", 12, 14),
]
PARAMS = {"tol": 0.5, "min_touches": 2, "lookback": 250, "max_lines": 3}


def test_pivots_hand() -> None:
    assert confirmed_pivots(HIGH, LOW, ONES, left=2, right=2, k=1.0) == HAND_PIVOTS


def test_pivots_noise_filter_uses_atr_multiple() -> None:
    # k=4.5: 폭 5 인 2·4 번만 남는다(4.2·3.9 는 걸러진다)
    assert [p.index for p in confirmed_pivots(HIGH, LOW, ONES, left=2, right=2, k=4.5)] == [2, 4]


def test_lines_hand() -> None:
    # 가격 순 8, 8.1, 12, 13, 13.2 → 묶음 첫 가격과의 차이 8.1-8=0.1 · 12-8=4(새 묶음) · 13-12=1(새 묶음) · 13.2-13=0.2
    # → tol 0.5 로 {8, 8.1} {12} {13, 13.2}
    # 반응 2번 이상: {8, 8.1} 평균 8.05(확정 6·12 → 두 번째 확정 12 부터 유효), {13, 13.2} 평균 13.1(확정 4·9 → 9)
    # 종가 10.5 → 8.05 지지, 13.1 저항
    lines = lines_from_pivots(HAND_PIVOTS, end=14, atr_end=1.0, close_end=10.5, params=PARAMS)
    assert lines == [
        PriceLine(pytest.approx(8.05), "support", 2, 4, 10, 12),  # type: ignore[arg-type]
        PriceLine(pytest.approx(13.1), "resistance", 2, 2, 7, 9),  # type: ignore[arg-type]
    ]


def test_group_width_is_capped_at_tol() -> None:
    # 0, 0.4, 0.8, 1.2: 이웃 차이는 모두 0.4 지만 묶음 폭은 tol(0.5) 이하 → {0, 0.4} {0.8, 1.2} (하나로 이어지지 않는다)
    pivots = [Pivot(i, "low", price, i + 2) for i, price in enumerate([0, 0.4, 0.8, 1.2])]
    lines = lines_from_pivots(pivots, end=10, atr_end=1.0, close_end=5, params=PARAMS)
    assert [round(x.price, 2) for x in lines] == [1.0, 0.2]


def test_lines_min_touches_one_keeps_single_pivots() -> None:
    lines = lines_from_pivots(
        HAND_PIVOTS, end=14, atr_end=1.0, close_end=10.5, params={**PARAMS, "min_touches": 1}
    )
    # 단일 피벗 12 도 저항이 되고, 종가에서 가까운 순(12 → 13.1)
    assert [(round(x.price, 2), x.kind, x.valid_from) for x in lines] == [
        (8.05, "support", 6),
        (12, "resistance", 14),
        (13.1, "resistance", 4),
    ]


def test_lines_lookback_drops_old_pivots() -> None:
    # lookback 10: 14-10=4 보다 뒤(5~14) 봉의 피벗만 → 7(13.2)·10(8.1)·12(12), 반응 2번인 묶음이 없다
    params = {**PARAMS, "lookback": 10}
    assert lines_from_pivots(HAND_PIVOTS, end=14, atr_end=1.0, close_end=10.5, params=params) == []


def test_lines_max_lines_nearest_first() -> None:
    pivots = [Pivot(i, "low", price, i + 2) for i, price in enumerate([1, 1, 5, 5, 9, 9])]
    lines = lines_from_pivots(
        pivots, end=10, atr_end=1.0, close_end=10, params={**PARAMS, "max_lines": 2}
    )
    assert [x.price for x in lines] == [9, 5]  # 1 은 가장 멀어 빠진다


def test_price_equal_to_close_is_support() -> None:
    pivots = [Pivot(0, "high", 10, 2), Pivot(3, "high", 10, 5)]
    lines = lines_from_pivots(pivots, end=6, atr_end=1.0, close_end=10, params=PARAMS)
    assert [x.kind for x in lines] == ["support"]


def test_unknown_atr_or_close_gives_no_lines() -> None:
    for atr_end, close_end in [(NAN, 10.5), (1.0, NAN)]:
        assert (
            lines_from_pivots(
                HAND_PIVOTS, end=14, atr_end=atr_end, close_end=close_end, params=PARAMS
            )
            == []
        )


@pytest.mark.parametrize(
    ("high", "low", "atr_", "expected"),
    [
        (HIGH[:4], LOW[:4], ONES[:4], []),  # 창(5봉)보다 짧다
        (HIGH, LOW, [NAN] * 15, []),  # ATR 이 없으면 폭을 판단하지 않는다
        ([5.0] * 15, [5.0] * 15, ONES, []),  # 완전 횡보: 폭 0 < k
    ],
)
def test_pivots_edges(
    high: list[float], low: list[float], atr_: list[float], expected: list[Pivot]
) -> None:
    assert confirmed_pivots(high, low, atr_, left=2, right=2, k=1.0) == expected


def test_flat_series_with_k_zero_takes_leftmost_only() -> None:
    # 폭 0 도 통과(k=0)하면, 모든 창이 같은 값이라 '가장 왼쪽' 조건을 만족하는 건 창의 왼쪽 끝이 left 인 첫 봉뿐
    got = confirmed_pivots([5.0] * 7, [5.0] * 7, [1.0] * 7, left=2, right=2, k=0.0)
    assert got == []  # 2번 봉의 창 0~4 에서 가장 왼쪽은 0번이다 → 어느 봉도 피벗이 아니다


def test_missing_bar_blocks_windows_that_contain_it() -> None:
    high, low = list(HIGH), list(LOW)
    high[3] = low[3] = NAN  # 3번이 든 창(가운데 1~5)은 판단하지 않는다 → 2·4 번 피벗이 빠진다
    got = confirmed_pivots(high, low, ONES, left=2, right=2, k=1.0)
    assert [p.index for p in got] == [7, 10, 12]


# ── 독립 구현 교차 ──


def make_ohlcv(n: int, seed: int) -> Ohlcv:
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    high = close + rng.uniform(0, 1.5, n)
    low = close - rng.uniform(0, 1.5, n)
    open_ = close + rng.normal(0, 0.3, n)
    return Ohlcv(open_, high, low, close, rng.uniform(1e5, 1e6, n))


@pytest.fixture(scope="module")
def walk() -> Ohlcv:
    return make_ohlcv(600, 20261221)


def test_atr_matches_reference(walk: Ohlcv) -> None:
    expected = ref.atr(list(walk.high), list(walk.low), list(walk.close), ATR_PERIOD)
    got = atr(walk.high, walk.low, walk.close, ATR_PERIOD)
    for i, (g, e) in enumerate(zip(got, expected, strict=True)):
        assert math.isnan(g) if e is None else g == pytest.approx(e, abs=1e-9), i


@pytest.mark.parametrize(("left", "right", "k"), [(5, 5, 1.0), (3, 2, 0.5), (2, 4, 0.0)])
def test_pivots_match_reference(walk: Ohlcv, left: int, right: int, k: float) -> None:
    vol = atr(walk.high, walk.low, walk.close, ATR_PERIOD)
    expected = ref.pivots(
        list(walk.high), list(walk.low), [None if math.isnan(v) else v for v in vol], left, right, k
    )
    got = confirmed_pivots(walk.high, walk.low, vol, left=left, right=right, k=k)
    assert [(p.index, p.side, p.price, p.confirmed_at) for p in got] == expected
    assert got  # 비교할 피벗이 실제로 있다


@pytest.mark.parametrize(
    "overrides",
    [{}, {"tol": 1.5, "min_touches": 3}, {"left": 3, "right": 3, "k": 0.5, "max_lines": 10}],
)
def test_support_resistance_matches_reference(walk: Ohlcv, overrides: dict[str, float]) -> None:
    params = SUPPORT_RESISTANCE.resolve(overrides)
    vol = atr(walk.high, walk.low, walk.close, ATR_PERIOD)
    ps = ref.pivots(
        list(walk.high),
        list(walk.low),
        [None if math.isnan(v) else v for v in vol],
        int(params["left"]),
        int(params["right"]),
        params["k"],
    )
    end = len(walk) - 1
    expected = ref.lines(
        ps,
        end,
        float(vol[end]),
        float(walk.close[end]),
        params["tol"],
        int(params["min_touches"]),
        int(params["lookback"]),
        int(params["max_lines"]),
    )
    got = SUPPORT_RESISTANCE(walk, overrides)
    assert [(x.kind, x.touches, x.first_touch, x.last_touch, x.valid_from) for x in got] == [
        e[1:] for e in expected
    ]
    assert [x.price for x in got] == pytest.approx([e[0] for e in expected], abs=1e-9)
    assert got  # 비교할 선이 실제로 있다


def ticked(ohlcv: Ohlcv, missing: list[int]) -> Ohlcv:
    """가격을 0.5 단위로 반올림해 같은 값(가장 왼쪽 규칙)이 생기게 하고, 몇 봉은 빠진 봉(NaN)으로"""
    high, low, close = (np.round(a * 2) / 2 for a in (ohlcv.high, ohlcv.low, ohlcv.close))
    for i in missing:
        high[i] = low[i] = close[i] = NAN
    return Ohlcv(ohlcv.open, high, low, close, ohlcv.volume)


@pytest.mark.parametrize("seed", range(5))
def test_pivots_match_reference_with_ties_and_gaps(seed: int) -> None:
    data = ticked(make_ohlcv(300, seed), missing=[40, 41, 150])
    vol = np.ones(300)  # ATR 은 NaN 을 끝까지 퍼뜨리므로 고정값으로 창 판정만 교차한다
    for left, right, k in [(5, 5, 1.0), (2, 3, 0.0)]:
        got = confirmed_pivots(data.high, data.low, vol, left=left, right=right, k=k)
        expected = ref.pivots(list(data.high), list(data.low), [1.0] * 300, left, right, k)
        assert [(p.index, p.side, p.price, p.confirmed_at) for p in got] == expected
        assert {40, 41, 150}.isdisjoint(p.index for p in got)


def test_missing_bars_are_dropped_and_indices_restored(walk: Ohlcv) -> None:
    """빠진 봉이 ATR 을 끝까지 NaN 으로 만들어 선이 사라지지 않게, 그 봉을 빼고 계산한 뒤 봉 번호를 되돌린다"""
    gaps = [100, 101, 350]
    data = ticked(walk, missing=gaps)
    kept = np.array([i for i in range(len(walk)) if i not in gaps])
    expected = SUPPORT_RESISTANCE(data.take(kept))
    got = SUPPORT_RESISTANCE(data)
    assert got
    assert [x.price for x in got] == [x.price for x in expected]
    assert [(x.first_touch, x.last_touch, x.valid_from) for x in got] == [
        (int(kept[x.first_touch]), int(kept[x.last_touch]), int(kept[x.valid_from]))
        for x in expected
    ]


# ── 미래 데이터 없음 ──


@pytest.mark.parametrize("t", [150, 333, 480, 599])
@pytest.mark.parametrize("overrides", [{}, {"left": 3, "right": 8}])
def test_no_lookahead(walk: Ohlcv, t: int, overrides: dict[str, float]) -> None:
    """t 까지 자른 입력의 결과 = 전체에서 t 까지 확정된 피벗만 쓴 결과. 뒤 봉이 붙어도 그 시점 결과가 바뀌지 않는다"""
    params = SUPPORT_RESISTANCE.resolve(overrides)
    left, right = int(params["left"]), int(params["right"])
    vol = atr(walk.high, walk.low, walk.close, ATR_PERIOD)
    full = confirmed_pivots(walk.high, walk.low, vol, left=left, right=right, k=params["k"])
    upto = walk.upto(t)
    assert confirmed_pivots(
        upto.high, upto.low, vol[: t + 1], left=left, right=right, k=params["k"]
    ) == [p for p in full if p.confirmed_at <= t]
    lines = SUPPORT_RESISTANCE(upto, overrides)
    assert lines == lines_from_pivots(
        full, end=t, atr_end=float(vol[t]), close_end=float(walk.close[t]), params=params
    )
    assert lines  # 비교할 선이 실제로 있다
    assert all(x.valid_from <= t and x.last_touch <= t - right for x in lines)


def test_recent_extreme_is_not_a_pivot_until_confirmed() -> None:
    # 마지막 봉이 가장 높아도 오른쪽 확인 봉이 없으니 아직 피벗이 아니다
    ohlcv = make_ohlcv(100, 7)
    high = ohlcv.high.copy()
    high[-3] = high.max() + 50
    got = confirmed_pivots(high, ohlcv.low, np.ones(100), left=5, right=5, k=1.0)
    assert all(p.index <= 100 - 1 - 5 for p in got)
    assert 97 not in [p.index for p in got]


# ── 레지스트리·파라미터 ──


def test_registry_lists_support_resistance() -> None:
    assert formulas.get("support_resistance") is SUPPORT_RESISTANCE
    assert [f.name for f in formulas.all_formulas()] == [
        "support_resistance",
        "split_buy",
        "fibonacci",
        "pivot_week",
        "pivot_month",
        "volume_profile",
        "pullback",
        "breakout",
        "oversold",
    ]
    with pytest.raises(KeyError):
        formulas.get("nope")


def test_resolve_defaults_and_types() -> None:
    params = SUPPORT_RESISTANCE.resolve({"tol": 1})
    assert params == {
        "left": 5,
        "right": 5,
        "k": 1.0,
        "tol": 1.0,
        "min_touches": 2,
        "lookback": 250,
        "max_lines": 3,
    }
    assert isinstance(params["left"], int)


@pytest.mark.parametrize(
    "overrides",
    [
        {"nope": 1},
        {"left": 1},
        {"tol": 9},
        {"left": 2.5},
        {"k": NAN},
        {"k": math.inf},
        {"left": "5"},
        {"k": None},
        {"left": True},
    ],
)
def test_resolve_rejects_bad_params(overrides: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="support_resistance"):
        SUPPORT_RESISTANCE.resolve(overrides)


def test_empty_input_gives_no_lines() -> None:
    empty = np.array([], dtype=np.float64)
    assert SUPPORT_RESISTANCE(Ohlcv(empty, empty, empty, empty, empty)) == []
