import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from app.market.http import ProviderError
from app.services.market.breadth import (
    HOLIDAY_RETRY_SECONDS,
    MAX_MISSING,
    RETRY_SECONDS,
    BreadthService,
    last_weekday,
)

WEDNESDAY = datetime(2026, 12, 16, 18, tzinfo=UTC)  # 뉴욕 13시: 오늘 봉은 장중이다
CODES = [f"C{n}" for n in range(500)]


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


class Market:
    """모든 종목이 날마다 1씩 오른다. 오늘 봉은 폭락해 있다"""

    name, max_codes = "fake", 20

    def __init__(self) -> None:
        self.now = WEDNESDAY
        self.clock = Clock()
        self.last = date(2026, 12, 15)
        self.calls: list[tuple[str, ...]] = []
        self.running = self.peak = 0
        self.absent: set[str] = set()
        self.error: Exception | None = None
        self.list_error: Exception | None = None

    async def codes(self) -> list[str]:
        if self.list_error:
            raise self.list_error
        return CODES

    async def daily_closes(self, codes: Sequence[str]) -> dict[str, dict[date, float]]:
        self.calls.append(tuple(codes))
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0)
        self.running -= 1
        if self.error:
            raise self.error
        closes = {self.last - timedelta(days=n): 1000.0 - n for n in range(400)}
        closes[self.now.date()] = 1.0
        return {code: closes for code in codes if code not in self.absent}

    def service(self, start_delay: float = 0) -> BreadthService:
        return BreadthService(
            self,
            self,
            now=lambda: self.now,
            clock=self.clock,
            start_delay=start_delay,
            pause=0,
        )


async def test_does_not_wait_and_uses_settled_days() -> None:
    market = Market()
    service = market.service()
    assert service.report().model_dump() == {"breadth": None, "failed": False}
    await service.wait_idle()

    report = service.report()
    assert report.breadth
    assert not report.failed
    assert report.breadth.as_of == date(2026, 12, 15)
    assert (report.breadth.counted, report.breadth.missing) == (500, 0)
    assert (report.breadth.advancing, report.breadth.declining) == (500, 0)
    assert report.breadth.new_high.model_dump() == {"count": 500, "total": 500}
    assert (len(market.calls), market.peak) == (25, 2)


async def test_once_a_day() -> None:
    market = Market()
    service = market.service()
    for _ in range(3):
        service.report()
    await service.wait_idle()
    market.clock.now += 20 * 3600
    service.report()
    await service.wait_idle()
    assert len(market.calls) == 25

    market.now += timedelta(days=1)  # 뉴욕 날짜가 바뀌면 다시 받는다
    market.last += timedelta(days=1)
    before = service.report().breadth
    assert before  # 받는 동안에는 앞의 값을 준다
    await service.wait_idle()
    after = service.report().breadth
    assert after
    assert (before.as_of, after.as_of) == (date(2026, 12, 15), date(2026, 12, 16))
    assert len(market.calls) == 50


async def test_holiday_is_checked_again_only_after_hours() -> None:
    market = Market()
    market.last = date(2026, 12, 14)  # 어제 봉이 없다
    service = market.service()
    service.report()
    await service.wait_idle()
    service.report()
    await service.wait_idle()
    assert len(market.calls) == 25
    market.clock.now += HOLIDAY_RETRY_SECONDS
    service.report()
    await service.wait_idle()
    assert len(market.calls) == 50


async def test_few_missing_stocks_are_reported() -> None:
    market = Market()
    market.absent = set(CODES[:MAX_MISSING])
    service = market.service()
    service.report()
    await service.wait_idle()
    result = service.report().breadth
    assert result
    assert (result.counted, result.missing) == (500 - MAX_MISSING, MAX_MISSING)


async def test_too_many_missing_stocks_is_a_failure() -> None:
    market = Market()
    market.absent = set(CODES[: MAX_MISSING + 1])
    service = market.service()
    service.report()
    await service.wait_idle()
    assert service.report().model_dump() == {"breadth": None, "failed": True}
    assert len(market.calls) <= 3  # 오류 없이 빠져도 남은 묶음은 부르지 않는다


async def test_failure_keeps_last_value_and_stops_calling() -> None:
    market = Market()
    service = market.service()
    service.report()
    await service.wait_idle()
    first = service.report().breadth
    market.calls.clear()

    market.now += timedelta(days=1)
    market.error = ProviderError("down")
    service.report()
    await service.wait_idle()
    assert service.report().breadth == first
    assert service.report().failed
    assert len(market.calls) <= 3  # 값을 낼 수 없게 되면 남은 묶음은 부르지 않는다

    market.error = None
    calls = len(market.calls)
    service.report()
    await service.wait_idle()
    assert len(market.calls) == calls
    market.clock.now += RETRY_SECONDS
    service.report()
    await service.wait_idle()
    assert not service.report().failed


async def test_uses_last_list_when_list_fails() -> None:
    market = Market()
    market.list_error = ProviderError("down")
    service = market.service()
    service.report()
    await service.wait_idle()
    assert (service.report().failed, market.calls) == (True, [])

    market.list_error = None
    market.clock.now += RETRY_SECONDS
    service.report()
    await service.wait_idle()
    market.list_error = ProviderError("down")
    market.now, market.last = market.now + timedelta(days=1), market.last + timedelta(days=1)
    service.report()
    await service.wait_idle()
    result = service.report()
    assert result.breadth
    assert (result.breadth.as_of, result.failed) == (date(2026, 12, 16), False)


async def test_waits_after_start_and_stops_when_closed() -> None:
    """배포 직후에는 옛 앱이 아직 떠 있다"""
    market = Market()
    service = market.service(start_delay=60)
    service.report()
    await asyncio.sleep(0.01)
    assert market.calls == []
    await service.aclose()
    assert service.report().breadth is None
    await service.aclose()


@pytest.mark.parametrize(
    ("day", "expected"),
    [(14, 11), (15, 14), (19, 18), (20, 18)],  # 12-14 는 월요일
)
def test_last_weekday(day: int, expected: int) -> None:
    assert last_weekday(date(2026, 12, day)) == date(2026, 12, expected)
