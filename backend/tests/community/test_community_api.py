"""누가 무엇을 할 수 있고 무엇을 보이지 않는지. 저장은 가짜로 한다(DB 는 test_store.py)."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.community.community import Community, open_community
from app.community.rules import MissingError, Refusal, RefusedError
from app.community.store import Sort, Target
from app.core.config import Settings
from app.core.db import DbError
from app.main import create_app
from app.user.admins import Admins
from app.user.auth_router import SESSION_COOKIE
from app.user.sessions import SignedInUser

SITE = "https://chart.test"
ISSUER = "https://auth.test"
USERS = {
    "admin": SignedInUser(uuid4(), ISSUER, "boss", "관리자"),
    "me": SignedInUser(uuid4(), ISSUER, "me", "회원"),
    "you": SignedInUser(uuid4(), ISSUER, "you", "회원"),
}
ME = str(USERS["me"].id)
POST = {"user_id": ME, "title": "제목", "body": "글"}


def row(**changes: Any) -> SimpleNamespace:
    values = {
        "id": 7,
        "title": "제목",
        "body": "글",
        "symbol": None,
        "created_at": datetime(2027, 1, 1, tzinfo=UTC),
        "likes": 1,
        "dislikes": 2,
        "comments": 3,
        "views": 4,
        "rank": 7,
        "hidden": False,
        "deleted_at": None,
        "my_vote": 0,
        "author_id": USERS["me"].id,
        "nickname": "회원",
    }
    return SimpleNamespace(**values | changes)


class Site:
    def __init__(self, *, writable: bool = True) -> None:
        self.store = AsyncMock()
        self.moderation = AsyncMock()
        self.app = create_app(Settings(_env_file=None))
        sessions = SimpleNamespace(find=AsyncMock(side_effect=USERS.get))
        self.app.state.auth = SimpleNamespace(sessions=sessions, public_url=SITE)
        self.app.state.community = Community(
            self.store, self.moderation, Admins(ISSUER, frozenset({"boss"})), writable
        )

    def browser(self, session: str | None = None, origin: str = SITE) -> TestClient:
        cookies = {SESSION_COOKIE: session} if session else {}
        return TestClient(
            self.app,
            base_url=SITE,
            headers={"origin": origin},
            cookies=cookies,
            client=("203.0.113.9", 1),
        )


@pytest.fixture
def site() -> Site:
    return Site()


WRITES: list[tuple[str, str, dict[str, Any] | None]] = [
    ("POST", "/posts", POST),
    ("POST", "/posts/7/comments", {"user_id": ME, "body": "댓글"}),
    ("PUT", "/posts/7/vote", {"user_id": ME, "value": 1}),
    ("POST", "/posts/7/reports", {"user_id": ME, "reason": "spam"}),
    ("POST", "/comments/7/reports", {"user_id": ME, "reason": "spam"}),
    ("DELETE", f"/posts/7?user_id={ME}", None),
    ("DELETE", f"/comments/7?user_id={ME}", None),
]


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
def test_writing_needs_a_member_on_this_site(
    site: Site, method: str, path: str, body: dict[str, Any] | None
) -> None:
    url = f"/api/community{path}"

    assert site.browser().request(method, url, json=body).status_code == 401
    assert (
        site.browser("me", "https://evil.test").request(method, url, json=body).status_code == 403
    )
    assert not site.store.mock_calls


def test_writes(site: Site) -> None:
    site.store.write_post.return_value = 9
    site.store.write_comment.return_value = 5
    site.store.vote.return_value = (3, 1)
    me = site.browser("me")

    posted = me.post("/api/community/posts", json=POST | {"symbol": "brk-b"})
    commented = me.post("/api/community/posts/9/comments", json={"user_id": ME, "body": " 댓글 "})
    voted = me.put("/api/community/posts/9/vote", json={"user_id": ME, "value": -1})

    assert (posted.status_code, posted.json()) == (201, {"id": 9})
    assert (commented.status_code, commented.json()) == (201, {"id": 5})
    assert voted.json() == {"likes": 3, "dislikes": 1, "my_vote": -1}
    site.store.write_post.assert_awaited_once_with(USERS["me"].id, "제목", "글", "BRK-B")
    site.store.write_comment.assert_awaited_once_with(USERS["me"].id, 9, "댓글")


@pytest.mark.parametrize(
    "body",
    [
        {"title": " "},
        {"title": "가" * 101},
        {"body": "널\x00"},
        {"symbol": "<script>"},
        {"html": "x"},
    ],
)
def test_rejects_odd_posts_without_echo(site: Site, body: dict[str, str]) -> None:
    response = site.browser("me").post("/api/community/posts", json=POST | body)

    assert (response.status_code, response.json()) == (422, {"detail": "모양이 틀렸다"})


def test_rejects_broken_surrogate(site: Site) -> None:
    body = json.dumps(POST).replace('"body": "', '"body": "\\ud800')

    response = site.browser("me").post(
        "/api/community/posts", content=body, headers={"content-type": "application/json"}
    )

    assert response.status_code == 422


def test_longest_post_fits_in_the_body_limit(site: Site) -> None:
    site.store.write_post.return_value = 1

    response = site.browser("me").post("/api/community/posts", json=POST | {"body": "👍" * 5000})

    assert response.status_code == 201


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
def test_other_account_in_another_tab(
    site: Site, method: str, path: str, body: dict[str, Any] | None
) -> None:
    """화면에는 me 가 보이는데 쿠키는 you 다"""
    response = site.browser("you").request(method, f"/api/community{path}", json=body)

    assert response.status_code == 401
    assert not site.store.mock_calls


def test_too_fast(site: Site) -> None:
    site.store.write_post.return_value = 1
    me = site.browser("me")
    me.post("/api/community/posts", json=POST)

    response = me.post("/api/community/posts", json=POST)

    assert (response.status_code, response.json()) == (429, {"detail": "too_fast"})


@pytest.mark.parametrize(
    ("error", "status"),
    [(MissingError(), 404), (RefusedError(Refusal.BANNED), 403), (DbError("down"), 503)],
)
def test_store_errors(site: Site, error: Exception, status: int) -> None:
    site.store.vote.side_effect = error

    response = site.browser("me").put(
        "/api/community/posts/7/vote", json={"user_id": ME, "value": 1}
    )

    assert response.status_code == status


def test_read_only(site: Site) -> None:
    site = Site(writable=False)
    site.store.post.return_value = row()
    me = site.browser("me")

    assert me.get("/api/community").json() == {"enabled": True, "writable": False}
    assert me.get("/api/community/posts/7").status_code == 200
    assert [me.request(m, f"/api/community{p}", json=b).status_code for m, p, b in WRITES] == [
        *(403, 403, 403),
        *(204, 204, 204, 204),
    ]


def test_list_has_no_member_number(site: Site) -> None:
    site.store.posts.return_value = [row(), row(id=6, author_id=USERS["you"].id)]

    response = site.browser().get("/api/community/posts", params={"symbol": "aapl"})

    first, second = response.json()["items"]
    assert first["author"]["nickname"] == second["author"]["nickname"]
    assert first["author"]["hues"] != second["author"]["hues"]
    assert ME not in response.text
    assert "author_id" not in response.text
    assert response.json()["next_cursor"] is None
    site.store.posts.assert_awaited_once_with(Sort.LATEST, 21, "AAPL", None)


def test_list_pages(site: Site) -> None:
    site.store.posts.return_value = [row(id=i, rank=i * 2) for i in range(30, 9, -1)]
    browser = site.browser()

    page = browser.get("/api/community/posts", params={"sort": "likes"}).json()
    browser.get("/api/community/posts", params={"sort": "likes", "cursor": page["next_cursor"]})

    assert (len(page["items"]), page["next_cursor"]) == (20, "22.11")
    assert site.store.posts.await_args.args == (Sort.LIKES, 21, None, (22, 11))
    for odd in ("1", "a.b", "1.", "-1.2", "1" * 19 + ".1"):
        assert browser.get("/api/community/posts", params={"cursor": odd}).status_code == 422


@pytest.mark.parametrize(
    ("changes", "state"),
    [({"hidden": True}, "hidden"), ({"deleted_at": datetime(2027, 1, 2, tzinfo=UTC)}, "deleted")],
)
def test_hides_content(site: Site, changes: dict[str, Any], state: str) -> None:
    site.store.post.return_value = row(title="비밀", body="비밀", **changes)

    response = site.browser("me").get("/api/community/posts/7")

    assert (response.json()["state"], response.json()["post"]) == (state, None)
    assert "비밀" not in response.text
    assert response.json()["can_delete"] == (state == "hidden")


@pytest.mark.parametrize(
    ("session", "mine", "can_delete"),
    [(None, False, False), ("you", False, False), ("me", True, True), ("admin", False, True)],
)
def test_who_can_delete(site: Site, session: str | None, mine: bool, can_delete: bool) -> None:
    site.store.post.return_value = row()
    site.store.comments.return_value = [row(), row(id=8, hidden=True, body="비밀")]
    browser = site.browser(session)

    post = browser.get("/api/community/posts/7").json()
    [shown, hidden] = browser.get("/api/community/posts/7/comments").json()["items"]

    assert (post["mine"], post["can_delete"]) == (mine, can_delete)
    assert (shown["mine"], shown["can_delete"]) == (mine, can_delete)
    assert (hidden["author"], hidden["body"]) == (None, None)


def test_admin_deletes_anything(site: Site) -> None:
    site.browser("me").delete(f"/api/community/posts/7?user_id={ME}")
    admin = USERS["admin"].id
    site.browser("admin").delete(f"/api/community/comments/8?user_id={admin}")

    assert [call.args for call in site.store.remove.await_args_list] == [
        (Target.POST, 7, USERS["me"].id),
        (Target.COMMENT, 8, None),
    ]


def test_a_missing_post_takes_no_room(site: Site) -> None:
    site.store.add_view.return_value = False

    site.browser().post("/api/community/posts/999/view")

    assert site.app.state.community.views._seen == set()


def test_counts_views_once(site: Site) -> None:
    site.store.add_view.return_value = True
    browser = site.browser()

    assert [browser.post("/api/community/posts/7/view").status_code for _ in range(2)] == [204, 204]

    site.store.add_view.assert_awaited_once_with(7)


ADMIN = [
    ("GET", "/reports", None),
    ("POST", "/posts/7", {"remove": True, "ban": True}),
    ("GET", "/bans", None),
    ("DELETE", f"/bans/{ME}", None),
]


@pytest.mark.parametrize(("method", "path", "body"), ADMIN)
def test_admin_only(site: Site, method: str, path: str, body: dict[str, Any] | None) -> None:
    site.moderation.reported.return_value = []
    site.moderation.bans.return_value = []
    url = f"/api/admin/community{path}"

    for session in (None, "me"):
        response = site.browser(session).request(method, url, json=body)
        assert (response.status_code, response.json()) == (404, {"detail": "Not Found"})
        assert response.headers["cache-control"] == "no-store"
    assert not site.moderation.mock_calls
    assert site.browser("admin").request(method, url, json=body).is_success
    assert len(site.moderation.mock_calls) == 1


async def test_off_by_default(site: Site) -> None:
    url = "postgresql+psycopg://u:p@127.0.0.1:1/d"
    async with open_community(Settings(_env_file=None, database_url=url)) as community:
        assert community is None
    site.app.state.community = None
    browser = site.browser("me")

    assert browser.get("/api/community").json() == {"enabled": False, "writable": False}
    assert browser.get("/api/community/posts").status_code == 404
    assert browser.post("/api/community/posts", json=POST).status_code == 404
