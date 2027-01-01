"""실제 PostgreSQL 로 동시에 저장할 때를 본다."""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import transaction
from app.user.data import NOTHING, UserDataStore
from app.user.schemas import Entry, Kind
from app.user.tables import User


@pytest.fixture
def store(engine: AsyncEngine) -> UserDataStore:
    return UserDataStore(engine)


@pytest.fixture
async def user_id(engine: AsyncEngine) -> UUID:
    user_id = uuid4()
    async with transaction(engine) as connection:
        await connection.execute(
            User.__table__.insert().values(id=user_id, issuer="i", subject="s", nickname="n")
        )
    return user_id


@pytest.mark.parametrize("saved_before", [0, 1])
async def test_only_one_of_many_devices_wins(
    store: UserDataStore, user_id: UUID, saved_before: int
) -> None:
    for version in range(saved_before):
        await store.save(user_id, Kind.NOTES, {"AAPL": "처음"}, version)

    results = await asyncio.gather(
        *(store.save(user_id, Kind.NOTES, {"AAPL": str(i)}, saved_before) for i in range(5))
    )

    now = (await store.read(user_id))[Kind.NOTES]
    assert [saved for saved, _ in results].count(True) == 1
    assert {entry.model_dump_json() for _, entry in results} == {now.model_dump_json()}
    assert now.version == saved_before + 1


async def test_loser_sees_what_was_committed_while_it_waited(
    engine: AsyncEngine, store: UserDataStore, user_id: UUID
) -> None:
    """먼저 온 저장이 끝나기를 기다렸다가 그 값을 받는다"""
    await store.save(user_id, Kind.NOTES, {"AAPL": "처음"}, 0)
    async with transaction(engine) as connection:
        await connection.exec_driver_sql(
            """update user_data set value = '{"AAPL": "먼저"}', version = 2"""
        )
        late = asyncio.create_task(store.save(user_id, Kind.NOTES, {"AAPL": "나중"}, 1))
        await asyncio.sleep(0.2)
        assert not late.done()

    assert await late == (False, Entry(value={"AAPL": "먼저"}, version=2))


async def test_version_ahead_of_the_server(store: UserDataStore, user_id: UUID) -> None:
    assert await store.save(user_id, Kind.NOTES, {}, 3) == (False, NOTHING)


async def test_numbers_come_back_exactly(store: UserDataStore, user_id: UUID) -> None:
    numbers = [0.1, 1e-12, 0.30000000000000004, 1.7976931348623157e308, 5e-324]

    await store.save(user_id, Kind.HOLDINGS, numbers, 0)

    value = (await store.read(user_id))[Kind.HOLDINGS].value
    assert [float(number) for number in value] == numbers
