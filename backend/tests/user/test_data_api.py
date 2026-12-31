"""두 사람이 로그인해 저장한다. 세션과 적어 둔 것은 실제 PostgreSQL 에 둔다."""

import logging
from collections.abc import AsyncIterator
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.core.db import create_db_engine, transaction
from app.main import create_app
from app.user.auth import Auth
from app.user.auth_router import SESSION_COOKIE
from app.user.data import UserDataStore
from app.user.oidc import Identity
from app.user.schemas import BODY_BYTES
from app.user.sessions import SessionStore
from tests.user.fake_issuer import CLIENT_KEY, SITE, FakeIssuer

DATA = "/api/me/data"
EMPTY = {
    kind: {"value": None, "version": 0}
    for kind in ("watchlist", "my_prices", "holdings", "notes", "sales")
}
NOTES = {"AAPL": "비밀 메모"}


@pytest.fixture
def app(engine: AsyncEngine) -> FastAPI:
    app = create_app(Settings(_env_file=None))
    app.state.auth = Auth(
        FakeIssuer().client(), SessionStore(engine), UserDataStore(engine), CLIENT_KEY, SITE
    )
    return app


@pytest.fixture
async def guest(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app), base_url=SITE, headers={"origin": SITE}
    ) as client:
        yield client


async def log_in(app: FastAPI, client: AsyncClient, subject: str) -> None:
    token = await app.state.auth.sessions.sign_in(Identity("i", subject, "길동", None, "id-token"))
    client.headers["cookie"] = f"{SESSION_COOKIE}={token}"


@pytest.fixture
async def me(app: FastAPI, guest: AsyncClient) -> AsyncClient:
    await log_in(app, guest, "me")
    return guest


async def user_id(client: AsyncClient) -> str:
    user = (await client.get("/api/auth/me")).json()["user"]
    return user["id"] if user else str(uuid4())


async def erase(client: AsyncClient) -> Response:
    return await client.delete("/api/me", params={"user_id": await user_id(client)})


async def put(client: AsyncClient, kind: str, value: object, version: int = 0) -> Response:
    body = {"user_id": await user_id(client), "value": value, "version": version}
    return await client.put(f"{DATA}/{kind}", json=body)


async def save(client: AsyncClient, value: object, version: int = 0) -> Response:
    return await put(client, "notes", value, version)


async def test_save_and_read(me: AsyncClient) -> None:
    assert (await me.get(DATA)).json() == EMPTY

    first = await save(me, NOTES)
    second = await save(me, {}, 1)

    assert (first.status_code, first.json()) == (200, {"value": NOTES, "version": 1})
    assert (second.status_code, second.json()) == (200, {"value": {}, "version": 2})
    assert (await me.get(DATA)).json() == EMPTY | {"notes": {"value": {}, "version": 2}}


async def test_sending_again_is_a_conflict(me: AsyncClient) -> None:
    """응답을 받지 못해 다시 보내도 두 번 저장하지 않는다"""
    await save(me, NOTES)
    again = await save(me, NOTES)

    assert (again.status_code, again.json()) == (409, {"value": NOTES, "version": 1})


async def test_stored_fields_keep_their_names(me: AsyncClient) -> None:
    prices = {"AAPL": [{"price": 200, "memo": "목표", "from": 180}, {"price": 150, "memo": ""}]}

    await put(me, "my_prices", prices)

    assert (await me.get(DATA)).json()["my_prices"]["value"] == prices


async def test_other_people_are_untouched(app: FastAPI, me: AsyncClient) -> None:
    await save(me, NOTES)
    async with AsyncClient(
        transport=ASGITransport(app), base_url=SITE, headers={"origin": SITE}
    ) as other:
        await log_in(app, other, "other")
        assert (await other.get(DATA)).json() == EMPTY
        assert (await save(other, {}, 1)).json() == {"value": None, "version": 0}
        assert (await save(other, {"AAPL": "남"})).status_code == 200
        assert (await erase(other)).status_code == 204

    assert (await me.get(DATA)).json()["notes"] == {"value": NOTES, "version": 1}


