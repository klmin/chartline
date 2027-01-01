"""방문 신호를 받는 규칙과 관리자만 보는 것. 저장은 메모리에 한다(DB 는 test_store.py)."""

import re
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core.config import Settings
from app.core.db import DbError
from app.main import create_app
from app.public import create_public_app
from app.user.admins import Admins
from app.user.auth_router import SESSION_COOKIE
from app.user.sessions import SignedInUser
from app.visit.store import Stats, Visit
from app.visit.visits import Visits, open_visits

SITE = "https://chart.test"
ISSUER = "https://auth.test"
CHROME = "Mozilla/5.0 (Windows NT 10.0) Chrome/140.0.0.0 Safari/537.36"
IP = "203.0.113.9"
ADMIN_PATHS = ("/api/admin/visits", "/api/admin/visit-logs", "/api/admin/visits?days=x")
LOAD_BALANCER = Path(__file__).parents[3] / "deploy/gcp/load_balancer.tf"

USERS = {
    "admin": SignedInUser(uuid4(), ISSUER, "me", "관리자"),
    "member": SignedInUser(uuid4(), ISSUER, "someone", "회원"),
    "elsewhere": SignedInUser(uuid4(), "https://other.test", "me", "번호만 같은 사람"),
}


class MemorySessions:
    async def find(self, token: str) -> SignedInUser | None:
        return USERS.get(token)


class MemoryStore:
    def __init__(self) -> None:
        self.saved: list[Visit] = []
        self.down = False

    async def record(self, visit: Visit) -> None:
        if self.down:
            raise DbError("down")
        self.saved.append(visit)

    async def stats(self, days: int) -> Stats:
        return Stats([], {})

    async def logs(self, limit: int, before: int | None = None) -> list[object]:
        """1번부터 60번까지 있다"""
        newest = before - 1 if before else 60
        return [
            SimpleNamespace(
                id=i,
                at=datetime(2027, 1, 1, tzinfo=UTC),
                ip=ip_address(IP),
                path="/",
                source=None,
                country="KR",
                device="PC",
                browser="크롬",
            )
            for i in range(newest, max(newest - limit, 0), -1)
        ]


class Site:
    def __init__(self) -> None:
        self.store = MemoryStore()
        self.app: FastAPI = create_app(Settings(_env_file=None))
        # lifespan 을 켜지 않아 외부를 부르지 않는다
        self.app.state.auth = SimpleNamespace(sessions=MemorySessions(), public_url=SITE)
        self.app.state.visits = Visits(self.store, Admins(ISSUER, frozenset({"me"})))

    def browser(self, session: str | None = None) -> TestClient:
        cookies = {SESSION_COOKIE: session} if session else {}
        headers = {"origin": SITE, "user-agent": CHROME}
        return TestClient(self.app, base_url=SITE, headers=headers, cookies=cookies, client=(IP, 1))


@pytest.fixture
def site() -> Site:
    return Site()


def test_records_what_the_page_sends(site: Site) -> None:
    body = {"path": "/chart", "symbol": "aapl", "source": "google.com"}

    response = site.browser().post(
        "/api/visits", json=body, headers={"x-client-region": "KR", "referer": f"{SITE}/chart"}
    )

    assert (response.status_code, response.content) == (204, b"")
    assert site.store.saved == [
        Visit(IP, CHROME, "/chart", "AAPL", "google.com", "KR", "PC", "크롬")
    ]


@pytest.mark.parametrize("region", ["", "K", "KOR", "<>", "한국".encode()])
def test_unknown_country(site: Site, region: str) -> None:
    site.browser().post("/api/visits", json={"path": "/"}, headers={"x-client-region": region})

    assert [visit.country for visit in site.store.saved] == ["ZZ"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"path": "/", "symbol": "<script>"},
        {"path": "/", "source": "https://google.com/search?q=secret"},
        {"path": "/", "source": ""},
        {"path": "/", "ip": "198.51.100.1"},
    ],
)
def test_rejects_odd_values(site: Site, body: dict[str, str]) -> None:
    assert site.browser().post("/api/visits", json=body).status_code == 422
    assert not site.store.saved


@pytest.mark.parametrize("path", ["/wp-login.php", "/chart?code=AAPL", "chart", 1])
def test_unknown_page_is_other(site: Site, path: object) -> None:
    site.browser().post("/api/visits", json={"path": path})

    assert [visit.path for visit in site.store.saved] == ["기타"]


def test_rejects_large_body(site: Site) -> None:
    body = {"path": "/", "source": "a" * 2000}

    assert site.browser().post("/api/visits", json=body).status_code == 413


@pytest.mark.parametrize("origin", ["", "null", "https://evil.test", f"{SITE}.evil.test"])
def test_rejects_other_sites(site: Site, origin: str) -> None:
    response = site.browser().post("/api/visits", json={"path": "/"}, headers={"origin": origin})

    assert response.status_code == 403
    assert not site.store.saved


