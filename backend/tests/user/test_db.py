import asyncio
import time

import httpx2
import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.core.db import DbError, create_db_engine, transaction
from app.user.auth import create_http, open_auth


async def test_error_does_not_carry_values(database_url: str) -> None:
    engine = create_db_engine(database_url)
    with pytest.raises(DbError) as caught:
        async with transaction(engine) as connection:
            await connection.execute(text("select cast(:v as int)"), {"v": "secret"})
    await engine.dispose()

    assert str(caught.value) == "DataError"
    assert caught.value.__suppress_context__


async def test_slow_query_is_cut(database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.db.STATEMENT_SECONDS", 1)
    engine = create_db_engine(database_url)
    with pytest.raises(DbError, match="OperationalError"):
        async with transaction(engine) as connection:
            await connection.execute(text("select pg_sleep(5)"))
    await engine.dispose()


async def test_silent_database_is_cut() -> None:
    """접속은 받고 답하지 않는다"""

    async def hang(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.read()
        writer.close()

    server = await asyncio.start_server(hang, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    engine = create_db_engine(f"postgresql+psycopg://u:p@127.0.0.1:{port}/d")
    started = time.monotonic()
    with pytest.raises(DbError):
        async with transaction(engine, seconds=0.2):
            pass
    assert time.monotonic() - started < 2
    await engine.dispose()
    server.close()


async def test_blank_settings_turn_login_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/d")
    monkeypatch.setenv("AUTH_PRIVATE_KEY", "")

    async with open_auth(Settings(_env_file=None)) as auth:
        assert auth is None


async def test_does_not_keep_cookies_of_the_issuer() -> None:
    seen: list[str | None] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request.headers.get("cookie"))
        return httpx2.Response(200, headers={"set-cookie": "AUTH_SESSION=someone; Path=/"})

    async with create_http(1, httpx2.MockTransport(answer)) as http:
        await http.get("https://auth.test/")
        await http.get("https://auth.test/")
    assert seen == [None, None]
