"""실제 PostgreSQL 로 방문을 세고 지운다."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import DbError, create_db_engine
from app.visit import store as module
from app.visit.store import Kind, Visit, VisitStore
from app.visit.tables import VisitCount, VisitDay, VisitLog, VisitorHash

TODAY = date(2027, 1, 10)
VISIT = Visit("203.0.113.1", "Chrome", "/chart", "AAPL", "google.com", "KR", "PC", "크롬")
MOVED = replace(VISIT, path="/", symbol=None, source=None)


class Clock:
    now = datetime(2027, 1, 10, 3, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
async def engine(alembic: Config, database_url: str) -> AsyncIterator[AsyncEngine]:
    command.upgrade(alembic, "head")
    engine = create_db_engine(database_url)
    yield engine
    await engine.dispose()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(engine: AsyncEngine, clock: Clock) -> VisitStore:
    return VisitStore(engine, clock)


async def rows(engine: AsyncEngine, table: type) -> list[tuple[object, ...]]:
    async with engine.connect() as connection:
        return [tuple(row) for row in await connection.execute(select(table.__table__))]


async def test_counts_a_person_once_a_day(store: VisitStore, clock: Clock) -> None:
    await store.record(VISIT)
    await store.record(MOVED)
    await store.record(replace(MOVED, ip="203.0.113.2", country="US"))
    clock.now += timedelta(days=1)
    await store.record(MOVED)
    await store.flush()

    stats = await store.stats(3)

    assert stats.days == [
        (TODAY - timedelta(days=1), 0, 0),
        (TODAY, 2, 3),
        (TODAY + timedelta(days=1), 1, 1),
    ]
    assert stats.top == {
        Kind.SOURCE: [("google.com", 1)],
        Kind.PATH: [("/", 3), ("/chart", 1)],
        Kind.SYMBOL: [("AAPL", 1)],
        Kind.COUNTRY: [("KR", 2), ("US", 1)],
        Kind.DEVICE: [("PC", 3)],
        Kind.BROWSER: [("크롬", 3)],
    }
    assert (await store.stats(1)).top[Kind.SYMBOL] == []


async def test_day_changes_at_midnight_in_seoul(store: VisitStore, clock: Clock) -> None:
    clock.now = datetime(2027, 1, 10, 14, 59, tzinfo=UTC)
    await store.record(VISIT)
    clock.now = datetime(2027, 1, 10, 15, 0, tzinfo=UTC)
    await store.record(VISIT)

    assert (await store.stats(2)).days == [(TODAY, 1, 1), (TODAY + timedelta(days=1), 1, 1)]


async def test_together(store: VisitStore) -> None:
    await asyncio.gather(*(store.record(VISIT) for _ in range(10)))

    assert (await store.stats(1)).days == [(TODAY, 1, 10)]


async def test_shows_only_the_top(store: VisitStore) -> None:
    for i in range(module.TOP + 2):
        await store.record(replace(VISIT, symbol=f"S{i:02}"))
    await store.record(replace(VISIT, symbol="S11"))
    await store.flush()

    symbols = (await store.stats(1)).top[Kind.SYMBOL]

    assert symbols[:2] == [("S11", 2), ("S00", 1)]
    assert len(symbols) == module.TOP


async def test_ip_and_symbol_are_kept_apart(store: VisitStore, engine: AsyncEngine) -> None:
    await store.record(VISIT)
    await store.flush()
    await store.record(replace(VISIT, symbol="MSFT"))
    await store.flush()

    # 한 트랜잭션에 쓴 행은 xmin 이 같다. 화면은 접속 기록에도 있어 이어져도 된다
    same = literal_column("visit_counts.xmin") == literal_column("visit_logs.xmin")
    query = select(VisitCount.kind, func.count()).join(VisitLog, same).group_by(VisitCount.kind)
    async with engine.connect() as connection:
        linked = {row.kind for row in await connection.execute(query)}
    assert Kind.PATH in linked
    assert Kind.SYMBOL not in linked

    assert "AAPL" not in str(await rows(engine, VisitLog))
    for table in (VisitDay, VisitCount, VisitorHash):
        assert VISIT.ip not in str(await rows(engine, table))


async def test_stops_at_the_daily_limit(
    store: VisitStore, engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "DAILY_LIMIT", 2)
    for i in range(4):
        await store.record(replace(VISIT, ip=f"203.0.113.{i}", source=f"s{i}"))

    assert (await store.stats(1)).days == [(TODAY, 2, 2)]
    assert len(await rows(engine, VisitLog)) == 2
    assert len(await rows(engine, VisitorHash)) == 2


async def test_one_address_cannot_use_up_the_day(
    store: VisitStore, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "DAILY_LIMIT_PER_IP", 2)
    for i in range(4):
        await store.record(replace(VISIT, user_agent=f"{i}"))
    await store.record(replace(VISIT, ip="203.0.113.2"))
    assert (await store.stats(1)).days == [(TODAY, 3, 3)]

    clock.now += timedelta(days=1)
    await store.record(VISIT)
    assert (await store.stats(1)).days == [(TODAY + timedelta(days=1), 1, 1)]


async def test_one_address_at_once(store: VisitStore, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "DAILY_LIMIT_PER_IP", 2)
    await asyncio.gather(*(store.record(VISIT) for _ in range(5)))
    assert (await store.stats(1)).days == [(TODAY, 1, 2)]


async def test_uncounted_visits_do_not_use_up_the_address(
    store: VisitStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "DAILY_LIMIT_PER_IP", 1)
    with monkeypatch.context() as broken:
        broken.setattr(module, "_add", AsyncMock(side_effect=DbError("down")))
        with pytest.raises(DbError):
            await store.record(VISIT)
    await store.record(replace(VISIT, ip="203.0.113.2"))
    with monkeypatch.context() as full:
        full.setattr(module, "DAILY_LIMIT", 1)
        await store.record(VISIT)
    await store.record(VISIT)
    assert (await store.stats(1)).days == [(TODAY, 2, 2)]


async def test_folds_too_many_keys(store: VisitStore, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "DAILY_KEYS", 2)
    for i in (0, 1, 2, 3, 0):
        await store.record(replace(VISIT, symbol=f"S{i}", source=f"s{i}"))
    await store.flush()
    for i in (4, 5, 1):  # 새 종목이 먼저 와도 이미 쓴 종목은 그대로 센다
        await store.record(replace(VISIT, symbol=f"S{i}", source=None))
    await store.flush()

    top = (await store.stats(1)).top
    assert top[Kind.SOURCE] == [("s0", 2), (module.OTHER, 2), ("s1", 1)]
    assert top[Kind.SYMBOL] == [(module.OTHER, 4), ("S0", 2), ("S1", 2)]


async def test_keeps_symbols_until_written(
    store: VisitStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    await store.record(VISIT)
    with monkeypatch.context() as broken:
        broken.setattr(module, "_add", AsyncMock(side_effect=DbError("down")))
        with pytest.raises(DbError):
            await store.flush()
    await store.flush()
    await store.flush()

    assert (await store.stats(1)).top[Kind.SYMBOL] == [("AAPL", 1)]


async def test_drops_a_visit_that_crossed_midnight(
    store: VisitStore, engine: AsyncEngine, clock: Clock
) -> None:
    """어제로 세려던 방문이 소금을 비운 뒤에 왔다"""
    await store.record(VISIT)
    clock.now += timedelta(days=1)
    await store.purge()
    clock.now -= timedelta(days=1)
    await store.record(replace(VISIT, ip="203.0.113.2"))

    assert (await store.stats(1)).days == [(TODAY, 1, 1)]
    assert await rows(engine, VisitorHash) == []
    assert len(await rows(engine, VisitLog)) == 1


async def test_logs_page_by_page(store: VisitStore) -> None:
    for i in range(5):
        await store.record(replace(VISIT, ip=f"203.0.113.{i}"))

    first = list(await store.logs(2))
    second = list(await store.logs(2, before=first[-1].id))

    assert [str(row.ip) for row in first + second] == [f"203.0.113.{i}" for i in (4, 3, 2, 1)]


async def test_purges_what_is_due(store: VisitStore, engine: AsyncEngine, clock: Clock) -> None:
    await store.record(VISIT)
    await store.purge()
    assert len(await rows(engine, VisitorHash)) == 1  # 오늘 것은 둔다

    clock.now += timedelta(days=1)
    await store.record(VISIT)
    await store.flush()
    await store.purge()
    salts = {row[0]: row[1] for row in await rows(engine, VisitDay)}
    assert salts[TODAY] == b""
    assert len(salts[TODAY + timedelta(days=1)]) == 16
    assert [row[0] for row in await rows(engine, VisitorHash)] == [TODAY + timedelta(days=1)]
    assert len(await rows(engine, VisitLog)) == 2

    clock.now += timedelta(days=29, seconds=1)
    await store.purge()
    assert len(await rows(engine, VisitLog)) == 1

    clock.now += timedelta(days=400)
    await store.purge()
    assert await rows(engine, VisitCount) == []
    assert len(await rows(engine, VisitDay)) == 2  # 하루의 합계는 남는다
