import math

import pytest

from app.analysis.correlation import MIN_RETURNS, return_correlation


def prices(returns: list[float]) -> dict[int, float]:
    out = {0: 100.0}
    for i, r in enumerate(returns, 1):
        out[i] = out[i - 1] * (1 + r)
    return out


WAVE = [0.03 * math.sin(i) for i in range(30)]


def test_same_and_opposite() -> None:
    same = return_correlation(prices(WAVE), prices([2 * r for r in WAVE]))
    assert (same.value, same.count) == (pytest.approx(1), 30)
    assert return_correlation(prices(WAVE), prices([-r for r in WAVE])).value == pytest.approx(-1)


def test_equals_definition() -> None:
    other = [0.02 * math.cos(1.7 * i) + 0.3 * r for i, r in enumerate(WAVE)]
    mx, my = sum(WAVE) / 30, sum(other) / 30
    cov = sum((x - mx) * (y - my) for x, y in zip(WAVE, other, strict=True))
    norm = math.sqrt(sum((x - mx) ** 2 for x in WAVE) * sum((y - my) ** 2 for y in other))
    assert return_correlation(prices(WAVE), prices(other)).value == pytest.approx(cov / norm)


def test_returns_over_a_gap_are_not_used() -> None:
    """한쪽이 쉰 동안 함께 크게 올라도 그 등락을 한 주의 값으로 넣지 않는다"""
    a, b = prices(WAVE), prices([-r for r in WAVE])
    for series in (a, b):
        for week in range(15, 31):
            series[week] *= 3
    del b[14]
    result = return_correlation(a, b)
    assert (result.value, result.count) == (pytest.approx(-1), 28)


def test_no_value() -> None:
    short = prices(WAVE[: MIN_RETURNS - 1])
    assert return_correlation(short, short).value is None
    assert return_correlation(prices(WAVE), prices([0.0] * 30)).value is None  # 거래정지
    negative = prices(WAVE) | {5: -37.0}
    assert return_correlation(negative, prices(WAVE)).count == 28  # 앞뒤 두 수익률을 뺀다
