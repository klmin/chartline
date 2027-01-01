from typing import Any

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.push.push import Push
from app.push.store import PushStore, Topic
from tests.push.test_webpush import AUTH, THEIRS
from tests.user.test_data_api import app, guest, me, user_id

__all__ = ["app", "guest", "me"]

PUSH = "/api/me/push"
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


@pytest.fixture
def store(app: FastAPI, engine: AsyncEngine) -> PushStore:
    store = PushStore(engine)
    app.state.push = Push(store, "KEY")
    return store


async def body(client: AsyncClient, **changes: Any) -> dict[str, Any]:
    keys = {"p256dh": THEIRS, "auth": AUTH}
    return {"user_id": await user_id(client), "endpoint": ENDPOINT, "keys": keys} | changes


async def test_on_and_off(store: PushStore, me: AsyncClient) -> None:
    assert (await me.get(PUSH)).json() == {"public_key": "KEY"}
    assert (await me.put(PUSH, json=await body(me))).status_code == 204
    [person] = await store.people(Topic.PRICES)
    assert person.devices[0].target.endpoint == ENDPOINT

    assert (await me.post(f"{PUSH}/off", json={"endpoint": ENDPOINT})).status_code == 204
    assert await store.people(Topic.PRICES) == []


async def test_erasing_my_data_erases_the_browser(store: PushStore, me: AsyncClient) -> None:
    await me.put(PUSH, json=await body(me))
    await me.delete("/api/me", params={"user_id": await user_id(me)})
    assert await store.people(Topic.PRICES) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"endpoint": "https://10.0.0.1/"},
        {"endpoint": ENDPOINT + "\x01"},
        {"endpoint": ENDPOINT + "\x00"},
        {"endpoint": ENDPOINT + "한글"},
        {"keys": {"p256dh": "BBBB", "auth": AUTH}},
        {"keys": {"p256dh": THEIRS, "auth": "AAAA"}},
        {"keys": {"p256dh": THEIRS, "auth": "한글"}},
    ],
)
async def test_refuses_wrong_subscriptions(
    store: PushStore, me: AsyncClient, changes: dict[str, Any]
) -> None:
    response = await me.put(PUSH, json=await body(me, **changes))
    assert (response.status_code, response.json()) == (422, {"detail": "모양이 틀렸다"})


async def test_only_the_signed_in_person_from_this_site(
    store: PushStore, me: AsyncClient, guest: AsyncClient
) -> None:
    other = {"origin": "https://evil.example"}
    assert (await me.put(PUSH, json=await body(me), headers=other)).status_code == 403
    wrong = await body(me, user_id="00000000-0000-0000-0000-000000000000")
    assert (await me.put(PUSH, json=wrong)).status_code == 401
    del guest.headers["cookie"]
    assert (await guest.get(PUSH)).status_code == 401


async def test_off_without_a_key(app: FastAPI, me: AsyncClient) -> None:
    app.state.push = None
    assert (await me.get(PUSH)).status_code == 404


async def test_refuses_a_large_body(store: PushStore, guest: AsyncClient) -> None:
    for send, path in ((guest.put, PUSH), (guest.post, f"{PUSH}/off")):
        assert (await send(path, content=b" " * 10_000)).status_code == 413


async def test_chooses_what_to_get(store: PushStore, me: AsyncClient) -> None:
    await me.put(PUSH, json=await body(me, topics={"prices": False, "schedule": True}))
    assert await store.people(Topic.PRICES) == []
    assert len(await store.people(Topic.SCHEDULE)) == 1
