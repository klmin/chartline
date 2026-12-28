import pytest

from app.analysis.monthly import MonthStats, month_return, month_stats, year_return


def test_returns_by_hand() -> None:
    closes = {(2025, 11): 100.0, (2025, 12): 110.0, (2026, 1): 99.0, (2026, 2): 121.0}
    assert month_return(closes, (2025, 11)) is None  # 앞 달이 없다
    assert month_return(closes, (2025, 12)) == pytest.approx(0.1)
    assert month_return(closes, (2026, 1)) == pytest.approx(-0.1)  # 해를 넘는다
    assert year_return(closes, 2026) == pytest.approx(0.1)  # 121 / 110
    assert year_return(closes, 2025) is None  # 상장한 해
    assert year_return(closes, 2024) is None


def test_gap_or_non_positive_close_has_no_return() -> None:
    closes = {(2026, 1): 100.0, (2026, 3): 120.0, (2026, 4): -5.0, (2026, 5): 10.0}
    # 3월을 1월과 견주지 않고, 0 이하와는 비율을 내지 않는다
    assert [month_return(closes, (2026, m)) for m in (2, 3, 4, 5)] == [None] * 4


def test_months_multiply_to_year() -> None:
    closes = {(2025, 12): 70.0} | {(2026, m): 70.0 + (m * 7) % 5 for m in range(1, 13)}
    product = 1.0
    for m in range(1, 13):
        value = month_return(closes, (2026, m))
        assert value is not None
        product *= 1 + value
    assert year_return(closes, 2026) == pytest.approx(product - 1)


def test_stats() -> None:
    returns = {(2024, 1): 0.1, (2025, 1): -0.02, (2026, 1): 0.0, (2026, 2): 0.5}
    stats = month_stats(returns, 1)
    assert (stats.count, stats.mean, stats.up_ratio) == (
        3,
        pytest.approx(0.08 / 3),
        pytest.approx(1 / 3),  # 그대로인 달은 오른 것이 아니다
    )
    assert month_stats(returns, 3) == MonthStats(0, None, None)
