"""전 거래일 아침에 기기마다 한 번 알린다(ADR 0061). DB 는 실제 PostgreSQL 이다."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.market.holidays import holiday_country, previous_trading_day
from app.push.schedule import MAX_FAILURES, Event, ScheduleWatch, message
from app.push.store import PushStore, Topic, Topics
from app.push.webpush import Sent, Target, WebPush
from app.services.company.earnings import NextEarnings
from app.services.company.earnings_schedule import (
    EarningsSchedule,
    EarningsScheduleService,
    ScheduledEarnings,
)
from app.user.schemas import Kind
from tests.push.test_watch import World, price

THURSDAY = datetime(2027, 1, 7, 9, 0, tzinfo=UTC) - timedelta(hours=9)  # 한국 1월 7일 오전 9시
FRIDAY = date(2027, 1, 8)
SCHEDULE, BOTH = Topics(prices=False, schedule=True), Topics(prices=True, schedule=True)


class Schedules:
    def __init__(self) -> None:
        self.dividends: dict[str, date] = {}
        self.earnings: dict[str, date] = {}
        self.failing: set[str] = set()
        self.asked: list[str] = []

    async def schedule(self, codes: Sequence[str]) -> EarningsSchedule:
        self.asked += codes
        return EarningsSchedule(source="x", items=[self._item(code) for code in codes])

    def _item(self, code: str) -> ScheduledEarnings:
        if code in self.failing:
            return ScheduledEarnings(code=code, next=None, failed=True)
        day = self.earnings.get(code)
        coming = day and NextEarnings(date=day, days_left=1, estimated=True)
        return ScheduledEarnings(
            code=code, next=coming or None, failed=False, ex_dividend=self.dividends.get(code)
        )


class Morning:
    def __init__(self, engine: AsyncEngine) -> None:
        self.world = World(engine)
        self.store = PushStore(engine)
        self.schedules = Schedules()
        self.now = THURSDAY
        self.got: list[tuple[str, dict[str, Any]]] = []
        self.answer, self.keep = Sent.OK, 0
        self.watch = self.server()

    def server(self) -> ScheduleWatch:
        return ScheduleWatch(
            self.store,
            cast(EarningsScheduleService, self.schedules),
            cast(WebPush, self),
            now=lambda: self.now,
        )

    async def send(self, target: Target, text: dict[str, Any], keep: int) -> Sent:
        self.got.append((target.endpoint, text))
        self.keep = keep
        return self.answer

    async def check(self) -> list[str]:
        """이번에 보낸 것"""
        self.got.clear()
        await self.watch.check()
        await self.watch.finish()
        return sorted(f"{device}: {text['title']}" for device, text in self.got)

    async def join(self, *codes: str, topics: Topics = SCHEDULE) -> UUID:
        me = await self.world.join()
        items = [{"code": code, "name": f"이름 {code}"} for code in codes]
        await self.world.data.save(me, Kind.WATCHLIST, items, 0)
        await self.store.add(me, "sid", Target("phone", "p", "a"), topics)
        return me


@pytest.fixture
def morning(engine: AsyncEngine) -> Morning:
    return Morning(engine)


async def test_tells_every_device_once_on_the_trading_day_before(morning: Morning) -> None:
    me = await morning.join("VZ", "AAPL", "KO")
    await morning.store.add(me, "sid", Target("pc", "p", "a"), BOTH)
    await morning.store.add(me, "sid", Target("prices-only", "p", "a"))
    morning.schedules.dividends = {"VZ": FRIDAY, "KO": date(2027, 1, 11)}  # KO 는 금요일에 알린다
    assert await morning.check() == [
        "pc: 이름 VZ 배당락일 1월 8일(금)",
        "phone: 이름 VZ 배당락일 1월 8일(금)",
    ]
    assert "오늘 장이 끝나기 전" in morning.got[0][1]["body"]
    assert morning.got[0][1]["path"] == "/calendar"
    morning.watch = morning.server()  # 배포해도 다시 보내지 않는다
    assert await morning.check() == []

    morning.now += timedelta(days=1)
    assert len(await morning.check()) == 2
    [person] = await morning.store.people(Topic.SCHEDULE)
    assert person.devices[0].told == ["2027-01-08 dividend VZ", "2027-01-11 dividend KO"]
    morning.schedules.dividends = {"AAPL": date(2027, 1, 12)}
    morning.now += timedelta(days=3)
    assert len(await morning.check()) == 2
    [person] = await morning.store.people(Topic.SCHEDULE)  # 지난 것은 지운다
    assert person.devices[0].told == ["2027-01-11 dividend KO", "2027-01-12 dividend AAPL"]


async def test_tells_later_what_it_could_not_get_first(morning: Morning) -> None:
    await morning.join("VZ", "JPM")
    morning.schedules.dividends = {"VZ": FRIDAY}
    morning.schedules.earnings = {"JPM": FRIDAY}
    morning.schedules.failing = {"JPM"}
    assert await morning.check() == ["phone: 이름 VZ 배당락일 1월 8일(금)"]
    first = morning.got[0][1]["tag"]
    morning.schedules.failing = set()
    assert await morning.check() == ["phone: 이름 JPM 실적 발표 1월 8일(금) 예상"]
    assert morning.got[0][1]["tag"] != first


@pytest.mark.parametrize(
    ("hours", "sent"), [(-0.6, False), (-0.5, True), (2.9, True), (3, False), (48, False)]
)
async def test_only_on_weekday_mornings(morning: Morning, hours: float, sent: bool) -> None:
    await morning.join("VZ")
    morning.now = THURSDAY + timedelta(hours=hours)
    morning.schedules.dividends = {"VZ": FRIDAY}
    assert bool(await morning.check()) is sent
    assert bool(morning.schedules.asked) is sent


async def test_two_apps_send_once(morning: Morning) -> None:
    await morning.join("VZ")
    morning.schedules.dividends = {"VZ": FRIDAY}
    tell = morning.store.tell

    async def raced(*args: Any) -> bool:  # 읽은 뒤에 다른 앱이 먼저 보냈다
        await tell(*args)
        return await tell(*args)

    morning.store.tell = raced  # type: ignore[method-assign]
    assert await morning.check() == []


async def test_stops_asking_when_everything_fails(morning: Morning) -> None:
    codes = [f"A{chr(65 + i)}" for i in range(26)]
    await morning.join(*codes)
    morning.schedules.failing = set(codes)
    await morning.check()
    assert morning.schedules.asked == codes[:MAX_FAILURES]


async def test_broken_symbols_do_not_block_the_rest(morning: Morning) -> None:
    broken = [f"A{chr(65 + i)}" for i in range(MAX_FAILURES)]
    await morning.join(*broken, "VZ")
    morning.schedules.failing = set(broken)
    morning.schedules.dividends = {"VZ": FRIDAY}
    assert await morning.check() == []
    assert len(await morning.check()) == 1


async def test_sends_nothing_when_noon_passes_while_asking(morning: Morning) -> None:
    await morning.join("VZ")
    morning.schedules.dividends = {"VZ": FRIDAY}
    morning.now += timedelta(hours=2, minutes=59)
    ask = morning.schedules.schedule

    async def slow(codes: Sequence[str]) -> EarningsSchedule:
        morning.now += timedelta(minutes=2)
        return await ask(codes)

    morning.schedules.schedule = slow  # type: ignore[method-assign]
    assert await morning.check() == []
    [person] = await morning.store.people(Topic.SCHEDULE)
    assert person.devices[0].told == []


async def test_does_not_repeat_what_was_refused(morning: Morning) -> None:
    await morning.join("VZ")
    morning.schedules.dividends = {"VZ": FRIDAY}
    morning.answer = Sent.REFUSED  # 다시 보내도 같다
    assert len(await morning.check()) == 1
    assert await morning.check() == []


async def test_undo_keeps_what_another_app_told(morning: Morning) -> None:
    await morning.join("VZ")
    [person] = await morning.store.people(Topic.SCHEDULE)
    assert await morning.store.tell(person.devices[0], ["a", "b", "c"])
    await morning.store.untell(person.devices[0], ["a", "b"])
    [person] = await morning.store.people(Topic.SCHEDULE)
    assert person.devices[0].told == ["c"]


async def test_sends_again_what_did_not_go(morning: Morning) -> None:
    await morning.join("VZ")
    morning.schedules.dividends = {"VZ": FRIDAY}
    morning.answer = Sent.FAILED
    assert len(await morning.check()) == 1
    morning.answer = Sent.OK
    assert len(await morning.check()) == 1
    assert morning.keep == 15 * 3600  # 오전 9시부터 자정까지
    assert await morning.check() == []


async def test_turned_off_while_checking(morning: Morning) -> None:
    me = await morning.join("VZ", topics=BOTH)
    [person] = await morning.store.people(Topic.SCHEDULE)
    await morning.store.add(me, "sid", Target("phone", "p", "a"), Topics(True, False))
    assert not await morning.store.tell(person.devices[0], ["x"])


async def test_no_dividend_where_holidays_are_unknown(morning: Morning) -> None:
    await morning.join("7203.T")
    morning.now = THURSDAY + timedelta(days=4)  # 일본이 쉬는 월요일
    morning.schedules.dividends = {"7203.T": date(2027, 1, 12)}
    assert await morning.check() == []
    morning.schedules.earnings = {"7203.T": date(2027, 1, 12)}
    assert await morning.check() == ["phone: 이름 7203.T 실적 발표 1월 12일(화) 예상"]


async def test_turning_one_topic_off_keeps_the_other(morning: Morning) -> None:
    me = await morning.join("VZ", topics=BOTH)
    phone = Target("phone", "p", "a")
    await morning.world.write(me, price(110))
    await morning.world.minute()
    [person] = await morning.store.people(Topic.PRICES)
    assert person.devices[0].waiting

    await morning.store.add(me, "sid", phone)  # 옛 화면은 무엇을 켰는지 보내지 않는다
    assert len(await morning.store.people(Topic.SCHEDULE)) == 1
    await morning.store.add(me, "sid", phone, SCHEDULE)
    assert await morning.store.people(Topic.PRICES) == []
    await morning.store.add(me, "sid", phone, BOTH)
    [person] = await morning.store.people(Topic.PRICES)
    assert person.devices[0].waiting == []  # 끈 동안 닿은 것은 보내지 않는다


def test_one_message_for_many() -> None:
    names = {"VZ": "버라이즌", "JPM": "JP모건"}
    events = [Event(FRIDAY, "dividend", "VZ"), Event(FRIDAY, "earnings", "JPM", True)]
    text = message(names, events, date(2027, 1, 7))
    assert text["title"] == "다가오는 일정 2개"
    assert text["body"].splitlines()[1:] == [
        "버라이즌 배당락일 1월 8일(금)",
        "JP모건 실적 발표 1월 8일(금) 예상",
    ]
    assert message(names, events[1:], date(2027, 1, 7))["body"] == ""


@pytest.mark.parametrize(
    ("code", "day", "before"),
    [
        ("AAPL", date(2027, 1, 19), date(2027, 1, 15)),  # 월요일이 미국 휴장일
        ("005930.KS", date(2027, 1, 19), date(2027, 1, 18)),
        ("005930.KS", date(2027, 2, 10), date(2027, 2, 5)),  # 설 연휴와 주말
        ("AAPL", date(2027, 11, 29), date(2027, 11, 26)),  # 일찍 닫는 날은 거래일이다
        ("7203.T", date(2027, 1, 18), date(2027, 1, 15)),
    ],
)
def test_previous_trading_day(code: str, day: date, before: date) -> None:
    assert previous_trading_day(code, day) == before


@pytest.mark.parametrize(
    ("code", "country"),
    [("AAPL", "US"), ("BRK-B", "US"), ("035720.KQ", "KR"), ("7203.T", None), ("VOD.L", None)],
)
def test_knows_holidays_only_in_korea_and_america(code: str, country: str | None) -> None:
    assert holiday_country(code) == country
