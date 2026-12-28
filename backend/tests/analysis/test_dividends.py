from datetime import date, timedelta

import pytest

from app.analysis.dividends import YearSum, by_year, trailing_year

PAID = [
    (date(2023, 12, 27), 100.0),
    (date(2025, 6, 27), 50.0),
    (date(2025, 12, 29), 70.0),
    (date(2026, 6, 29), 60.0),
]


def test_by_year_keeps_years_without_dividends() -> None:
    assert by_year(PAID, date(2026, 12, 28)) == [
        YearSum(2026, 60.0, 1),
        YearSum(2025, 120.0, 2),
        YearSum(2024, 0, 0),
        YearSum(2023, 100.0, 1),
    ]
    assert by_year([], date(2026, 12, 28)) == []


def test_by_year_shows_that_dividends_stopped() -> None:
    assert [(y.year, y.count) for y in by_year(PAID[:1], date(2025, 1, 2))] == [
        (2025, 0),
        (2024, 0),
        (2023, 1),
    ]


@pytest.mark.parametrize(
    ("last", "want"),
    [
        (date(2026, 12, 14), [70, 60]),
        (date(2026, 12, 29), [60]),  # 꼭 1년 전은 빠진다
        (date(2026, 6, 28), [70]),  # 앞으로의 배당은 세지 않는다
        (date(2025, 6, 26), []),
    ],
)
def test_trailing_year(last: date, want: list[float]) -> None:
    assert [amount for _, amount in trailing_year(PAID, last)] == want


@pytest.mark.parametrize(
    ("days", "last", "count"),
    [
        # 해마다 한 번(0700.HK): 올해 배당락일이 닷새 이르다
        ([date(2025, 5, 20), date(2026, 5, 15)], date(2026, 5, 15), 1),
        # 분기마다(BATS.L): 며칠 뒤면 다섯 번째가 저절로 빠진다
        (
            [
                date(2025, 12, 29),
                date(2026, 3, 26),
                date(2026, 6, 25),
                date(2026, 10, 1),
                date(2026, 12, 24),
            ],
            date(2026, 12, 24),
            4,
        ),
        # 올해 것이 아직 나오지 않았으면 작년 것을 둔다
        ([date(2025, 12, 29), date(2026, 6, 25)], date(2026, 12, 24), 2),
        # 윤일
        ([date(2024, 2, 29), date(2025, 2, 27)], date(2025, 2, 27), 1),
    ],
)
def test_same_dividend_of_two_years_is_counted_once(
    days: list[date], last: date, count: int
) -> None:
    assert len(trailing_year([(day, 1.0) for day in days], last)) == count


def test_special_dividend_near_the_anniversary_is_not_a_repeat() -> None:
    paid = [(date(2025, 1, 10), 100.0), (date(2025, 7, 10), 100.0), (date(2026, 1, 5), 5.0)]
    assert trailing_year(paid, date(2026, 1, 5)) == paid
    # 정기배당이 뒤따라 나오면 작년 것만 빠진다
    regular = (date(2026, 1, 8), 110.0)
    assert trailing_year([*paid, regular], date(2026, 1, 8)) == [*paid[1:], regular]


@pytest.mark.parametrize(("every", "low", "high"), [(7, 52, 53), (30, 12, 13), (91, 4, 5)])
def test_regular_dividends_keep_their_count(every: int, low: int, high: int) -> None:
    days = [date(2024, 1, 3) + timedelta(days=every * i) for i in range(800 // every)]
    counts = {
        len(trailing_year([(day, 1.0) for day in days], date(2025, 6, 1) + timedelta(days=i)))
        for i in range(200)
    }
    assert counts <= {low - 1, low, high - 1}
