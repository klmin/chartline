import pytest

from app.analysis.financials import growth, ratios, trailing


def test_trailing_year_swaps_last_years_part_for_this_years() -> None:
    assert trailing(100, 90, 70) == 120
    assert trailing(100, 90, None) is None


@pytest.mark.parametrize(
    ("now", "before", "expected"),
    [(120, 100, 0.2), (-50, 100, -1.5), (50, -100, None), (50, 0, None), (None, 100, None)],
)
def test_growth(now: float | None, before: float | None, expected: float | None) -> None:
    assert growth(now, before) == (None if expected is None else pytest.approx(expected))


def test_ratios() -> None:
    found = ratios(cap=1000, net=100, equity=500, total_equity=600, liabilities=300)
    assert (found.per, found.pbr, found.roe, found.debt) == (10, 2, 0.2, 0.5)


def test_loss_has_no_per_but_a_negative_roe() -> None:
    found = ratios(cap=1000, net=-100, equity=500, total_equity=500, liabilities=None)
    assert (found.per, found.pbr, found.roe, found.debt) == (None, 2, -0.2, None)


def test_wiped_out_equity_has_only_per() -> None:
    found = ratios(cap=1000, net=100, equity=-5, total_equity=-5, liabilities=300)
    assert (found.per, found.pbr, found.roe, found.debt) == (10, None, None, None)
