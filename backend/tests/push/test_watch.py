"""기다리던 가격에 닿으면 기기마다 한 번 보낸다. DB 는 실제 PostgreSQL 이다."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import transaction
from app.market.http import ProviderError
from app.push.store import DEVICES_MAX, PushStore
from app.push.watch import QUIET_SECONDS, PriceWatch
from app.push.webpush import Sent, Target, WebPush
from app.services.market.overview import OverviewQuote
from app.services.market.quotes import QuoteService, SymbolQuote, SymbolQuotes
from app.user.data import UserDataStore
from app.user.schemas import Kind
from app.user.tables import User

NOW = datetime(2027, 1, 4, 15, tzinfo=UTC)


class Quotes:
    def __init__(self) -> None:
        self.prices: dict[str, float] = {}
        self.at = NOW
        self.asked: list[str] = []
        self.down = False

    async def quotes(self, codes: Sequence[str]) -> SymbolQuotes:
        self.asked += codes
        if self.down:
            raise ProviderError("막힘")
        return SymbolQuotes(source="x", items=[self._item(code) for code in codes])

    def _item(self, code: str) -> SymbolQuote:
        price = self.prices.get(code)
        quote = price and OverviewQuote(price=price, change=None, change_rate=None, at=self.at)
        return SymbolQuote(code=code, unit="price", quote=quote or None, day=None)


class Phone:
    """푸시 서버. 보낸 것을 모은다"""

    def __init__(self) -> None:
        self.got: list[tuple[str, str]] = []
        self.answer = Sent.OK

    async def send(self, target: Target, message: dict[str, Any]) -> Sent:
        self.got.append((target.endpoint, message["title"]))
        return self.answer


class World:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine
        self.store, self.data = PushStore(engine), UserDataStore(engine)
        self.quotes, self.phone = Quotes(), Phone()
        self.time = 0.0
        self.watch = self.server()

    def server(self) -> PriceWatch:
        return PriceWatch(
            self.store,
            self.data,
            cast(QuoteService, self.quotes),
            cast(WebPush, self.phone),
            clock=lambda: self.time,
            now=lambda: NOW,
        )

    async def minute(self) -> None:
        self.time += 60
        await self.watch.check()

    async def join(self, *devices: str) -> UUID:
        user_id = uuid4()
        async with transaction(self.engine) as connection:
            await connection.execute(
                User.__table__.insert().values(
                    id=user_id, issuer="i", subject=str(user_id), nickname="n"
                )
            )
        for device in devices:
            await self.store.add(user_id, Target(device, "p", "a"))
        return user_id

    async def write(self, user_id: UUID, *prices: dict[str, Any], code: str = "AAPL") -> None:
        version = (await self.data.read(user_id))[Kind.MY_PRICES].version
        await self.data.save(user_id, Kind.MY_PRICES, {code: list(prices)}, version)

    async def alerts(self, user_id: UUID) -> list[str | None]:
        value = (await self.data.read(user_id))[Kind.MY_PRICES].value
        return [item.get("alert") for item in value["AAPL"]]


@pytest.fixture
def world(engine: AsyncEngine) -> World:
    return World(engine)


def price(value: float, **more: str) -> dict[str, Any]:
    return {"price": value, "memo": "목표", "from": 100.0, **more}


async def test_tells_every_device_once(world: World) -> None:
    me = await world.join("phone", "pc")
    await world.write(me, price(110), price(120))
    world.quotes.prices = {"AAPL": 105}
    await world.minute()
    assert world.phone.got == []

    world.quotes.prices = {"AAPL": 111}
    await world.minute()
    await world.minute()

    assert sorted(world.phone.got) == [
        ("pc", "AAPL 목표 110.00 도달"),
        ("phone", "AAPL 목표 110.00 도달"),
    ]
    assert await world.alerts(me) == ["open", None]


async def test_a_new_price_waits_for_a_fresh_quote(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110))
    world.quotes.prices = {"AAPL": 111}  # 적기 전에 받은 시세일 수 있다
    await world.minute()
    assert await world.alerts(me) == [None]
    await world.minute()
    assert len(world.phone.got) == 1


async def test_hit_found_by_another_screen_reaches_the_phone(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110))
    await world.minute()
    await world.write(me, price(110, alert="open"))
    await world.minute()
    await world.minute()
    assert len(world.phone.got) == 1


async def test_old_hits_are_not_sent_when_turned_on(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110, alert="open"), price(120, alert="closed"))
    await world.minute()
    await world.minute()
    assert world.phone.got == []


async def test_two_servers_send_once(world: World) -> None:
    """배포하는 동안 앱이 둘이다"""
    me = await world.join("phone")
    await world.write(me, price(110))
    await world.minute()
    world.quotes.prices = {"AAPL": 111}
    world.time += 60
    await asyncio.gather(*(world.server().check() for _ in range(4)))
    await world.minute()
    assert len(world.phone.got) == 1


async def test_forgets_a_browser_that_is_gone(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110))
    await world.minute()
    world.quotes.prices, world.phone.answer = {"AAPL": 111}, Sent.GONE
    await world.minute()
    assert await world.store.people() == []


async def test_closed_markets_are_asked_less(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110))
    world.quotes.prices, world.quotes.at = {"AAPL": 105}, NOW - timedelta(hours=1)
    for _ in range(int(QUIET_SECONDS / 60)):
        await world.minute()
    assert world.quotes.asked == ["AAPL"]
    await world.minute()
    assert world.quotes.asked == ["AAPL"] * 2


async def test_no_quotes_no_alert(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110))
    world.quotes.down = True
    await world.minute()
    await world.minute()
    assert (await world.alerts(me), world.phone.got) == ([None], [])


async def test_a_browser_belongs_to_the_last_person(world: World) -> None:
    first = await world.join("shared")
    await world.write(first, price(110))
    await world.minute()
    second = await world.join("shared")

    [person] = await world.store.people()
    assert (person.id, person.devices[0].waiting) == (second, [])
    await world.store.remove("shared", first)  # 남의 것은 끄지 못한다
    assert len(await world.store.people()) == 1


async def test_coming_back_keeps_what_it_waits_for(world: World) -> None:
    me = await world.join("phone")
    await world.write(me, price(110))
    await world.minute()
    await world.store.add(me, Target("phone", "p", "a"))
    [person] = await world.store.people()
    assert person.devices[0].waiting == ["AAPL 110"]


async def test_old_and_excess_browsers_are_removed(world: World) -> None:
    await world.join(*(f"d{n}" for n in range(DEVICES_MAX + 2)))
    [person] = await world.store.people()
    assert len(person.devices) == DEVICES_MAX
    async with transaction(world.engine) as connection:
        await connection.execute(
            text("update push_subscriptions set seen_at = now() - interval '91 days'")
        )
    await world.store.purge()
    assert await world.store.people() == []
