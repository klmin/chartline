import re
from datetime import UTC, date, datetime

import httpx2
import pytest

from app.market.fomc import MEETINGS


def test_table_is_ordered_and_meets_tuesday_to_wednesday() -> None:
    assert list(MEETINGS) == sorted(MEETINGS, key=lambda m: m.start)
    assert all((m.start.weekday(), m.end.weekday()) == (1, 2) for m in MEETINGS)
    assert [m.end for m in MEETINGS if not m.decides] == [date(2027, 10, 27)]


def test_decision_time_follows_new_york_summer_time() -> None:
    times = {m.end: m.ends_at.astimezone(UTC).hour for m in MEETINGS}
    assert (times[date(2027, 1, 27)], times[date(2027, 6, 9)]) == (19, 18)


def test_table_has_not_run_out() -> None:
    """실패하면 연준의 새 일정을 app/market/fomc.py 에 더한다. 다음 해 일정은 여름에 나온다"""
    left = [m for m in MEETINGS if m.decides and m.ends_at > datetime.now(UTC)]
    assert len(left) >= 3, "FOMC 일정표가 곧 끝난다"


@pytest.mark.live
async def test_live_table_matches_calendar_page() -> None:
    async with httpx2.AsyncClient(timeout=20) as client:
        page = await client.get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    year = MEETINGS[1].start.year
    section = page.text.split(f"{year} FOMC Meetings")[1].split("FOMC Meetings</a>")[0]
    found = re.findall(
        r"fomc-meeting__month[^>]*><strong>(\w+)</strong>.*?fomc-meeting__date[^>]*>(\d+)-(\d+)",
        section,
        re.DOTALL,
    )
    assert found == [
        (f"{m.start:%B}", str(m.start.day), str(m.end.day)) for m in MEETINGS if m.end.year == year
    ]
