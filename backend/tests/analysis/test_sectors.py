import math
import random
from datetime import date, timedelta

import pytest

from app.analysis.sectors import strength
from tests.analysis import reference

START = date(2026, 1, 1)


def history(closes: list[float]) -> dict[date, float]:
    return {START + timedelta(days=n): close for n, close in enumerate(closes)}


def test_hand_calculated() -> None:
    """20일 전 100 → 110 은 +10%, SPY 200 → 210 은 +5%. 차이는 5%p. 50일 평균은 (49 * 100 + 110) / 50 = 100.2"""
    close, base = history([100.0] * 60 + [110.0]), history([200.0] * 60 + [210.0])
    result = strength(close, base, START + timedelta(days=60))
    assert (result.relative_20, result.relative_60) == (pytest.approx(0.05), pytest.approx(0.05))
    assert result.from_average == pytest.approx(110 / 100.2 - 1)
    assert result.rsi == 100  # 내린 날이 없다


def test_absent_bar_does_not_move_start_day() -> None:
    """야후는 가운데 봉을 빠뜨릴 때가 있다(2026-12 의 XLB). 봉이 아니라 거래일로 20일을 센다"""
    last = START + timedelta(days=29)
    base = history([float(100 + n) for n in range(30)])
    full = history([float(200 + n * n) for n in range(30)])
    expected = 1041 / 281 - 129 / 109  # 20거래일 전은 9번째: 200 + 81, 100 + 9
    for absent in (20, 28):
        close = {day: price for day, price in full.items() if day != START + timedelta(days=absent)}
        assert strength(close, base, last).relative_20 == pytest.approx(expected)
        assert strength(full, close, last).relative_20 == pytest.approx(
            full[last] / 281 - 1041 / 281
        )


def test_start_day_without_bar_moves_both_to_earlier_day() -> None:
    last = START + timedelta(days=29)
    base = history([float(100 + n) for n in range(30)])
    close = dict(base)
    del close[START + timedelta(days=9)]
    result = strength(close, base, last)
    assert result.relative_20 == pytest.approx(0)
    assert math.isnan(result.relative_60)
    assert math.isnan(result.from_average)


def test_matches_naive_calculation_and_ignores_later_bars() -> None:
    rng = random.Random(2)
    x = [100 * math.exp(rng.gauss(0, 0.1)) for _ in range(300)]
    y = [100 * math.exp(rng.gauss(0, 0.1)) for _ in range(300)]
    result = strength(history(x), history(y), START + timedelta(days=279))
    a, b = x[:280], y[:280]
    assert result.relative_20 == pytest.approx(a[-1] / a[-21] - b[-1] / b[-21])
    assert result.relative_60 == pytest.approx(a[-1] / a[-61] - b[-1] / b[-61])
    assert result.rsi == pytest.approx(reference.rsi(a, 14)[-1])
    assert result.from_average == pytest.approx(a[-1] / (sum(a[-50:]) / 50) - 1)
