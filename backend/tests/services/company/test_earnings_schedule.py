import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.market.schemas import NextEvents
from app.services.company.earnings import EarningsService
from app.services.company.earnings_schedule import (
    MAX_FAILURES,
    RETRY_SECONDS,
    EarningsScheduleService,
)

EX_DIVIDEND = date(2026, 12, 30)
NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)


class Source:
    name = "fake"

    def __init__(self, down: set[str] | None = None, **days: int) -> None:
        self.after = days  # 종목 → 며칠 뒤에 발표하는지. 없으면 발표일이 없는 종목이다
        self.down = down or set()
        self.events_down = False
        self.calls: list[str] = []
        self.running = self.most = 0

    async def days(self, code: str) -> list[date]:
        self.calls.append(code)
        self.running += 1
        self.most = max(self.most, self.running)
        await asyncio.sleep(0)
        self.running -= 1
        if code in self.down:
            raise ProviderError("secret")
        after = self.after.get(code)
        return [] if after is None else [date(2026, 12, 15) + timedelta(days=after)]

    async def next_events(self, code: str) -> NextEvents:
        if self.events_down:
            raise ProviderError("secret")
        return NextEvents(ex_dividend=EX_DIVIDEND)


class Clock:
    now = 0.0


def service(
    source: Source, clock: Clock | None = None, concurrency: int = 2
) -> EarningsScheduleService:
    clock = clock or Clock()
    return EarningsScheduleService(
        EarningsService(
            source,
            TtlCache(ttl_seconds=3600, clock=lambda: clock.now),
            TtlCache(ttl_seconds=3600, clock=lambda: clock.now),
            now=lambda: NOW,
        ),
        TtlCache(ttl_seconds=RETRY_SECONDS, clock=lambda: clock.now),
        concurrency=concurrency,
    )


async def left(schedule: EarningsScheduleService, *codes: str) -> list[int | str | None]:
    """남은 날. 발표일이 없으면 None, 받지 못했으면 "failed" """
    result = await schedule.schedule(codes)
    assert [item.code for item in result.items] == list(codes)
    return ["failed" if item.failed else item.next and item.next.days_left for item in result.items]


async def test_none_and_failure_are_different() -> None:
    source = Source({"DOWN"}, AAPL=30, TSLA=0)
    codes = ("AAPL", "SPY", "DOWN", "TSLA", "BTC-USD")
    assert await left(service(source), *codes) == [30, None, "failed", 0, None]
    assert "BTC-USD" not in source.calls


async def test_limits_concurrency_and_shares_calls() -> None:
    source = Source()
    schedule = service(source)
    codes = [f"A{i}" for i in range(6)]
    await asyncio.gather(*(schedule.schedule(codes) for _ in range(3)))
    assert sorted(source.calls) == codes
    assert source.most == 2


async def test_stops_asking_when_provider_is_down_then_reaches_the_rest() -> None:
    codes = [f"A{i}" for i in range(6)]
    source, clock = Source(set(codes[:3]), A3=1, A4=2, A5=3), Clock()
    schedule = service(source, clock, concurrency=1)
    assert await left(schedule, *codes) == ["failed"] * 6
    assert source.calls == codes[:MAX_FAILURES]

    # 앞에서 막힌 종목을 다시 부르지 않아 뒤의 종목까지 간다
    assert await left(schedule, *codes) == ["failed"] * 3 + [1, 2, 3]
    source.down = set()
    clock.now = RETRY_SECONDS + 1
    assert await left(schedule, *codes) == [None] * 3 + [1, 2, 3]


async def test_received_ones_stay_while_others_keep_failing() -> None:
    """실패 캐시가 풀려 앞 종목을 다시 부르다 멈춰도, 받아 둔 종목은 사라지지 않는다"""
    codes = [f"A{i}" for i in range(12)]
    source, clock = Source(set(codes[:4]), **dict.fromkeys(codes[4:], 9)), Clock()
    schedule = service(source, clock)
    await schedule.schedule(codes)
    await schedule.schedule(codes)
    for now in (RETRY_SECONDS + 1, RETRY_SECONDS + 301, 2 * RETRY_SECONDS + 2):
        clock.now = now
        assert await left(schedule, *codes) == ["failed"] * 4 + [9] * 8


async def test_received_ones_do_not_hide_an_outage() -> None:
    codes = [f"A{i}" for i in range(20)]
    source = Source(**dict.fromkeys(codes[::3], 9))
    schedule = service(source, concurrency=1)
    await schedule.schedule(codes[::3])
    source.down, source.calls = set(codes), []
    found = await left(schedule, *codes)
    assert len(source.calls) == MAX_FAILURES
    assert found[::3] == [9] * 7


async def test_uses_what_the_chart_received() -> None:
    source = Source({"AAPL"}, AAPL=3)
    earnings = EarningsService(source, TtlCache(60), TtlCache(60), now=lambda: NOW)
    schedule = EarningsScheduleService(earnings, TtlCache(ttl_seconds=600), concurrency=1)
    assert await left(schedule, "AAPL") == ["failed"]
    source.down = set()
    await earnings.earnings("AAPL")
    assert await left(schedule, "AAPL") == [3]


async def test_page_outage_does_not_hide_known_days() -> None:
    """발표일은 받았고 다음 일정만 다시 물을 때가 된 종목"""
    source, clock = Source(AAPL=5), Clock()
    source.events_down = True
    schedule = EarningsScheduleService(
        EarningsService(
            source,
            TtlCache(12 * 3600, clock=lambda: clock.now),
            TtlCache(12 * 3600, clock=lambda: clock.now),
            now=lambda: NOW,
        ),
        TtlCache(RETRY_SECONDS, clock=lambda: clock.now),
        concurrency=1,
    )
    assert await left(schedule, "AAPL") == [5]
    clock.now = 3601
    down = [f"A{i}" for i in range(MAX_FAILURES)]
    source.down = set(down)
    assert await left(schedule, *down, "AAPL") == ["failed"] * MAX_FAILURES + [5]


async def test_scattered_failures_do_not_stop() -> None:
    down = {"A0", "A2", "A4", "A6"}
    source = Source(down)
    codes = [f"A{i}" for i in range(8)]
    await service(source, concurrency=1).schedule(codes)
    assert source.calls == codes


@pytest.mark.parametrize(("codes", "status"), [("aapl,down", 200), ("A&B", 422)])
def test_api(codes: str, status: int) -> None:
    app = create_app()
    app.state.earnings_schedule_service = service(Source({"DOWN"}, AAPL=30))
    response = TestClient(app).get("/api/market/earnings", params={"codes": codes})
    assert response.status_code == status
    if status == 200:
        following = {"date": "2027-01-14", "days_left": 30, "estimated": True}
        none = {"ex_dividend": None, "ex_dividend_failed": False}
        known = {"ex_dividend": "2026-12-30", "ex_dividend_failed": False}
        assert response.json() == {
            "source": "fake",
            "items": [
                {"code": "AAPL", "next": following, "failed": False, **known},
                {"code": "DOWN", "next": None, "failed": True, **none},
            ],
        }
