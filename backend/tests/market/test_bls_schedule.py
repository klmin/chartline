from datetime import UTC, date, datetime, timedelta

from app.market.bls_schedule import RELEASES


def test_every_release_is_a_weekday_morning_in_new_york() -> None:
    for days in RELEASES.values():
        assert [at.month for at in days] == list(range(1, 13))
        assert all(at.weekday() < 5 for at in days)
    assert all(at.weekday() == 4 for at in RELEASES["고용"])


def test_next_cpi_in_utc_follows_summer_time() -> None:
    january, *_, july = RELEASES["CPI(소비자물가)"][:7]
    assert january.astimezone(UTC) == datetime(2027, 1, 13, 13, 30, tzinfo=UTC)
    assert july.astimezone(UTC) == datetime(2027, 7, 14, 12, 30, tzinfo=UTC)


def test_table_has_not_run_out() -> None:
    """실패하면 OMB 의 다음 해 일정을 app/market/bls_schedule.py 에 더한다"""
    soon = date.today() + timedelta(days=60)
    assert all(days[-1].date() >= soon for days in RELEASES.values()), "BLS 일정표가 곧 끝난다"
