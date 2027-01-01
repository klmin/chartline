"""실적 발표와 배당락일을 전 거래일 아침에 알린다(ADR 0061)."""

import asyncio
import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from typing import Literal
from zoneinfo import ZoneInfo

from app.core.db import DbError
from app.market.holidays import holiday_country, previous_trading_day
from app.push.prices import shorten
from app.push.sender import Sender, one_person
from app.push.store import Person, PushStore, Topic
from app.push.webpush import WebPush
from app.services.company.earnings_schedule import EarningsScheduleService, ScheduledEarnings

log = logging.getLogger(__name__)

CHECK_SECONDS = 600.0
SEOUL = ZoneInfo("Asia/Seoul")
OPENS, CLOSES = time(8, 30), time(12)  # 한국 시각. 국내 장이 열리기 전에 시작한다
MAX_FAILURES = 10  # 잇달아 이만큼 받지 못하면 막힌 것으로 보고 다음 확인으로 미룬다
BUY_BY = "배당은 오늘 장이 끝나기 전까지 산 사람이 받습니다(미국은 오늘 밤 장)."
WEEKDAYS = "월화수목금토일"


@dataclass(frozen=True)
class Event:
    day: date
    kind: Literal["earnings", "dividend"]
    code: str
    estimated: bool = False

    @property
    def key(self) -> str:
        return f"{self.day} {self.kind} {self.code}"


def events_of(item: ScheduledEarnings) -> list[Event]:
    found = []
    # 쉬는 날을 모르는 시장은 언제까지 사야 하는지 틀릴 수 있어 배당락일을 알리지 않는다
    if item.ex_dividend and holiday_country(item.code):
        found.append(Event(item.ex_dividend, "dividend", item.code))
    if item.next:
        found.append(Event(item.next.date, "earnings", item.code, item.next.estimated))
    return found


def followed(person: Person) -> dict[str, str]:
    """관심·보유 종목의 코드와 이름"""
    return {item["code"]: item["name"] for item in [*person.holdings, *person.watchlist]}


def message(names: dict[str, str], events: Sequence[Event], today: date) -> dict[str, str]:
    """ "버라이즌 배당락일 1월 8일(금)". 여럿이면 하나로 모은다"""
    lines = [
        f"{names[event.code]} {'배당락일' if event.kind == 'dividend' else '실적 발표'} "
        f"{event.day.month}월 {event.day.day}일({WEEKDAYS[event.day.weekday()]})"
        f"{' 예상' if event.estimated else ''}"
        for event in events
    ]
    notes = [BUY_BY] if any(event.kind == "dividend" for event in events) else []
    alone = len(lines) == 1
    return {
        "title": lines[0] if alone else f"다가오는 일정 {len(lines)}개",
        "body": "\n".join([*notes, *([] if alone else [shorten(lines)])]),
        "path": "/calendar",
        # 나중에 안 것이 앞의 알림을 지우지 않게 첫 일정도 넣는다
        "tag": f"schedule {today} {events[0].key}",
    }


class ScheduleWatch:
    def __init__(
        self,
        store: PushStore,
        schedules: EarningsScheduleService,
        push: WebPush,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._schedules = schedules
        self._sender = Sender(store, push)
        self._now = now
        self._resume = ""  # 막혀서 멈췄으면 다음 확인은 이 종목부터 묻는다

    async def run(self) -> None:
        while True:
            try:
                await self.check()
            except DbError as error:
                log.warning("일정 알림을 확인하지 못했다: %s", error)
            except Exception:  # 한 번의 잘못으로 알림이 영영 멈추지 않게 한다
                log.exception("일정 알림을 확인하다 멈췄다")
            await asyncio.sleep(CHECK_SECONDS)

    async def finish(self) -> None:
        await self._sender.finish()

    async def check(self) -> None:
        if (today := self._today()) is None:
            return
        people = await self._store.people(Topic.SCHEDULE)
        codes: set[str] = set()
        sound: list[Person] = []
        for person in people:
            with one_person():
                codes.update(followed(person))
                sound.append(person)
        events = await self._events(codes, today)
        if self._today() != today:  # 일정을 받는 사이 정오가 지났다
            return
        for person in sound:
            with one_person():
                await self._deliver(person, events, today)

    def _today(self) -> date | None:
        """지금이 알릴 때면 오늘. 주말은 어느 일정의 전 거래일도 아니다"""
        now = self._now().astimezone(SEOUL)
        return now.date() if OPENS <= now.time() < CLOSES and now.weekday() < 5 else None

    async def _events(self, codes: Iterable[str], today: date) -> list[Event]:
        """오늘 알릴 것. 받지 못한 종목은 다음 확인에서 다시 묻는다.
        화면과 함께 쓰는 자리를 하나만 차지하게 한 종목씩 묻는다"""
        found: list[Event] = []
        failures = 0
        # 늘 실패하는 종목이 뒤의 종목을 계속 막지 않게 멈췄던 곳부터 돈다
        for code in sorted(codes, key=lambda code: (code < self._resume, code)):
            [item] = (await self._schedules.schedule([code])).items
            found += [
                event for event in events_of(item) if previous_trading_day(code, event.day) == today
            ]
            failures = failures + 1 if item.failed else 0
            if failures >= MAX_FAILURES:
                self._resume = code
                break
        return sorted(found, key=lambda event: event.key)

    async def _deliver(self, person: Person, events: Sequence[Event], today: date) -> None:
        names = followed(person)
        mine = [event for event in events if event.code in names]
        for device in person.devices:
            new = [event for event in mine if event.key not in device.told]
            if not new:
                continue
            kept = [key for key in device.told if key >= today.isoformat()]  # 날짜로 시작한다
            keys = [event.key for event in new]
            if await self._store.tell(device, kept + keys):
                self._sender.start(
                    device,
                    message(names, new, today),
                    keep=self._left_today(),
                    undo=partial(self._store.untell, device, keys),
                )

    def _left_today(self) -> int:
        """글이 "오늘"이라고 말하므로 자정이 지나면 오지 않게 한다"""
        now = self._now().astimezone(SEOUL)
        midnight = datetime.combine(now.date() + timedelta(days=1), time(), SEOUL)
        return int((midnight - now).total_seconds())
