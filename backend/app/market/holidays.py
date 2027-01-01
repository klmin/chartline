"""한국과 미국 주식시장이 쉬는 평일(ADR 0057). 날짜는 현지 기준이다.

미국: https://www.nyse.com/trade/hours-calendars
한국: 공휴일(https://astro.kasi.re.kr/kor/life/post/calendarData)과 12월의 마지막 평일. 임시공휴일이 생기면 더한다.
다음 해를 더할 때는 두 나라를 함께 더한다."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

type Country = Literal["KR", "US"]


@dataclass(frozen=True)
class Holiday:
    day: date
    country: Country
    name: str
    early_close: bool = False  # 쉬지 않고 일찍 닫는다


def _year(
    year: int, country: Country, *days: tuple[int, int, str], early_close: bool = False
) -> tuple[Holiday, ...]:
    return tuple(
        Holiday(date(year, month, day), country, name, early_close) for month, day, name in days
    )


HOLIDAYS = (
    *_year(
        2027,
        "KR",
        (1, 1, "새해 첫날"),
        (2, 8, "설 연휴"),
        (2, 9, "설 대체공휴일"),
        (3, 1, "삼일절"),
        (5, 3, "노동절 대체공휴일"),
        (5, 5, "어린이날"),
        (5, 13, "부처님 오신 날"),
        (7, 19, "제헌절 대체공휴일"),
        (8, 16, "광복절 대체공휴일"),
        (9, 14, "추석 연휴"),
        (9, 15, "추석"),
        (9, 16, "추석 연휴"),
        (10, 4, "개천절 대체공휴일"),
        (10, 11, "한글날 대체공휴일"),
        (12, 27, "성탄절 대체공휴일"),
        (12, 31, "연말 휴장"),
    ),
    *_year(
        2027,
        "US",
        (1, 1, "새해 첫날"),
        (1, 18, "마틴 루서 킹의 날"),
        (2, 15, "대통령의 날"),
        (3, 26, "성금요일"),
        (5, 31, "메모리얼 데이"),
        (6, 18, "준틴스 대체 휴일"),
        (7, 5, "독립기념일 대체 휴일"),
        (9, 6, "노동절"),
        (11, 25, "추수감사절"),
        (12, 24, "성탄절 대체 휴일"),
    ),
    *_year(2027, "US", (11, 26, "추수감사절 다음 날"), early_close=True),
)

_CLOSED = {(holiday.country, holiday.day) for holiday in HOLIDAYS if not holiday.early_close}


def holiday_country(code: str) -> Country | None:
    """쉬는 날을 아는 시장. 모르면 None"""
    _, dot, suffix = code.upper().partition(".")
    if not dot:
        return "US"  # 점이 없으면 미국이다. 런던(.L)처럼 모르는 점은 미국으로 보지 않는다
    return "KR" if suffix in ("KS", "KQ") else None


def previous_trading_day(code: str, day: date) -> date:
    """day 앞의 마지막 거래일. 휴장일을 모르는 나라는 주말만 건너뛴다"""
    country = holiday_country(code)
    before = day - timedelta(days=1)
    while before.weekday() >= 5 or (country, before) in _CLOSED:
        before -= timedelta(days=1)
    return before
