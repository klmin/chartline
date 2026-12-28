from datetime import date

import pytest

from app.analysis.periods import annualized, monthly_buy_return, months_before, return_since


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


def test_monthly_buy_return() -> None:
    days = [date(2025, 12, 9), date(2026, 1, 7), date(2026, 2, 10), date(2026, 3, 10)]
    closes = [50.0, 100.0, 200.0, 100.0]
    # 12월 10일(9일 종가 50), 1월 10일(7일 종가 100), 2월 10일(200)에 같은 금액: 2배, 1배, 0.5배
    assert monthly_buy_return(days, closes, 3) == pytest.approx(3.5 / 3 - 1)
    assert monthly_buy_return(days, closes, 4) is None  # 첫 달에 봉이 없다
    assert monthly_buy_return(days, [50.0, -1.0, 200.0, 100.0], 3) is None
    assert monthly_buy_return(days, [50.0, 100.0, 200.0, 0.0], 3) is None
    halted = [days[0], *days[2:]]
    assert monthly_buy_return(halted, [50.0, 200.0, 100.0], 3) is None  # 1월에 살 수 없었다
    assert monthly_buy_return([], [], 12) is None


def test_annualized() -> None:
    assert annualized(0.21, 2) == pytest.approx(0.1)
    assert annualized(-0.19, 2) == pytest.approx(-0.1)
