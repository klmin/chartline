from datetime import date

import pytest

from app.analysis.periods import annualized, months_before, return_since


@pytest.mark.parametrize(
    ("day", "months", "want"),
    [
        (date(2026, 12, 28), 1, date(2026, 11, 28)),
        (date(2026, 3, 31), 1, date(2026, 2, 28)),
        (date(2026, 1, 15), 1, date(2025, 12, 15)),
        (date(2026, 12, 31), 12, date(2025, 12, 31)),
        (date(2024, 2, 29), 12, date(2023, 2, 28)),
        (date(2026, 6, 30), 120, date(2016, 6, 30)),
    ],
)
def test_months_before(day: date, months: int, want: date) -> None:
    assert months_before(day, months) == want


DAYS = [date(2026, 1, d) for d in (2, 5, 6, 9)]


def test_return_since_uses_last_close_up_to_start() -> None:
    result = return_since(DAYS, [100, 120, 90, 110], date(2026, 1, 4))  # 일요일
    assert result is not None
    assert result.base == date(2026, 1, 2)
    assert result.total == pytest.approx(0.1)
    assert result.max_drawdown == pytest.approx(0.25)  # 120 → 90
    later = return_since(DAYS, [100, 120, 90, 110], date(2026, 1, 6))
    assert later is not None
    assert (later.base, later.max_drawdown) == (date(2026, 1, 6), 0)


def test_no_value() -> None:
    assert return_since(DAYS, [100, 120, 90, 110], date(2026, 1, 1)) is None  # 봉이 없다
    assert return_since(DAYS, [100, -37, 90, 110], date(2026, 1, 4)) is None
    # 0 이하의 종가가 기간 앞이면 괜찮다
    assert return_since(DAYS, [-37, 120, 90, 110], date(2026, 1, 5)) is not None
    assert return_since([], [], date(2026, 1, 1)) is None


def test_close_before_long_halt_is_not_a_base() -> None:
    days = [date(2026, 1, 2), date(2026, 3, 2)]
    assert return_since(days, [100, 50], date(2026, 1, 16)) is not None  # 14일
    assert return_since(days, [100, 50], date(2026, 1, 17)) is None


def test_annualized() -> None:
    assert annualized(0.21, 2) == pytest.approx(0.1)
    assert annualized(-0.19, 2) == pytest.approx(-0.1)
