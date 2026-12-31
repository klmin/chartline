"""연준의 정례 회의(FOMC) 일정(ADR 0040). 1년에 한 번 나오고 페이지가 읽기 쉬운 모양이 아니라 표로 둔다.

출처: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm (퍼블릭 도메인).
고칠 때는 날짜와 CHECKED_ON 을 함께 바꾸고 `pytest -m live tests/market/test_fomc.py` 로 페이지와 견준다."""

from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
CHECKED_ON = date(2026, 12, 31)  # 이날 뒤에 연준이 새 일정을 내면 화면에 알린다


@dataclass(frozen=True)
class Meeting:
    """날짜는 미국 동부 날짜. decides 가 거짓이면 금리를 정하지 않는 회의다"""

    start: date
    end: date
    decides: bool = True

    @property
    def ends_at(self) -> datetime:
        """결정은 마지막 날 오후 2시에 발표하고 다음 날부터 적용한다"""
        return datetime.combine(self.end, time(14), NEW_YORK)


def _meeting(year: int, month: int, day: int, *, decides: bool = True) -> Meeting:
    return Meeting(date(year, month, day), date(year, month, day + 1), decides)


MEETINGS = (
    _meeting(2026, 12, 8),
    _meeting(2027, 1, 26),
    _meeting(2027, 3, 16),
    _meeting(2027, 4, 27),
    _meeting(2027, 6, 8),
    _meeting(2027, 7, 27),
    _meeting(2027, 9, 14),
    # 통화정책 전략만 논의한다(2026-11-12 보도자료)
    _meeting(2027, 10, 26, decides=False),
    _meeting(2027, 11, 16),
    _meeting(2028, 1, 25),
)
