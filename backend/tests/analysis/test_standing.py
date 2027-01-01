from datetime import date, timedelta

import pytest

from app.analysis.standing import standing

TODAY = date(2026, 12, 31)


def days(*closes: float, last: date = TODAY) -> dict[date, float]:
    return {last - timedelta(days=i): close for i, close in enumerate(reversed(closes))}


def test_distances_from_averages_and_the_high() -> None:
    found = standing(days(*[100.0] * 400, 200.0, *[100.0] * 58, 110.0), TODAY)
    assert found is not None
    assert found.as_of == TODAY
    assert found.from_ma20 == pytest.approx(110 / (2010 / 20) - 1)
    assert found.from_ma60 == pytest.approx(110 / (6110 / 60) - 1)
    assert found.from_high == pytest.approx(-0.45)


def test_high_older_than_a_year_is_forgotten() -> None:
    found = standing(days(900.0, *[100.0] * 364), TODAY)
    assert found is not None
    assert found.from_high == 0


def test_rsi_of_only_rises_and_of_no_change() -> None:
    rising = standing(days(*(100.0 + i for i in range(15))), TODAY)
    flat = standing(days(*[100.0] * 30), TODAY)
    assert rising is not None
    assert flat is not None
    assert (rising.rsi, flat.rsi) == (100, None)


def test_young_stock_has_what_it_can() -> None:
    found = standing(days(*[100.0] * 14), TODAY)
    assert found is not None
    assert (found.rsi, found.from_ma20, found.from_ma60, found.from_high) == (None,) * 4


def test_nothing_to_say_without_recent_trades() -> None:
    assert standing({}, TODAY) is None
    assert standing(days(1.0, 2.0, last=TODAY - timedelta(days=15)), TODAY) is None
    assert standing(days(1.0, 2.0, last=TODAY - timedelta(days=14)), TODAY) is not None


def test_halted_stock_has_an_old_price_on_a_recent_day() -> None:
    """야후가 2027-01-01 에 019490.KS 에 준 모양: 2025-11-21 에 멈췄는데 마지막 거래일의 봉이 있다"""
    halted = days(*[100.0] * 300, last=date(2025, 11, 21)) | {date(2026, 12, 30): 100.0}
    assert standing(halted, TODAY) is None


def test_only_days_after_a_halt_count() -> None:
    resumed = days(*[500.0] * 300, last=date(2026, 11, 1)) | days(*[100.0] * 30)
    found = standing(resumed, TODAY)
    assert found is not None
    assert (found.from_ma20, found.from_ma60, found.from_high) == (0, None, None)


def test_a_day_short_of_a_year_has_no_high() -> None:
    full, short = (standing(days(*[100.0] * n), TODAY) for n in (365, 364))
    assert full is not None
    assert short is not None
    assert (full.from_high, short.from_high) == (0, None)
