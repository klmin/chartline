"""실제 PostgreSQL 로 세션을 본다."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import create_db_engine
from app.user.oidc import Identity, LogoutNotice
from app.user.sessions import SessionStore
from app.user.tables import Session, User


class Clock:
    now = datetime(2027, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def identity(subject: str = "s", sid: str | None = "sid", nickname: str = "길동") -> Identity:
    return Identity("i", subject, nickname, sid, id_token=f"token-{sid}")


@pytest.fixture
async def engine(alembic: Config, database_url: str) -> AsyncIterator[AsyncEngine]:
    # env.py 는 동기로 돈다. 도는 이벤트 루프를 쓰지 않아 여기서 불러도 된다
    command.upgrade(alembic, "head")
    engine = create_db_engine(database_url)
    yield engine
    await engine.dispose()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(engine: AsyncEngine, clock: Clock) -> SessionStore:
    return SessionStore(engine, clock)


async def test_same_person_keeps_one_account(store: SessionStore) -> None:
    first = await store.find(await store.sign_in(identity()))
    second = await store.find(await store.sign_in(identity(nickname="새 이름")))
    other = await store.find(await store.sign_in(identity("other")))

    assert first
    assert second
    assert other
    assert first.id == second.id != other.id
    assert second.nickname == "새 이름"


async def test_unknown_token(store: SessionStore) -> None:
    assert await store.find("nope") is None
    assert await store.sign_out("nope") is None


async def test_stores_only_the_hash(store: SessionStore, engine: AsyncEngine) -> None:
    token = await store.sign_in(identity())

    async with engine.connect() as connection:
        saved = await connection.scalar(select(Session.token_hash))
    assert saved != token.encode()
    assert len(saved or b"") == 32


async def test_ends_after_seven_days(
    store: SessionStore, engine: AsyncEngine, clock: Clock
) -> None:
    token = await store.sign_in(identity())
    clock.now += timedelta(days=7, seconds=-1)
    assert await store.find(token)

    clock.now += timedelta(seconds=1)
    assert await store.find(token) is None

    await store.sign_in(identity("other"))  # 끝난 것을 치운다
    async with engine.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(Session)) == 1
        assert await connection.scalar(select(func.count()).select_from(User)) == 2


async def test_replaces_the_old_session(store: SessionStore) -> None:
    old = await store.sign_in(identity())
    new = await store.sign_in(identity(), replaces=old)

    assert await store.find(old) is None
    assert await store.find(new)


async def test_sign_out_ends_only_this_browser(store: SessionStore) -> None:
    here, there = await store.sign_in(identity(sid="a")), await store.sign_in(identity(sid="b"))

    assert await store.sign_out(here) == "token-a"

    assert await store.find(here) is None
    assert await store.find(there)


@pytest.mark.parametrize(
    ("notice", "left"),
    [
        (LogoutNotice("i", "s", "a"), {"s-b", "other"}),
        (LogoutNotice("i", None, "a"), {"s-b", "other"}),
        (LogoutNotice("i", "s", None), {"other"}),
        (LogoutNotice("i", "other", "a"), {"s-a", "s-b", "other"}),
        (LogoutNotice("elsewhere", "s", None), {"s-a", "s-b", "other"}),
    ],
)
async def test_revoke(store: SessionStore, notice: LogoutNotice, left: set[str]) -> None:
    tokens = {
        "s-a": await store.sign_in(identity(sid="a")),
        "s-b": await store.sign_in(identity(sid="b")),
        "other": await store.sign_in(identity("other", sid="c")),
    }

    await store.revoke(notice)

    assert {name for name, token in tokens.items() if await store.find(token)} == left