async def test_deleting_removes_everything(me: AsyncClient, engine: AsyncEngine) -> None:
    await save(me, NOTES)

    response = await erase(me)

    assert response.status_code == 204
    assert response.headers["set-cookie"].startswith(f'{SESSION_COOKIE}=""')
    assert (await me.get(DATA)).status_code == 401
    async with transaction(engine) as connection:
        for table in ("users", "sessions", "user_data"):
            count = await connection.exec_driver_sql(f"select count(*) from {table}")
            assert count.scalar() == 0


async def test_same_person_after_deleting(app: FastAPI, me: AsyncClient) -> None:
    before = (await me.get("/api/auth/me")).json()["user"]["id"]
    await save(me, NOTES)
    await erase(me)

    await log_in(app, me, "me")

    assert (await me.get("/api/auth/me")).json()["user"]["id"] == before
    assert (await me.get(DATA)).json() == EMPTY


async def test_needs_login_and_our_origin(guest: AsyncClient, app: FastAPI) -> None:
    for response in (
        await guest.get(DATA),
        await save(guest, NOTES),
        await save(guest, "모양이 틀림"),
        await erase(guest),
    ):
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"

    await log_in(app, guest, "me")
    guest.headers["origin"] = "https://auth.klmin.dev"
    assert (await save(guest, NOTES)).status_code == 403
    assert (await erase(guest)).status_code == 403
    assert (await guest.get(DATA)).json() == EMPTY


@pytest.mark.parametrize(
    "body",
    [
        '{"user_id": "ID", "value": {"AAPL": 1, "SECRET": 1}, "version": 0}',
        '{"user_id": "ID", "value": {"AAPL": "SECRET"}, "version": -1}',
        '{"user_id": "ID", "value": {"AAPL": "SECRET"}, "version": 2147483648}',
        '{"user_id": "ID", "value": {"AAPL": "SECRET"}, "version": true}',
        '{"user_id": "ID", "value": {"AAPL": "SECRET"}}',
        '{"user_id": "ID", "value": {"AAPL": "SECRET"}, "version": 0, "SECRET": 1}',
        '{"user_id": "ID", "value": {"\\ud83d SECRET": ""}, "version": 0}',
        '{"user_id": "ID", "value": NaN, "version": 0, "SECRET": 1}',
        '{"value": "SECRET',
    ],
)
async def test_wrong_body_is_not_echoed(
    me: AsyncClient, body: str, caplog: pytest.LogCaptureFixture
) -> None:
    body = body.replace("ID", (await me.get("/api/auth/me")).json()["user"]["id"])
    with caplog.at_level(logging.DEBUG):
        response = await me.put(
            f"{DATA}/notes", content=body, headers={"content-type": "application/json"}
        )

    assert response.status_code == 422
    assert "SECRET" not in response.text + caplog.text
    assert response.headers["cache-control"] == "no-store"


async def test_account_changed_in_another_tab(me: AsyncClient) -> None:
    body = {"user_id": str(uuid4()), "value": NOTES, "version": 0}

    assert (await me.put(f"{DATA}/notes", json=body)).status_code == 401
    assert (await me.get(DATA)).json() == EMPTY
    await save(me, NOTES)
    assert (await me.delete("/api/me", params={"user_id": str(uuid4())})).status_code == 401
    assert (await me.get(DATA)).json()["notes"]["value"] == NOTES


async def test_unknown_kind(me: AsyncClient) -> None:
    response = await put(me, "other", [])
    assert response.status_code == 422


@pytest.mark.parametrize("chunked", [False, True])
async def test_huge_body_is_cut_off(me: AsyncClient, chunked: bool) -> None:
    read = 0

    async def chunks() -> AsyncIterator[bytes]:
        nonlocal read
        for _ in range(50):
            read += 1
            yield b" " * (BODY_BYTES // 10)

    response = await me.put(
        f"{DATA}/notes",
        content=chunks() if chunked else b" " * (BODY_BYTES + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert read < 15


async def test_database_down(app: FastAPI, me: AsyncClient) -> None:
    dead = create_db_engine("postgresql+psycopg://x@127.0.0.1:1/x")
    app.state.auth = replace(app.state.auth, data=UserDataStore(dead))

    for response in (await me.get(DATA), await save(me, NOTES), await erase(me)):
        assert response.status_code == 503
        assert "set-cookie" not in response.headers
