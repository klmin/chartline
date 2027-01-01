"""1분마다 시세를 보고 내 가격에 닿은 사람에게 알린다(ADR 0053)."""

import asyncio
import logging
import time
from collections.abc import Callable, Coroutine, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from itertools import batched
from typing import Any

from app.core.db import DbError
from app.market.http import ProviderError
from app.push.prices import key_of, mark_reached, message, watched
from app.push.store import Device, Person, PushStore
from app.push.webpush import Sent, WebPush
from app.services.market.overview import OverviewQuote
from app.services.market.quotes import MAX_CODES, QuoteService
from app.user.data import UserDataStore
from app.user.schemas import Kind

log = logging.getLogger(__name__)

CHECK_SECONDS = 60.0
CODES_PER_ROUND = 400
QUIET = timedelta(minutes=30)  # 이만큼 값이 그대로면 장이 끝난 것으로 본다
QUIET_SECONDS = 300.0
PURGE_SECONDS = 3600.0
QUOTE_SECONDS = 10.0  # 시세를 받는 동안 화면의 요청이 기다린다. 야후가 느리면 이번은 넘긴다
SENDS_AT_ONCE = 10
FINISH_SECONDS = 5.0


@contextmanager
def _one_person() -> Iterator[None]:
    """한 사람의 잘못된 값이 다른 사람의 알림까지 막지 않게 한다"""
    try:
        yield
    except DbError:
        raise
    except Exception:
        log.exception("한 사람의 알림을 확인하지 못했다")


class PriceWatch:
    def __init__(
        self,
        store: PushStore,
        data: UserDataStore,
        quotes: QuoteService,
        push: WebPush,
        *,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._data = data
        self._quotes = quotes
        self._push = push
        self._clock = clock
        self._now = now
        self._due: dict[str, float] = {}  # 종목 → 다음에 볼 때
        self._purge_at = clock()
        self._sending: set[asyncio.Task[None]] = set()
        self._slots = asyncio.Semaphore(SENDS_AT_ONCE)

    async def run(self) -> None:
        while True:
            try:
                await self.check()
            except DbError as error:
                log.warning("가격 알림을 확인하지 못했다: %s", error)
            except Exception:  # 한 번의 잘못으로 알림이 영영 멈추지 않게 한다
                log.exception("가격 알림을 확인하다 멈췄다")
            await asyncio.sleep(CHECK_SECONDS)

    async def finish(self) -> None:
        """보내던 것을 마저 보낸다. 이미 보낸 것으로 적혀 있어 여기서 버리면 다시 가지 않는다"""
        if self._sending:
            _, late = await asyncio.wait(self._sending, timeout=FINISH_SECONDS)
            for task in late:
                task.cancel()

    async def check(self) -> None:
        if self._clock() >= self._purge_at:
            await self._store.purge()
            self._purge_at = self._clock() + PURGE_SECONDS
        people = await self._store.people()
        # 방금 적은 가격은 다음에 본다. 시세가 1분 캐시라 적기 전의 값일 수 있다
        known = {p.id: {key for device in p.devices for key in device.waiting} for p in people}
        codes: set[str] = set()
        sound: list[Person] = []
        for person in people:
            with _one_person():
                await self._deliver(person)
                codes.update(watched(person))
                sound.append(person)
        prices = await self._prices(codes)
        for person in sound:
            with _one_person():
                await self._mark(person, known[person.id], prices)

    async def _mark(self, person: Person, known: set[str], prices: dict[str, float]) -> None:
        value = mark_reached(person, known, prices)
        if value is None:
            return
        saved, entry = await self._data.save(person.id, Kind.MY_PRICES, value, person.version)
        if saved:  # 아니면 그사이 바뀌었다. 다음에 본다
            person.prices, person.version = value, entry.version
            await self._deliver(person)

    async def _deliver(self, person: Person) -> None:
        """기기마다 기다리던 가격에 표시가 생겼으면 보내고, 지금 기다리는 것을 적는다"""
        waiting = sorted(key_of(code, i) for code, items in watched(person).items() for i in items)
        reached = {
            key_of(code, item): (code, item)
            for code, items in person.prices.items()
            for item in items
            if item.get("alert")  # 다른 화면이 먼저 찾고 벌써 닫았어도 이 기기에는 전한다
        }
        devices = []
        for device in person.devices:
            if device.waiting == waiting:
                devices.append(device)
                continue
            if not await self._store.wait_for(device, waiting):
                continue  # 다른 앱이 가져갔거나 껐다
            devices.append(Device(device.target, waiting))
            hits = [reached[key] for key in device.waiting if key in reached]
            if hits:
                self._start(self._send(device, message(person, hits)))
        person.devices = devices

    def _start(self, work: Coroutine[Any, Any, None]) -> None:
        """느린 푸시 서버가 다른 사람의 확인을 늦추지 않게 따로 보낸다"""
        task = asyncio.create_task(work)
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)

    async def _send(self, device: Device, text: dict[str, str]) -> None:
        async with self._slots:
            sent = await self._push.send(device.target, text)
        if sent is Sent.GONE:
            try:
                await self._store.remove(device.target.endpoint)
            except DbError as error:
                log.warning("끊긴 기기를 지우지 못했다: %s", error)  # 다음에 보낼 때 다시 안다
        elif sent is Sent.FAILED:
            log.warning("알림을 보내지 못했다")  # 주소는 그 기기를 가리키므로 적지 않는다

    async def _prices(self, codes: Iterable[str]) -> dict[str, float]:
        """볼 때가 된 종목의 현재가. 오래 기다린 것부터. 받지 못한 종목은 뺀다"""
        now = self._clock()
        wanted = set(codes)
        self._due = {code: due for code, due in self._due.items() if code in wanted}
        due = sorted((self._due.get(code, 0.0), code) for code in wanted)
        turn = [code for at, code in due if at <= now][:CODES_PER_ROUND]
        found: dict[str, float] = {}
        for batch in batched(turn, MAX_CODES, strict=False):
            self._due.update(dict.fromkeys(batch, now))  # 실패해도 다음에는 다른 종목이 먼저다
            try:
                async with asyncio.timeout(QUOTE_SECONDS):
                    items = (await self._quotes.quotes(batch)).items
            except (ProviderError, TimeoutError) as error:
                log.warning("알림에 쓸 시세를 받지 못했다: %s", str(error) or "늦다")
                break  # 막혔을 때 나머지를 더 부르지 않는다
            for item in items:
                self._due[item.code] = now + (
                    QUIET_SECONDS if item.quote and self._is_quiet(item.quote) else 0
                )
                if item.quote:
                    found[item.code] = item.quote.price
        return found

    def _is_quiet(self, quote: OverviewQuote) -> bool:
        """날짜뿐인 시세는 하루 한 번 바뀐다"""
        return not isinstance(quote.at, datetime) or self._now() - quote.at > QUIET
