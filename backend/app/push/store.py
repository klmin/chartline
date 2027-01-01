"""알림을 받을 기기를 적고, 그 사람들이 적어 둔 것을 읽는다(ADR 0053, 0061)."""

from dataclasses import asdict, dataclass, field
from datetime import timedelta
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import ARRAY, Text, cast, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import transaction
from app.push.webpush import Target
from app.user.schemas import Kind
from app.user.tables import PushSubscription, Session, UserData

DEVICES_MAX = 10  # 한 사람이 켤 수 있는 기기. 넘으면 오래 쓰지 않은 것부터 지운다
UNSEEN = timedelta(days=90)


class Topic(StrEnum):
    """기기마다 켜는 것. 값은 표의 칸 이름이다"""

    PRICES = "prices"
    SCHEDULE = "schedule"


@dataclass(frozen=True)
class Topics:
    prices: bool
    schedule: bool


@dataclass(frozen=True)
class Device:
    target: Target
    waiting: list[str]
    told: list[str] = field(default_factory=list)


@dataclass
class Person:
    id: UUID
    devices: list[Device] = field(default_factory=list)
    prices: dict[str, Any] = field(default_factory=dict)
    version: int = 0
    watchlist: list[Any] = field(default_factory=list)
    holdings: list[Any] = field(default_factory=list)


class PushStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def add(
        self, user_id: UUID, sid: str | None, target: Target, topics: Topics | None = None
    ) -> bool:
        """topics 가 없으면 전에 고른 것을 둔다. 그사이 로그인이 끝났으면 False. 이미 이 사람의 것이면 다녀간 때만 고친다. 다른 사람의 것이었으면 처음부터 다시 기다린다"""
        chosen = asdict(topics) if topics else {}
        new = insert(PushSubscription).values(
            endpoint=target.endpoint,
            user_id=user_id,
            sid=sid,
            p256dh=target.p256dh,
            auth=target.auth,
            waiting=[],
            **chosen,
        )
        # 가격을 끈 동안 닿은 것은 다시 켰을 때 보내지 않는다
        forget: dict[str, Any] = {"waiting": []} if topics and not topics.prices else {}
        mine = (PushSubscription.user_id == user_id) & (PushSubscription.auth == target.auth)
        kept = (
            select(PushSubscription.endpoint)
            .where(PushSubscription.user_id == user_id)
            .order_by(PushSubscription.seen_at.desc())
            .limit(DEVICES_MAX)
        )
        # 잠가 두면 인증 서버의 로그아웃(SessionStore.revoke)이 기다렸다가 이 등록까지 지운다
        signed_in = (
            select(Session.user_id)
            .where(Session.user_id == user_id, Session.sid.is_not_distinct_from(sid))
            .limit(1)
            .with_for_update(read=True)
        )
        async with transaction(self._engine) as connection:
            if await connection.scalar(signed_in) is None:
                return False
            await connection.execute(
                delete(PushSubscription).where(PushSubscription.endpoint == target.endpoint, ~mine)
            )
            await connection.execute(
                new.on_conflict_do_update(
                    index_elements=[PushSubscription.endpoint],
                    set_={"seen_at": func.now(), "sid": sid, **chosen, **forget},
                )
            )
            await connection.execute(
                delete(PushSubscription).where(
                    PushSubscription.user_id == user_id, PushSubscription.endpoint.not_in(kept)
                )
            )
        return True

    async def remove(self, endpoint: str, user_id: UUID | None = None) -> None:
        query = delete(PushSubscription).where(PushSubscription.endpoint == endpoint)
        if user_id is not None:
            query = query.where(PushSubscription.user_id == user_id)
        async with transaction(self._engine) as connection:
            await connection.execute(query)

    async def purge(self) -> None:
        """오래 오지 않은 사람의 기기를 지운다"""
        old = PushSubscription.seen_at < func.now() - UNSEEN
        async with transaction(self._engine) as connection:
            await connection.execute(delete(PushSubscription).where(old))

    async def people(self, topic: Topic) -> list[Person]:
        """topic 을 켠 사람과 그 기기, 그가 적어 둔 것"""
        on = getattr(PushSubscription, topic).is_(True)
        kinds = [Kind.MY_PRICES, Kind.WATCHLIST, Kind.HOLDINGS]
        people: dict[UUID, Person] = {}
        async with transaction(self._engine) as connection:
            for row in await connection.execute(
                select(PushSubscription).where(on).order_by(PushSubscription.user_id)
            ):
                person = people.setdefault(row.user_id, Person(row.user_id))
                target = Target(row.endpoint, row.p256dh, row.auth)
                person.devices.append(Device(target, row.waiting, row.told))
            for saved in await connection.execute(
                select(UserData.user_id, UserData.kind, UserData.value, UserData.version).where(
                    UserData.user_id.in_(select(PushSubscription.user_id).where(on)),
                    UserData.kind.in_(kinds),
                )
            ):
                if (owner := people.get(saved.user_id)) is None:  # 방금 켰다
                    continue
                if saved.kind == Kind.MY_PRICES:
                    owner.prices, owner.version = saved.value, saved.version
                elif saved.kind == Kind.WATCHLIST:
                    owner.watchlist = saved.value
                else:
                    owner.holdings = saved.value
        return list(people.values())

    async def wait_for(self, device: Device, waiting: list[str]) -> bool:
        return await self._swap(device, Topic.PRICES, "waiting", waiting)

    async def tell(self, device: Device, told: list[str]) -> bool:
        return await self._swap(device, Topic.SCHEDULE, "told", told)

    async def untell(self, device: Device, keys: list[str]) -> None:
        """보내지 못한 것만 뺀다. 그사이 다른 것을 알렸어도 그것은 남는다"""
        told = PushSubscription.told.op("-")(cast(keys, ARRAY(Text)))
        query = update(PushSubscription).where(PushSubscription.endpoint == device.target.endpoint)
        async with transaction(self._engine) as connection:
            await connection.execute(query.values(told=told))

    async def _swap(
        self, device: Device, topic: Topic, name: Literal["waiting", "told"], value: list[str]
    ) -> bool:
        """아직 켜져 있고 읽었던 그대로일 때만 바꾼다. 앱이 둘이면 하나만 True 를 받아 보낸다"""
        query = (
            update(PushSubscription)
            .where(
                PushSubscription.endpoint == device.target.endpoint,
                getattr(PushSubscription, topic).is_(True),
                getattr(PushSubscription, name) == getattr(device, name),
            )
            .values({name: value})
            .returning(PushSubscription.endpoint)
        )
        async with transaction(self._engine) as connection:
            return await connection.scalar(query) is not None
