"""매물대 골든 테스트(ADR 0017): 손계산 + 독립 구현(reference.py, 분수) 교차 + 미래 데이터 없음."""

import math

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Ohlcv, PriceLine
from app.analysis.formulas.volume_profile import VOLUME_PROFILE

from . import reference as ref
from .test_support_resistance import make_ohlcv, ticked

NAN = math.nan
LOOKBACK = {"lookback": 20}
Bar = tuple[float, float, float]  # 저가, 고가, 거래량
# 100~150 전체에 고르게 거래된 5봉: 폭 1 인 칸 50개에 1 씩 쌓인다
EVEN: list[Bar] = [(100, 150, 10)] * 5


def bars(rows: list[Bar], filler: Bar = (110, 111, 0), n: int = 20, close: float = 110) -> Ohlcv:
    """앞을 거래 없는 봉으로 채워 n 봉으로 만든다"""
    rows = [filler] * (n - len(rows)) + rows
    low, high, volume = (np.array(c, dtype=np.float64) for c in zip(*rows, strict=True))
    closes = np.full(n, float(close))
    return Ohlcv(closes, high, low, closes, volume)


def prices(lines: list[PriceLine]) -> dict[str, float]:
    return {x.profile.level: round(x.price, 6) for x in lines if x.profile}


# ── 손 계산 ──


def test_overlap_and_value_area_hand() -> None:
    # 120~122 에 20 → 20·21번 칸에 10 씩, 121~122 에 10 → 21번 칸에 10. 칸: 20번 11, 21번 21, 나머지 1. 합 80
    # POC 21번(121.5). 70% = 56: 21 + 20번 11 = 32 → 위아래가 1 로 같아 아래로 19~0번 20칸(52) →
    # 아래가 끝나 위로 22~25번 4칸(56). 구간은 0~25번 = 100~126
    lines = VOLUME_PROFILE(bars([*EVEN, (120, 122, 20), (121, 122, 10)]), LOOKBACK)
    assert prices(lines) == {"VAH": 126, "POC": 121.5, "VAL": 100}
    assert [x.profile.level for x in lines if x.profile] == ["VAH", "POC", "VAL"]
    for x in lines:
        assert (x.kind, x.touches, x.first_touch, x.last_touch) == (
            "volume_profile",
            None,
            None,
            None,
        )
        assert x.valid_from == 19
        assert x.profile
        assert (x.profile.start, x.profile.value_area_share) == (0, pytest.approx(0.7))


def test_shares_hand() -> None:
    # 위와 같은 봉. 20번 칸 11/80, 21번 21/80, 나머지 1/80. 선 3개가 같은 칸을 가진다
    lines = VOLUME_PROFILE(bars([*EVEN, (120, 122, 20), (121, 122, 10)]), LOOKBACK)
    expected = [1 / 80] * 50
    expected[20:22] = [11 / 80, 21 / 80]
    for x in lines:
        assert x.profile
        assert (x.profile.low, x.profile.high) == (100, 150)
        assert x.profile.shares == pytest.approx(expected)
        assert sum(x.profile.shares) == pytest.approx(1)


def test_value_area_goes_to_larger_neighbor() -> None:
    # 21번 40+1, 22번 30+1, 20번 20+1. 합 140, 70% = 98: 41 + 위 31 + 아래 21 = 93 → 아래(같으면) 5칸
    lines = VOLUME_PROFILE(bars([*EVEN, (121, 122, 40), (122, 123, 30), (120, 121, 20)]), LOOKBACK)
    assert prices(lines) == {"VAH": 123, "POC": 121.5, "VAL": 115}


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        (150, {"VAH": 150, "POC": 149.5, "VAL": 121}),  # 최고가는 마지막 칸: 21 + 아래 28칸 = 49
        (120, {"VAH": 129, "POC": 120.5, "VAL": 100}),  # 칸 경계는 위 칸: 21 + 아래 20 + 위 8
        (100, {"VAH": 129, "POC": 100.5, "VAL": 100}),
    ],
)
def test_flat_bar_goes_to_one_cell(price: float, expected: dict[str, float]) -> None:
    # 고가=저가인 봉의 거래량 20 은 한 칸에. 합 70, 70% = 49
    assert prices(VOLUME_PROFILE(bars([*EVEN, (price, price, 20)]), LOOKBACK)) == expected


