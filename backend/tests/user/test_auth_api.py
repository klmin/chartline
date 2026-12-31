"""브라우저처럼 로그인하고 로그아웃한다. 세션은 메모리에 둔다(DB 는 test_sessions.py)."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.config import Settings
from app.core.db import DbError
from app.main import create_app
from app.user.auth import Auth
from app.user.auth_router import LOGIN_COOKIE, SESSION_COOKIE
from app.user.oidc import Identity, LogoutNotice
from app.user.sessions import SignedInUser
from tests.user.fake_issuer import CLIENT_KEY, SITE, FakeIssuer

USER_ID = uuid4()


class MemorySessions:
    def __init__(self) -> None:
        self.saved: dict[str, Identity] = {}
        self.down = False

    def check(self) -> None:
        if self.down:
            raise DbError("down")

    async def sign_in(self, identity: Identity, replaces: str | None = None) -> str:
        self.check()
        self.saved.pop(replaces or "", None)
        token = uuid4().hex
        self.saved[token] = identity
        return token

    async def find(self, token: str) -> SignedInUser | None:
        self.check()
        identity = self.saved.get(token)
        return (
            SignedInUser(USER_ID, identity.issuer, identity.subject, identity.nickname)
            if identity
            else None
        )

    async def sign_out(self, token: str) -> str | None:
        self.check()
        identity = self.saved.pop(token, None)
        return identity.id_token if identity else None

    async def revoke(self, notice: LogoutNotice) -> None:
        self.check()
        self.saved = {t: i for t, i in self.saved.items() if i.sid != notice.sid}


class Browser:
    def __init__(self) -> None:
        self.issuer = FakeIssuer()
        self.sessions = MemorySessions()
        app = create_app(Settings(_env_file=None))
        # lifespan 을 켜지 않아 외부를 부르지 않는다
        app.state.auth = Auth(
            self.issuer.client(),
            self.sessions,
            None,  # 적어 둔 것은 test_data_api.py 에서 본다
            CLIENT_KEY,
            SITE,
        )
        self.http = TestClient(app, base_url=SITE, follow_redirects=False)

    def start(self) -> Response:
        return self.http.get("/api/auth/login")

    def come_back(self, **changes: str) -> Response:
        params = {"code": "code", "state": self.issuer.query["state"], **changes}
        return self.http.get("/api/auth/callback", params=params)

    def log_in(self) -> Response:
        self.issuer.open_login(self.start().headers["location"])
        return self.come_back()

    def log_out(self, origin: str | None = SITE) -> Response:
        return self.http.post("/api/auth/logout", headers={"origin": origin} if origin else {})

    @property
    def me(self) -> object:
        return self.http.get("/api/auth/me").json()["user"]


@pytest.fixture
def browser() -> Browser:
    return Browser()


def test_log_in_and_out(browser: Browser) -> None:
    assert browser.me is None

    response = browser.log_in()

    assert (response.status_code, response.headers["location"]) == (303, f"{SITE}/")
    assert browser.me == {"id": str(USER_ID), "nickname": "길동"}
    assert LOGIN_COOKIE not in browser.http.cookies

    redirect_to = browser.log_out().json()["redirect_to"]
    assert redirect_to.startswith("https://auth.test/connect/logout?id_token_hint=")
    assert browser.me is None
    assert not browser.sessions.saved


def test_cookies_are_locked_down(browser: Browser) -> None:
    for response in (browser.start(), browser.log_in()):
        cookie = response.headers["set-cookie"]
        assert cookie.startswith("__Host-")
        for attribute in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
            assert attribute in cookie
        assert "Domain" not in cookie
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("changes", [{"state": "other"}, {"state": ""}, {"code": ""}])
def test_rejects_wrong_return(browser: Browser, changes: dict[str, str]) -> None:
    browser.issuer.open_login(browser.start().headers["location"])

    response = browser.come_back(**changes)

    assert response.headers["location"] == f"{SITE}/?login=failed"
    assert not browser.sessions.saved


def test_rejects_login_started_elsewhere(browser: Browser) -> None:
    """남의 로그인 주소를 눌러 그 사람의 계정으로 들어가지 않는다"""
    browser.issuer.open_login(browser.start().headers["location"])
    browser.http.cookies.clear()

    assert browser.come_back().headers["location"] == f"{SITE}/?login=failed"
    assert browser.me is None


def test_login_return_works_once(browser: Browser) -> None:
    browser.log_in()

    assert browser.come_back().headers["location"] == f"{SITE}/?login=failed"
    assert browser.me == {"id": str(USER_ID), "nickname": "길동"}


def test_logging_in_again_ends_the_old_session(browser: Browser) -> None:
    browser.log_in()
    browser.log_in()

    assert len(browser.sessions.saved) == 1


def test_database_down_during_login(browser: Browser) -> None:
    browser.sessions.down = True

    assert browser.log_in().headers["location"] == f"{SITE}/?login=failed"


def test_issuer_down(browser: Browser) -> None:
    browser.issuer.down = True

    assert browser.start().headers["location"] == f"{SITE}/?login=failed"


@pytest.mark.parametrize("origin", [None, "null", "https://auth.klmin.dev", f"{SITE}.evil.test"])
def test_logout_only_from_our_pages(browser: Browser, origin: str | None) -> None:
    browser.log_in()

    assert browser.log_out(origin).status_code == 403
    assert browser.me


def test_logout_without_login(browser: Browser) -> None:
    assert browser.log_out().json() == {"redirect_to": f"{SITE}/"}


def test_backchannel_logout(browser: Browser) -> None:
    browser.log_in()
    url = "/api/auth/backchannel-logout"

    assert browser.http.post(url, data={"logout_token": "forged"}).status_code == 400
    assert browser.me

    token = browser.issuer.logout_token()
    assert browser.http.post(url, data={"logout_token": token}).status_code == 200
    assert browser.me is None


def test_database_down(browser: Browser) -> None:
    browser.log_in()
    browser.sessions.down = True
    token = browser.issuer.logout_token()

    assert browser.http.get("/api/auth/me").status_code == 503
    assert browser.log_out().status_code == 503
    assert SESSION_COOKIE in browser.http.cookies  # 다시 누를 수 있다
    notice = browser.http.post("/api/auth/backchannel-logout", data={"logout_token": token})
    assert notice.status_code == 503  # 인증 서버가 다시 보낸다
    assert browser.http.get("/health").status_code == 200
    assert browser.http.get("/api/formulas").status_code == 200


def test_jwks(browser: Browser) -> None:
    assert browser.http.get("/api/auth/jwks").json() == CLIENT_KEY.public_jwks()


def test_without_keys_login_is_off() -> None:
    http = TestClient(create_app(Settings(_env_file=None)))

    assert http.get("/api/auth/me").json() == {"login_enabled": False, "user": None}
    assert http.get("/api/auth/login").status_code == 404
    assert http.get("/api/auth/jwks").status_code == 404


def test_never_cached(browser: Browser) -> None:
    """실패한 응답과 돌려보내는 응답에도 붙는다"""
    browser.log_in()
    signed_in = browser.http.get("/api/auth/me")
    browser.sessions.down = True

    for response in (signed_in, browser.http.get("/api/auth/me"), browser.log_out(None)):
        assert response.headers["cache-control"] == "no-store"
