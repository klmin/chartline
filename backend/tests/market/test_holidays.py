from datetime import date, timedelta
from itertools import groupby

from app.market.holidays import HOLIDAYS, Country


def _days(country: Country) -> list[date]:
    return [item.day for item in HOLIDAYS if item.country == country and not item.early_close]


def test_every_holiday_is_a_distinct_weekday() -> None:
    assert all(item.day.weekday() < 5 for item in HOLIDAYS)
    assert len({(item.day, item.country) for item in HOLIDAYS}) == len(HOLIDAYS)


def test_korea_closes_on_the_last_weekday_of_the_year() -> None:
    for year, days in groupby(_days("KR"), key=lambda day: day.year):
        last = date(year, 12, 31)
        while last.weekday() > 4:
            last -= timedelta(days=1)
        assert max(days) == last


def test_new_york_closes_ten_days_in_2027() -> None:
    days = [day for day in _days("US") if day.year == 2027]
    assert len(days) == 10
    assert date(2027, 11, 25) in days  # 추수감사절은 11월의 넷째 목요일


def test_table_has_not_run_out() -> None:
    """실패하면 두 나라의 다음 해 휴장일을 app/market/holidays.py 에 더한다"""
    years = [max(_days("KR")).year, max(_days("US")).year]
    assert years[0] == years[1]
    assert date(years[0], 12, 31) >= date.today() + timedelta(days=45), "휴장일 표가 곧 끝난다"
