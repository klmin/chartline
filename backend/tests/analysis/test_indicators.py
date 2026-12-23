"""지표 골든 테스트(ADR 0008): 손으로 계산한 작은 시계열 + 독립 구현(reference.py)과 교차 비교."""

import math

import numpy as np
import pytest
import talib

from app.analysis import indicators as ind

from . import reference as ref

NAN = math.nan


def approx_series(actual: np.ndarray, expected: list[float | None], tol: float = 1e-9) -> None:
    assert len(actual) == len(expected)
    for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
        if e is None:
            assert math.isnan(a), f"[{i}] 값이 없어야 하는데 {a}"
        else:
            assert a == pytest.approx(e, abs=tol), f"[{i}] {a} != {e}"


# ── 손 계산 ──


def test_sma_hand() -> None:
    approx_series(ind.sma([1, 2, 3, 4, 5], 3), [None, None, 2, 3, 4])


def test_ema_hand_seeded_with_sma() -> None:
    # alpha = 2/(3+1) = 0.5, 시드 = (2+4+6)/3 = 4 → 0.5*8+0.5*4 = 6 → 0.5*4+0.5*6 = 5
    approx_series(ind.ema([2, 4, 6, 8, 4], 3), [None, None, 4, 6, 5])


def test_bbands_hand_population_stdev() -> None:
    bands = ind.bbands([1, 2, 3, 4, 5], 5, 2)
    # 평균 3, 모분산 (4+1+0+1+4)/5 = 2 → 3 ± 2*sqrt(2)
    approx_series(bands.middle, [None] * 4 + [3])
    approx_series(bands.upper, [None] * 4 + [3 + 2 * math.sqrt(2)])
    approx_series(bands.lower, [None] * 4 + [3 - 2 * math.sqrt(2)])


def test_rsi_hand_wilder() -> None:
    # 변화 +1, -1, +1, +1 / 기간 2: 첫 평균 상승 0.5·하락 0.5 → 50,
    # 상승 (0.5+1)/2=0.75·하락 0.25 → RS 3 → 75, 상승 0.875·하락 0.125 → RS 7 → 87.5
    approx_series(ind.rsi([1, 2, 1, 2, 3], 2), [None, None, 50, 75, 87.5])


@pytest.mark.parametrize(
    ("closes", "expected_last"),
    [
        (list(range(1, 31)), 100.0),  # 상승만: 하락 평균 0 → 100
        (list(range(30, 0, -1)), 0.0),  # 하락만: 상승 평균 0 → 0
    ],
)
def test_rsi_one_direction(closes: list[float], expected_last: float) -> None:
    out = ind.rsi(closes, 14)
    assert np.isnan(out[:14]).all()
    assert (out[14:] == expected_last).all()


def test_rsi_flat_is_undefined_until_price_moves() -> None:
    """완전 횡보는 도구마다 값이 달라 null 로 둔다(phase1-chart.md). 처음 움직이면 그때부터 값이 있다"""
    closes = [10.0] * 16 + [11.0]
    out = ind.rsi(closes, 14)
    assert np.isnan(out[:16]).all()
    assert out[16] == 100.0


def test_installed_talib_flat_rsi_is_50() -> None:
    """설치한 TA-Lib(0.8.4)은 완전 횡보 RSI 를 50 으로 준다 — 위 null 처리가 필요한 이유. 버전이 바뀌어 달라지면 이 테스트로 알 수 있다"""
    assert talib.RSI(np.full(20, 10.0), timeperiod=14)[14] == 50.0


def test_macd_histogram_is_line_minus_signal_and_warmup() -> None:
    closes = [100 + math.sin(i / 3) * 5 + i * 0.1 for i in range(80)]
    m = ind.macd(closes, 12, 26, 9)
    first = 26 + 9 - 2  # TA-Lib 은 MACD 선도 시그널이 나오는 봉부터 준다
    assert np.isnan(m.macd[:first]).all()
    assert np.isnan(m.signal[:first]).all()
    assert not np.isnan(m.macd[first])
    assert not np.isnan(m.signal[first])
    np.testing.assert_allclose(m.histogram[first:], m.macd[first:] - m.signal[first:], atol=1e-12)


def test_stochastic_hand() -> None:
    # 기간 3·평활 2·%D 2. 창의 (최저, 최고) = (8,12) (9,13) (9,13) (8,13)
    # 원시 %K = 100·3/4=75, 100·1/4=25, 100·3/4=75, 100·1/5=20
    # 평활 %K = -, 50, 50, 47.5 / %D = -, -, 50, 48.75. %K 도 %D 가 나오는 5번째 봉부터 준다
    high = [10, 11, 12, 13, 12, 11]
    low = [8, 9, 10, 9, 10, 8]
    close = [9, 10, 11, 10, 12, 9]
    s = ind.stochastic(high, low, close, 3, 2, 2)
    approx_series(s.k, [None] * 4 + [50, 47.5])
    approx_series(s.d, [None] * 4 + [50, 48.75])


