from calendar import monthrange
from datetime import date
from fractions import Fraction

import pytest

from app.analysis import fed_outlook
from app.market.fomc import MEETINGS


def month_average(year: int, month: int, decided_on: int, before: str, after: str) -> Fraction:
    """기준 구현: 날마다의 금리를 늘어놓고 평균한다. 새 금리는 결정한 다음 날부터다"""
    days = range(1, monthrange(year, month)[1] + 1)
    daily = [Fraction(before) if day <= decided_on else Fraction(after) for day in days]
    return sum(daily, Fraction(0)) / len(daily)


def test_hand_calculation_for_january_2027() -> None:
    """2026-12-31 의 1월물 95.835, 2월물 95.64.
    1월 평균 4.165, 회의 뒤 4.36 이 나흘(28~31일) → (4.165*31 - 4.36*4) / 27 = 111.675 / 27 = 4.13611"""
    january, february = map(fed_outlook.implied_rate, (95.835, 95.64))
    move = fed_outlook.move_from_after(january, february, day=27, days=31)

    assert move.before == pytest.approx(111.675 / 27)
    assert move.after == pytest.approx(4.36)
    assert move.change_bp == pytest.approx(22.3889, abs=1e-4)
    assert fed_outlook.probabilities(move.change_bp) == {0: 0.1, 25: 0.9}


def test_hand_calculation_when_only_the_rate_before_is_known() -> None:
    """3월 17일 회의, 3월 평균 4.45, 회의 전 4.36 → (4.45*31 - 4.36*17) / 14 = 63.83 / 14 = 4.55929"""
    move = fed_outlook.move_from_before(4.45, 4.36, day=17, days=31)
    assert move.after == pytest.approx(63.83 / 14)
    assert move.change_bp == pytest.approx(19.9286, abs=1e-4)


@pytest.mark.parametrize("day", [m.end for m in MEETINGS if m.decides], ids=str)
@pytest.mark.parametrize(
    ("before", "after"), [("4.14", "4.39"), ("4.14", "3.64"), ("4.14", "4.14")]
)
def test_both_ways_recover_daily_rates(day: date, before: str, after: str) -> None:
    average = float(month_average(day.year, day.month, day.day, before, after))
    days = monthrange(day.year, day.month)[1]

    known_after = fed_outlook.move_from_after(average, float(after), day.day, days)
    known_before = fed_outlook.move_from_before(average, float(before), day.day, days)
    for move in (known_after, known_before):
        assert (move.before, move.after) == pytest.approx((float(before), float(after)))


@pytest.mark.parametrize(
    ("change_bp", "expected"),
    [
        (0.0, {0: 1.0}),
        (25.0, {25: 1.0}),
        (-1e-9, {0: 1.0}),  # 부동소수 오차로 인하 쪽에 걸리지 않는다
        (0.6, {0: 1.0}),  # 2.4% → 0%
        (0.7, {0: 0.95, 25: 0.05}),
        (12.5, {0: 0.5, 25: 0.5}),
        (35.0, {25: 0.6, 50: 0.4}),
        (-10.0, {-25: 0.4, 0: 0.6}),
        (-30.0, {-50: 0.2, -25: 0.8}),
    ],
)
def test_probabilities(change_bp: float, expected: dict[int, float]) -> None:
    assert fed_outlook.probabilities(change_bp) == pytest.approx(expected)


@pytest.mark.parametrize("change_bp", [x / 7 for x in range(-520, 521, 13)])
def test_probabilities_average_back_to_the_change(change_bp: float) -> None:
    shares = fed_outlook.probabilities(change_bp)
    assert sum(shares.values()) == pytest.approx(1)
    average = sum(change * share for change, share in shares.items())
    assert average == pytest.approx(change_bp, abs=25 * 0.025 + 1e-9)  # 반올림한 만큼만 다르다
