from datetime import date

import pytest

from app.analysis.economy import difference, level, months_before, percent_change

NOVEMBER = date(2026, 11, 1)
YEAR, MONTH = percent_change(12), percent_change(1)


@pytest.mark.parametrize(
    ("months", "expected"),
    [
        (1, date(2026, 10, 1)),
        (10, date(2026, 1, 1)),
        (11, date(2025, 12, 1)),
        (24, date(2024, 11, 1)),
    ],
)
def test_months_before(months: int, expected: date) -> None:
    assert months_before(NOVEMBER, months) == expected


@pytest.mark.parametrize(
    ("before", "now", "published"),
    [
        (324.122, 336.040, 3.7),  # CPI. 뒤의 값은 기관이 발표한 2026년 11월 전년비다
        (330.425, 339.968, 2.9),  # 근원 CPI
        (128.045, 132.847, 3.8),  # PCE 물가
        (127.363, 131.710, 3.4),  # 근원 PCE 물가
    ],
)
def test_year_change_matches_published(before: float, now: float, published: float) -> None:
    assert YEAR({date(2025, 11, 1): before, NOVEMBER: now}, NOVEMBER) == published


@pytest.mark.parametrize(
    ("before", "now", "published"), [(132.773, 132.847, 0.1), (131.387, 131.710, 0.2)]
)
def test_month_change_matches_published(before: float, now: float, published: float) -> None:
    assert MONTH({date(2026, 10, 1): before, NOVEMBER: now}, NOVEMBER) == published


def test_small_fall_is_zero_without_sign() -> None:
    assert str(MONTH({date(2026, 10, 1): 100.0, NOVEMBER: 99.99}, NOVEMBER)) == "0.0"


def test_missing_period_is_not_replaced_by_a_neighbor() -> None:
    """셧다운으로 빠진 달이 있으면 그 옆 달과 견주지 않는다"""
    series = {date(2025, 9, 1): 324.8, date(2026, 9, 1): 336.94, NOVEMBER: 336.04}
    assert YEAR(series, NOVEMBER) is None
    assert MONTH(series, NOVEMBER) is None
    assert difference(series, NOVEMBER) is None
    assert level(series, date(2026, 10, 1)) is None
    assert YEAR(series, date(2026, 10, 1)) is None


def test_difference_and_level() -> None:
    jobs = {date(2026, 10, 1): 159215.0, NOVEMBER: 159209.0}
    assert difference(jobs, NOVEMBER) == -6
    assert level(jobs, NOVEMBER) == 159209