def test_stochastic_flat_window_is_undefined_in_every_average_it_enters() -> None:
    """5~7번째 봉만 고가=저가=종가=10 이라 7번째 봉의 창(3)만 최고=최저다.
    %K 는 그 봉이 드는 2봉, %D 는 3봉 동안 값이 없다"""
    high = [12.0, 13, 12, 13, 10, 10, 10, 12, 13, 12, 13]
    low = [8.0, 9, 8, 9, 10, 10, 10, 9, 9, 8, 9]
    close = [10.0, 11, 9, 12, 10, 10, 10, 11, 12, 9, 10]
    s = ind.stochastic(high, low, close, 3, 2, 2)
    assert np.flatnonzero(np.isnan(s.k)).tolist() == [0, 1, 2, 3, 6, 7]
    assert np.flatnonzero(np.isnan(s.d)).tolist() == [0, 1, 2, 3, 6, 7, 8]


def test_installed_talib_flat_stochastic_is_0() -> None:
    """설치한 TA-Lib(0.8.4)은 완전 횡보에 0(과매도)을 준다 — 위 null 처리가 필요한 이유"""
    flat = np.full(20, 10.0)
    k, _ = talib.STOCH(flat, flat, flat, 14, 3, 0, 3, 0)
    assert k[-1] == 0.0
    assert np.isnan(ind.stochastic(flat, flat, flat, 14, 3, 3).k).all()


def test_volume_ma_with_missing_volume() -> None:
    approx_series(ind.volume_ma([10, 20, NAN, 40, 50, 60], 2), [None, 15, None, None, 45, 55])


def test_volume_ma_equals_talib_sma_without_gaps(walk: list[float]) -> None:
    approx_series(ind.volume_ma(walk, 20), ref.sma(walk, 20), 1e-8)
    assert np.isnan(ind.volume_ma([1.0, 2.0], 5)).all()


def test_to_nullable() -> None:
    assert ind.to_nullable(np.array([NAN, 1.23456789, math.inf, -math.inf])) == [
        None,
        1.234568,
        None,
        None,
    ]


# ── 독립 구현과 교차 비교(600봉 결정적 랜덤워크) ──


@pytest.fixture(scope="module")
def walk() -> list[float]:
    rng = np.random.default_rng(20261215)
    return [float(x) for x in 100 * np.exp(np.cumsum(rng.normal(0, 0.02, 600)))]


@pytest.mark.parametrize("n", [5, 20, 60, 120])
def test_sma_matches_reference(walk: list[float], n: int) -> None:
    approx_series(ind.sma(walk, n), ref.sma(walk, n))


@pytest.mark.parametrize("n", [12, 26])
def test_ema_matches_reference(walk: list[float], n: int) -> None:
    approx_series(ind.ema(walk, n), ref.ema(walk, n))


def test_bbands_matches_reference(walk: list[float]) -> None:
    bands, (u, m, low) = ind.bbands(walk, 20, 2), ref.bbands(walk, 20, 2)
    approx_series(bands.upper, u, 1e-8)
    approx_series(bands.middle, m, 1e-8)
    approx_series(bands.lower, low, 1e-8)


def test_rsi_matches_reference(walk: list[float]) -> None:
    approx_series(ind.rsi(walk, 14), ref.rsi(walk, 14), 1e-8)


def test_macd_matches_reference_after_warmup(walk: list[float]) -> None:
    """TA-Lib MACD 는 빠른 EMA 의 시드 위치가 달라 앞부분이 독립 구현과 조금 다르다. 워밍업(250봉) 뒤에는 같다"""
    m = ind.macd(walk, 12, 26, 9)
    line, sig, hist = ref.macd(walk, 12, 26, 9)
    warm = 250
    approx_series(m.macd[warm:], line[warm:], 1e-8)
    approx_series(m.signal[warm:], sig[warm:], 1e-8)
    approx_series(m.histogram[warm:], hist[warm:], 1e-8)


@pytest.mark.parametrize("params", [(14, 3, 3), (5, 2, 4), (60, 10, 5)])
def test_stochastic_matches_reference(walk: list[float], params: tuple[int, int, int]) -> None:
    rng = np.random.default_rng(7)
    high = [c + float(x) for c, x in zip(walk, rng.uniform(0, 2, len(walk)), strict=True)]
    low = [c - float(x) for c, x in zip(walk, rng.uniform(0, 2, len(walk)), strict=True)]
    close = list(walk)
    high[300:380] = low[300:380] = close[300:380] = [close[300]] * 80  # 거래정지처럼 멈춘 구간
    s, (k, d) = ind.stochastic(high, low, close, *params), ref.stochastic(high, low, close, *params)
    approx_series(s.k, k, 1e-8)
    approx_series(s.d, d, 1e-8)


def test_empty_input_gives_empty_series() -> None:
    empty = np.array([], dtype=float)
    assert len(ind.rsi(empty, 14)) == 0
    assert len(ind.sma(empty, 5)) == len(ind.ema(empty, 5)) == len(ind.volume_ma(empty, 5)) == 0
    assert len(ind.stochastic(empty, empty, empty, 14, 3, 3).k) == 0
    assert len(ind.macd(empty, 12, 26, 9).macd) == len(ind.bbands(empty, 20, 2.0).upper) == 0