@pytest.mark.parametrize("price", [10.1, 12.3, 14.1, 14.6])
def test_decimal_edge_goes_to_upper_cell(price: float) -> None:
    # 구간 10~15, 폭 0.1. 경계의 가격은 위 칸이라 POC 는 price + 0.05. 소수 오차로 아래 칸에 들어가면 안 된다
    rows: list[Bar] = [(10, 15, 10)] * 5
    data = bars([*rows, (price, price, 20)], filler=(11, 12, 0), close=11)
    assert prices(VOLUME_PROFILE(data, LOOKBACK))["POC"] == round(price + 0.05, 6)


def test_equal_neighbors_go_down_despite_rounding() -> None:
    # 폭 0.1. 18봉이 모든 칸에 18/50=0.36, 12.3~13.2 봉이 9칸에 1/3, 12.7~12.8 봉이 한 칸에 3. 합 24, 70% = 16.8
    # POC 12.75 = 3.69333. 옆 8칸은 0.69333 로 같다: 아래 4칸, 위 4칸 → 9.24. 남은 7.56 은 0.36 씩 아래로 21칸
    # → 아래 끝 12.3 - 2.1 = 10.2, 위 끝 13.2
    rows: list[Bar] = [(10, 15, 1)] * 18 + [(12.3, 13.2, 3), (12.7, 12.8, 3)]
    assert prices(VOLUME_PROFILE(bars(rows, close=12), LOOKBACK)) == {
        "VAH": 13.2,
        "POC": 12.75,
        "VAL": 10.2,
    }


def test_equal_cells_take_lowest_despite_rounding() -> None:
    # 같은 봉 20개면 모든 칸이 같다 → POC 는 맨 아래 칸, 70% 는 정확히 35칸(10.1 + 3.6 * 0.7 = 12.62)
    data = bars([(10.1, 13.7, 7)] * 20, close=11)
    lines = VOLUME_PROFILE(data, LOOKBACK)
    assert prices(lines) == {"VAH": 12.62, "POC": 10.136, "VAL": 10.1}


def test_only_lookback_bars_including_last() -> None:
    # 25봉 가운데 앞 5봉(큰 거래량, 넓은 범위)은 창 밖이다
    old: list[Bar] = [(50, 300, 1000)] * 5
    recent: list[Bar] = [(110, 111, 0)] * 14 + [*EVEN, (150, 150, 20)]
    lines = VOLUME_PROFILE(bars(old + recent, n=25), LOOKBACK)
    assert prices(lines)["POC"] == 149.5
    assert {(x.valid_from, x.profile.start) for x in lines if x.profile} == {(24, 5)}


@pytest.mark.parametrize(
    "data",
    [
        bars(EVEN, n=19),  # 봉 부족
        bars([*EVEN, (0, 120, 5)]),  # 0 이하 저가
        bars([*EVEN, (-37.6, 120, 5)]),
        bars([(110, 111, 5)] * 20, close=112),  # 폭이 종가의 1% 미만
        bars([(100, 150, 0)] * 20),  # 거래량이 모두 0
        bars([*EVEN, (110, 120, NAN)]),  # 거래량이 빠진 봉
        bars([*EVEN, (110, 120, 51)]),  # 한 봉(20봉의 5%)이 절반 초과
        bars([(NAN, NAN, 5)] * 20),  # 모두 빠진 봉
        bars(EVEN).take(slice(0, 0)),  # 빈 입력
    ],
)
def test_no_lines(data: Ohlcv) -> None:
    assert VOLUME_PROFILE(data, LOOKBACK) == []


@pytest.mark.parametrize(("last_close", "count"), [(200.0, 3), (201.0, 0)])
def test_minimum_width_is_one_percent_of_last_close(last_close: float, count: int) -> None:
    # 폭 2(200~202). 200 의 1% 는 2.00(통과), 201 의 1% 는 2.01(모자람)
    data = bars([(200, 202, 5)] * 20, close=100)
    data.close[-1] = last_close
    assert len(VOLUME_PROFILE(data, LOOKBACK)) == count


def test_exactly_half_in_top_bars_is_allowed() -> None:
    assert len(VOLUME_PROFILE(bars([*EVEN, (110, 120, 50)]), LOOKBACK)) == 3


@pytest.mark.parametrize(("lookback", "count"), [(20, 1), (21, 2), (120, 6), (500, 25)])
def test_top_bars_are_five_percent_rounded_up(lookback: int, count: int) -> None:
    # 거래가 count 봉에만 있으면 거절, 같은 크기로 두 배보다 많은 봉에 나뉘면 허용
    params = {"lookback": lookback}
    few: list[Bar] = [(100, 150, 10)] * (2 * count - 1)
    enough: list[Bar] = [(100, 150, 10)] * (2 * count)
    assert VOLUME_PROFILE(bars(few, n=lookback), params) == []
    assert len(VOLUME_PROFILE(bars(enough, n=lookback), params)) == 3


