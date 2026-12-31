"""로그인에 필요한 것을 묶는다. DB 나 개인키가 없으면 로그인을 끈다."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx2

from app.core.config import Settings
from app.core.db import create_db_engine
from app.user.data import UserDataStore
from app.user.oidc import ClientKey, OidcClient
from app.user.sessions import SessionStore

CALLBACK_PATH = "/api/auth/callback"


@dataclass(frozen=True)
class Auth:
    oidc: OidcClient
    sessions: SessionStore
    data: UserDataStore
    key: ClientKey
    public_url: str


@asynccontextmanager
async def open_auth(settings: Settings) -> AsyncIterator[Auth | None]:
    if settings.database_url is None or settings.auth_private_key is None:
        yield None
        return
    key = ClientKey(settings.auth_private_key.get_secret_value())
    engine = create_db_engine(settings.database_url.get_secret_value())
    try:
        async with create_http(settings.http_timeout_seconds) as http:
            oidc = OidcClient(
                http,
                issuer=settings.auth_issuer,
                client_id=settings.auth_client_id,
                key=key,
                redirect_uri=settings.public_url + CALLBACK_PATH,
            )
            yield Auth(oidc, SessionStore(engine), UserDataStore(engine), key, settings.public_url)
    finally:
        await engine.dispose()


def create_http(
    timeout: float, transport: httpx2.AsyncBaseTransport | None = None
) -> httpx2.AsyncClient:
    """시세와 연결을 나누고 쿠키를 받지 않는다. 한 사람의 쿠키가 다음 사람의 로그인에 실리지 않게"""
    no_cookies = CookieJar(DefaultCookiePolicy(allowed_domains=[]))
    return httpx2.AsyncClient(timeout=timeout, cookies=no_cookies, transport=transport)
