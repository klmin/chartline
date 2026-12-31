import math
import random

import numpy as np
import pytest

from app.analysis.strength import strength
from tests.analysis import reference


def test_hand_calculated() -> None:
    """20일 전 100 → 110 은 +10%, SPY 200 → 210 은 +5%. 차이는 5%p. 50일 평균은 (49 * 100 + 110) / 50 = 100.2"""
    result = strength(np.array([100.0] * 60 + [110]), np.array([200.0] * 60 + [210]))
    assert (result.return_20, result.return_60) == (pytest.approx(0.05), pytest.approx(0.05))
    assert result.from_average == pytest.approx(110 / 100.2 - 1)
    assert result.rsi == 100  # 내린 날이 없다


def test_short_history_is_nan() -> None:
    result = strength(np.arange(1.0, 22), np.arange(1.0, 22))
    assert result.return_20 == 0  # 21봉이 꼭 맞는 하한이다
    assert math.isnan(result.return_60)
    assert math.isnan(result.from_average)
    assert math.isnan(strength(np.arange(1.0, 21), np.arange(1.0, 21)).return_20)


def test_matches_naive_calculation() -> None:
    rng = random.Random(2)
    a = [100 * math.exp(rng.gauss(0, 0.1)) for _ in range(300)]
    b = [100 * math.exp(rng.gauss(0, 0.1)) for _ in range(300)]
    result = strength(np.array(a), np.array(b))
    assert result.return_20 == pytest.approx(a[-1] / a[-21] - b[-1] / b[-21])
    assert result.return_60 == pytest.approx(a[-1] / a[-61] - b[-1] / b[-61])
    assert result.rsi == pytest.approx(reference.rsi(a, 14)[-1])
    assert result.from_average == pytest.approx(a[-1] / (sum(a[-50:]) / 50) - 1)


def test_without_base_is_plain_return() -> None:
    result = strength(np.array([100.0] * 60 + [110]))
    assert (result.return_20, result.return_60) == (pytest.approx(0.1), pytest.approx(0.1))
    assert result.from_average == pytest.approx(110 / 100.2 - 1)