def test_missing_bars_are_not_counted_and_indices_restored() -> None:
    # 22봉 중 0·3번이 빠지면 남는 20봉이 창이고 첫 봉은 1번이다. 빠진 봉의 거래량은 쓰지 않는다
    data = bars([*EVEN, (150, 150, 20)], n=22)
    for i in (0, 3):
        data.high[i] = data.low[i] = NAN
        data.volume[i] = 1e9
    lines = VOLUME_PROFILE(data, LOOKBACK)
    assert prices(lines)["POC"] == 149.5
    assert {(x.valid_from, x.profile.start) for x in lines if x.profile} == {(21, 1)}
    full = VOLUME_PROFILE(bars([*EVEN, (150, 150, 20)]), LOOKBACK)
    assert [x.profile and x.profile.shares for x in lines] == [
        x.profile and x.profile.shares for x in full
    ]
    assert VOLUME_PROFILE(data.take(slice(0, 21)), LOOKBACK) == []  # 남는 봉이 19개


# ── 독립 구현 교차·미래 데이터 없음 ──


@pytest.mark.parametrize(("lookback", "step"), [(20, 5), (60, 17), (120, 31)])
@pytest.mark.parametrize("tick", [False, True])
def test_no_lookahead_and_matches_reference(lookback: int, step: int, tick: bool) -> None:
    """t 까지 자른 입력의 결과 = 전체 이력에서 t 까지만 훑는 분수 계산. 반올림한 시계열에는 같은 칸이 많다"""
    walk = make_ohlcv(600, 20261224)
    data = ticked(walk, missing=[]) if tick else walk
    high, low, volume = list(data.high), list(data.low), list(data.volume)
    for t in range(lookback - 2, len(data), step):
        lines = VOLUME_PROFILE(data.upto(t), {"lookback": lookback})
        expected = ref.volume_profile(high, low, volume, t, lookback)
        if expected is None:
            assert lines == [], t
            continue
        assert [x.price for x in lines] == pytest.approx(list(expected[:3]), abs=1e-7), t
        for x in lines:
            assert x.profile
            assert (x.valid_from, x.profile.start) == (t, t - lookback + 1)
            assert x.profile.value_area_share == pytest.approx(expected[3], abs=1e-6)
            assert x.profile.shares == pytest.approx(expected[4], abs=1e-9)


def test_matches_reference_when_prices_sit_on_cell_edges() -> None:
    """구간 10~15 에 호가 0.1 이면 모든 가격이 칸 경계다. 고가=저가인 봉과 거래량이 같은 칸이 자주 나온다"""
    rng = np.random.default_rng(20261224)
    for case in range(80):
        ticks = np.sort(rng.integers(100, 151, (20, 2)), axis=1)
        ticks[rng.random(20) < 0.3, 1] = 0  # 0 으로 표시한 봉은 고가=저가
        rows = [
            (a / 10, (b or a) / 10, float(v))
            for (a, b), v in zip(ticks, rng.integers(1, 4, 20), strict=True)
        ]
        rows[0] = (10.0, 15.0, 3.0)
        low, high, volume = (list(c) for c in zip(*rows, strict=True))
        got = [x.price for x in VOLUME_PROFILE(bars(rows, close=12), LOOKBACK)]
        expected = ref.volume_profile(high, low, volume, 19, 20)
        assert expected
        assert got == pytest.approx(list(expected[:3]), abs=1e-7), case


@pytest.mark.parametrize("lookback", [20, 120, 500])
def test_history_bars_is_enough(lookback: int) -> None:
    data = make_ohlcv(1500, 7)
    params = VOLUME_PROFILE.resolve({"lookback": lookback})
    cut = len(data) - VOLUME_PROFILE.history_bars(params)
    recent = VOLUME_PROFILE(data.take(slice(cut, len(data))), params)
    assert len(recent) == 3
    assert prices(recent) == prices(VOLUME_PROFILE(data, params))


# ── 레지스트리 ──


def test_registered() -> None:
    assert formulas.get("volume_profile") is VOLUME_PROFILE
    assert (VOLUME_PROFILE.version, VOLUME_PROFILE.resolve()) == (1, {"lookback": 120})
    for bad in (19, 501, 20.5):
        with pytest.raises(ValueError, match="lookback"):
            VOLUME_PROFILE.resolve({"lookback": bad})
