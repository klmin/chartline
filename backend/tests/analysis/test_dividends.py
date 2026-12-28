from datetime import date

import pytest

from app.analysis.dividends import YearSum, by_year, trailing_sum

PAID = [
    (date(2023, 12, 27), 100.0),
    (date(2025, 6, 27), 50.0),
    (date(2025, 12, 29), 70.0),
    (date(2026, 6, 29), 60.0),
]


def test_by_year_keeps_years_without_dividends() -> None:
    assert by_year(PAID) == [
        YearSum(2026, 60.0, 1),
        YearSum(2025, 120.0, 2),
        YearSum(2024, 0, 0),
        YearSum(2023, 100.0, 1),
    ]
    assert by_year([]) == []


@pytest.mark.parametrize(
    ("last", "want"),
    [
        (date(2026, 12, 28), 130),  # 2025-12-29 부터
        (date(2026, 12, 29), 60),  # 꼭 1년 전은 빠진다
        (date(2026, 6, 28), 70),  # 앞으로의 배당은 세지 않는다
        (date(2025, 6, 26), 0),
    ],
)
def test_trailing_sum(last: date, want: float) -> None:
    assert trailing_sum(PAID, last) == want
