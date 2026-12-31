import math
import statistics
from itertools import pairwise

import numpy as np
import pytest

from app.analysis import sentiment


def test_percentile_score_is_rank_within_past_window() -> None:
    values = np.array([3.0, 1.0, 2.0, 2.0, 5.0])
    scores = sentiment.percentile_score(values, window=3)
    assert np.isnan(scores[:2]).all()
    # [3,1,2] 에서 2 는 둘째, [1,2,2] 에서 2 는 공동 2.5등, [2,2,5] 에서 5 는 셋째
    assert scores[2:] == pytest.approx([2 / 3 * 10, 2.5 / 3 * 10, 10])


def test_distance_and_excess_return() -> None:
    assert sentiment.distance(np.array([10.0, 20.0, 30.0]), 3)[2] == pytest.approx(0.5)
    excess = sentiment.excess_return(np.array([10.0, 11, 15]), np.array([100.0, 100, 120]), 2)
    assert np.isnan(excess[:2]).all()
    assert excess[2] == pytest.approx(0.5 - 0.2)


def closes(
    bars: int = sentiment.MIN_BARS,
    seed: int = 1,
    symbols: tuple[str, ...] = sentiment.SYMBOLS,
) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    return {code: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, bars))) for code in symbols}


def test_total_matches_naive_calculation() -> None:
    c = closes()

    def score(value: list[float]) -> float:
        last, year = value[-1], value[-252:]
        below, same = sum(v < last for v in year), sum(v == last for v in year)
        return (below + (same + 1) / 2) / 252 * 10

    def gap(code: str, n: int) -> list[float]:
        x = c[code]
        return [float(x[i] / x[i - n + 1 : i + 1].mean() - 1) for i in range(n - 1, len(x))]

    def excess(code: str, base: str, n: int) -> list[float]:
        x, y = c[code], c[base]
        return [float(x[i] / x[i - n] - y[i] / y[i - n]) for i in range(n, len(x))]

    expected = [
        score(gap("^GSPC", 125)),
        score([-v for v in gap("^VIX", 50)]),
        score(excess("HYG", "IEF", 20)),
        score(excess("EEM", "SPY", 60)),
        score(excess("RSP", "SPY", 60)),
    ]
    parts = sentiment.factors(c)
    assert [part.score[-1] for part in parts] == pytest.approx(expected)
    total = sentiment.total_score(parts)
    assert total[-1] == pytest.approx(sum(expected) / 5)
    assert np.isnan(total[-2])  # MIN_BARS 가 꼭 맞는 하한이다


def test_korea_matches_naive_calculation() -> None:
    c = closes(symbols=sentiment.KOREA_SYMBOLS)

    def rank(value: list[float]) -> float:
        last, year = value[-1], value[-252:]
        return (sum(v < last for v in year) + (sum(v == last for v in year) + 1) / 2) / 252 * 10

    def gap(x: list[float], n: int) -> list[float]:
        return [x[i] / (sum(x[i - n + 1 : i + 1]) / n) - 1 for i in range(n - 1, len(x))]

    def of(code: str) -> list[float]:
        return [float(v) for v in c[code]]

    kospi, etf, bond = of("^KS11"), of("069500.KS"), of("114260.KS")
    moves = [math.log(b / a) for a, b in pairwise(kospi)]
    swings = [statistics.stdev(moves[i - 19 : i + 1]) for i in range(19, len(moves))]
    expected = [
        rank(gap(kospi, 125)),
        rank(gap(of("^KQ11"), 125)),
        rank([-v for v in gap(swings, 50)]),
        rank([-v for v in gap(of("KRW=X"), 50)]),
        rank([etf[i] / etf[i - 20] - bond[i] / bond[i - 20] for i in range(20, len(etf))]),
    ]
    parts = sentiment.korea_factors(c)
    assert [part.score[-1] for part in parts] == pytest.approx(expected)
    assert np.isnan(sentiment.total_score(parts)[-2])


@pytest.mark.parametrize("gauge", [sentiment.US, sentiment.KOREA])
def test_later_bars_do_not_change_earlier_scores(gauge: sentiment.Gauge) -> None:
    longer = closes(sentiment.MIN_BARS + 30, symbols=gauge.symbols)
    shorter = {code: values[:-20] for code, values in longer.items()}
    before = sentiment.total_score(gauge.factors(shorter))
    after = sentiment.total_score(gauge.factors(longer))[:-20]
    np.testing.assert_allclose(before, after)
