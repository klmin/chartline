"""피보나치 되돌림 골든 테스트(ADR 0015): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Ohlcv, PriceLine
from app.analysis.formulas.fibonacci import FIBONACCI

from . import reference as ref
from .test_support_resistance import make_ohlcv, ticked

NAN = math.nan
LOOKBACK = {"lookback": 20}


def bars(highs: dict[int, float], lows: dict[int, float], n: int = 20) -> Ohlcv:
    """고가 110·저가 105·종가 107 인 봉들에서 몇 봉의 고가·저가만 바꾼다"""
    high, low, close = np.full(n, 110.0), np.full(n, 105.0), np.full(n, 107.0)
    for i, v in highs.items():
        high[i] = v
    for i, v in lows.items():
        low[i] = v
    return Ohlcv(close, high, low, close, np.full(n, NAN))


def prices(lines: list[PriceLine]) -> list[float]:
    return [round(x.price, 6) for x in lines]


# ── 손 계산 ──


def test_rising_swing_hand() -> None:
    # 저점 100(3번) → 고점 200(12번), 폭 100. 고점에서 내려온다: 200, 200-23.6, 200-38.2, …, 100
    lines = FIBONACCI(bars({12: 200}, {3: 100}), LOOKBACK)
    assert prices(lines) == [200, 176.4, 161.8, 150, 138.2, 121.4, 100]
    assert [x.swing.ratio for x in lines if x.swing] == [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]
    for x in lines:
        assert (x.kind, x.touches, x.first_touch, x.last_touch) == ("fibonacci", None, None, None)
        assert x.valid_from == 12
        assert x.swing
        assert (x.swing.start, x.swing.start_price) == (3, 100)
        assert (x.swing.end, x.swing.end_price, x.swing.truncated) == (12, 200, False)


def test_falling_swing_hand() -> None:
    # 고점 200(3번) → 저점 100(12번). 저점에서 올라간다: 100, 123.6, 138.2, …, 200
    lines = FIBONACCI(bars({3: 200}, {12: 100}), LOOKBACK)
    assert prices(lines) == [100, 123.6, 138.2, 150, 161.8, 178.6, 200]
    assert {(x.swing.start, x.swing.end) for x in lines if x.swing} == {(3, 12)}


def test_ties_take_latest_bar() -> None:
    # 고점 200 이 2·12번, 저점 100 이 5·8번 → 가장 최근인 12번·8번. 먼저 온 저점에서 시작하는 상승 구간
    (first, *_) = FIBONACCI(bars({2: 200, 12: 200}, {5: 100, 8: 100}), LOOKBACK)
    assert first.swing
    assert (first.swing.start, first.swing.end) == (8, 12)


def test_only_lookback_bars_including_last() -> None:
    # 25봉 중 최근 20봉(5~24)만 본다: 4번의 300 은 창 밖, 마지막 봉(24)의 200 은 창 안
    (first, *_) = FIBONACCI(bars({4: 300, 24: 200}, {10: 100}, n=25), LOOKBACK)
    assert first.price == 200
    assert first.valid_from == 24


@pytest.mark.parametrize(("start", "truncated"), [(5, True), (6, False)])
def test_truncated_when_start_is_first_bar_of_window(start: int, truncated: bool) -> None:
    lines = FIBONACCI(bars({15: 200}, {start: 100}, n=25), LOOKBACK)
    assert len(lines) == 7
    assert {x.swing.truncated for x in lines if x.swing} == {truncated}


@pytest.mark.parametrize(
    "data",
    [
        bars({12: 200}, {3: 100}, n=19),  # 봉 부족
        bars({12: 200}, {3: 0}),  # 0 이하 저가
        bars({12: 200}, {3: -37.6}),
        bars({7: 200}, {7: 100}),  # 최고가와 최저가가 같은 봉
        bars({}, {}, n=0),  # 빈 입력
        bars({i: NAN for i in range(20)}, {}),  # 모두 빠진 봉
    ],
)
def test_no_lines(data: Ohlcv) -> None:
    assert FIBONACCI(data, LOOKBACK) == []


@pytest.mark.parametrize(("last_close", "count"), [(200.0, 7), (201.0, 0)])
def test_minimum_width_is_one_percent_of_last_close(last_close: float, count: int) -> None:
    # 폭 2(고점 202, 저점 200). 마지막 종가만 바꾼다: 200 의 1% 는 2.00(통과), 201 의 1% 는 2.01(모자람)
    data = bars({}, {})
    high, low, close = np.full(20, 201.5), np.full(20, 200.5), np.full(20, 100.0)
    high[5], low[9], close[-1] = 202, 200, last_close
    assert len(FIBONACCI(Ohlcv(data.open, high, low, close, data.volume), LOOKBACK)) == count


def test_missing_bars_are_not_counted_and_indices_restored() -> None:
    # 22봉 중 0·6번이 빠지면 남는 20봉이 창이고 첫 봉은 1번이다. 두 점은 원래 번호로 돌아온다
    data = bars({0: NAN, 6: NAN, 15: 200}, {1: 100}, n=22)
    lines = FIBONACCI(data, LOOKBACK)
    assert len(lines) == 7
    for x in lines:
        assert x.swing
        assert (x.swing.start, x.swing.end, x.valid_from, x.swing.truncated) == (1, 15, 15, True)
    assert FIBONACCI(data.take(np.arange(21)), LOOKBACK) == []  # 남는 봉이 19개


# ── 독립 구현 교차·미래 데이터 없음 ──


def summary(lines: list[PriceLine]) -> list[tuple[float, float, int, int, bool]]:
    return [
        (x.swing.ratio, x.price, x.swing.start, x.swing.end, x.swing.truncated)
        for x in lines
        if x.swing
    ]


@pytest.mark.parametrize("lookback", [20, 120, 500])
@pytest.mark.parametrize("tick", [False, True])
def test_no_lookahead_and_matches_reference(lookback: int, tick: bool) -> None:
    """t 까지 자른 입력의 결과 = 전체 이력에서 t 까지만 훑는 독립 구현. 반올림한 시계열에는 같은 값이 많다"""
    walk = make_ohlcv(1500, 20261223)
    data = ticked(walk, missing=[]) if tick else walk
    high, low, close = list(data.high), list(data.low), list(data.close)
    found = []
    for t in range(lookback - 2, len(data)):
        got = summary(FIBONACCI(data.upto(t), {"lookback": lookback}))
        expected = ref.fibonacci(high, low, close, t, lookback)
        assert [(g[0], *g[2:]) for g in got] == [(e[0], *e[2:]) for e in expected], t
        assert [g[1] for g in got] == pytest.approx([e[1] for e in expected], abs=1e-9)
        found += got[:1]
    assert {truncated for *_, truncated in found} == {True, False}  # 두 경우가 모두 나온다


@pytest.mark.parametrize("lookback", [20, 120, 500])
def test_history_bars_is_enough(lookback: int) -> None:
    data = make_ohlcv(1500, 7)
    params = FIBONACCI.resolve({"lookback": lookback})
    cut = len(data) - FIBONACCI.history_bars(params)
    recent = summary(FIBONACCI(data.take(slice(cut, len(data))), params))
    assert recent
    assert summary(FIBONACCI(data, params)) == [
        (r, price, start + cut, end + cut, truncated) for r, price, start, end, truncated in recent
    ]


# ── 레지스트리 ──


def test_registered() -> None:
    assert formulas.get("fibonacci") is FIBONACCI
    assert (FIBONACCI.version, FIBONACCI.resolve()) == (1, {"lookback": 120})
    for bad in (19, 501, 20.5):
        with pytest.raises(ValueError, match="lookback"):
            FIBONACCI.resolve({"lookback": bad})
