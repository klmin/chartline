"""미국 노동통계국(BLS)의 지표 발표 일정(ADR 0043). BLS 의 일정 페이지는 프로그램의 요청을 막아 표로 둔다.

날짜: 미국 예산관리국(OMB)이 낸 2027년 주요 경제지표 발표 일정
https://www.whitehouse.gov/wp-content/uploads/2026/10/FY2027-PFEI.pdf (해마다 9월 말쯤 다음 해 것이 나온다)
시각: 동부 오전 8시 30분. 뉴욕 연준의 지표 달력으로 확인했다
https://www.newyorkfed.org/research/calendars/nationalecon_cal
고칠 때는 날짜와 CHECKED_ON 을 함께 바꾼다."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
CHECKED_ON = date(2026, 12, 31)


def _monthly(year: int, *days: int) -> list[datetime]:
    """1월부터 달마다 하루씩"""
    return [
        datetime.combine(date(year, month, day), time(8, 30), NEW_YORK)
        for month, day in enumerate(days, start=1)
    ]


# 화면의 이름 → 발표 시각. 앞 달의 값이 나온다
RELEASES = {
    "고용": _monthly(2027, 8, 5, 5, 2, 7, 4, 2, 6, 3, 8, 5, 3),
    "CPI(소비자물가)": _monthly(2027, 13, 11, 10, 13, 12, 10, 14, 11, 14, 14, 10, 10),
    "PPI(생산자물가)": _monthly(2027, 14, 12, 12, 14, 13, 11, 15, 10, 10, 15, 12, 15),
}