def test_does_not_count_bots_and_the_admin(site: Site) -> None:
    bot = site.browser().post(
        "/api/visits", json={"path": "/"}, headers={"user-agent": "Googlebot"}
    )
    admin = site.browser("admin").post("/api/visits", json={"path": "/"})
    assert (bot.status_code, admin.status_code) == (204, 204)
    assert not site.store.saved

    site.browser("member").post("/api/visits", json={"path": "/"})
    assert len(site.store.saved) == 1


def test_database_down(site: Site) -> None:
    site.store.down = True

    assert site.browser().post("/api/visits", json={"path": "/"}).status_code == 503


def test_ignores_forged_address(site: Site) -> None:
    """앱은 연결한 쪽의 주소만 본다"""
    site.browser().post(
        "/api/visits", json={"path": "/"}, headers={"x-forwarded-for": "198.51.100.1"}
    )

    assert [visit.ip for visit in site.store.saved] == [IP]


def test_load_balancer_overwrites_forged_headers(site: Site) -> None:
    """공개 서버의 uvicorn 은 X-Forwarded-For 를 믿는다. load_balancer.tf 가 방문자의 값을 덮어써야 한다"""
    custom = re.search(r"custom_request_headers = \[(.*?)\]", LOAD_BALANCER.read_text(), re.S)
    assert custom
    values = {"{client_ip_address}": IP, "{client_region}": "KR"}
    headers = {"x-forwarded-for": "198.51.100.1", "x-client-region": "US"}
    for name, variable in re.findall(r'"([\w-]+):(\{\w+\})"', custom[1]):
        headers[name.lower()] = values[variable]
    # Dockerfile 의 --forwarded-allow-ips "*" 와 같다
    behind = ProxyHeadersMiddleware(site.app, trusted_hosts="*")
    client = TestClient(behind, base_url=SITE, client=("35.191.0.1", 1))

    client.post(
        "/api/visits",
        json={"path": "/"},
        headers={**headers, "origin": SITE, "user-agent": CHROME},
    )

    assert [(visit.ip, visit.country) for visit in site.store.saved] == [(IP, "KR")]


@pytest.mark.parametrize("path", ADMIN_PATHS)
@pytest.mark.parametrize("session", [None, "expired", "member", "elsewhere"])
def test_looks_missing_to_everyone_else(site: Site, session: str | None, path: str) -> None:
    response = site.browser(session).get(path)

    assert (response.status_code, response.json()) == (404, {"detail": "Not Found"})
    assert response.json() == site.browser().get("/api/none").json()


@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
def test_public_server_does_not_tell_it_apart(tmp_path: Path, method: str) -> None:
    (tmp_path / "404.html").write_text("화면의 404")
    app = create_public_app(Settings(_env_file=None), tmp_path)
    app.state.auth = SimpleNamespace(sessions=MemorySessions(), public_url=SITE)
    app.state.visits = Visits(MemoryStore(), Admins(ISSUER, frozenset({"me"})))
    member = TestClient(app, base_url=SITE, cookies={SESSION_COOKIE: "member"})

    answers = [
        (response.status_code, response.content, dict(response.headers))
        for path in (*ADMIN_PATHS, "/api/admin/visits/", "/api/admin/none", "/api/none")
        for response in [member.request(method, path)]
    ]

    assert answers[0][0] == 404
    assert all(answer == answers[0] for answer in answers)


def test_admin_sees(site: Site) -> None:
    admin = site.browser("admin")

    assert [admin.get(path).status_code for path in ADMIN_PATHS] == [200, 200, 422]
    assert admin.get("/api/admin/visits").headers["cache-control"] == "no-store"


def test_admin_turns_pages_of_logs(site: Site) -> None:
    admin = site.browser("admin")

    first = admin.get("/api/admin/visit-logs").json()
    second = admin.get("/api/admin/visit-logs", params={"before": first["next_before"]}).json()

    assert first["items"][0]["ip"] == IP
    assert (len(first["items"]), first["next_before"]) == (50, 11)
    assert (len(second["items"]), second["next_before"]) == (10, None)


async def test_without_admin_nothing_is_collected(site: Site) -> None:
    settings = Settings(_env_file=None, database_url="postgresql+psycopg://u:p@127.0.0.1:1/d")
    async with open_visits(settings) as visits:
        assert visits is None
    site.app.state.visits = None

    assert site.browser().post("/api/visits", json={"path": "/"}).status_code == 204
    assert site.browser("admin").get("/api/admin/visits").status_code == 404


async def test_admin_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_SUBJECTS", " me, other ,")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@127.0.0.1:1/d")
    settings = Settings(_env_file=None, auth_issuer=ISSUER)

    async with open_visits(settings) as visits:
        assert visits
        assert visits.admins.include(USERS["admin"])
        assert visits.admins.subjects == {"me", "other"}
        assert not visits.admins.include(None)
