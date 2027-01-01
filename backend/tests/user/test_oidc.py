import asyncio
import json
from base64 import urlsafe_b64encode
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from joserfc import jwt

from app.user.oidc import Identity, LoginAttempt, LogoutNotice, OidcClient, OidcError
from tests.user.fake_issuer import CLIENT_KEY, ISSUER, NOW, SITE, FakeIssuer


async def log_in(issuer: FakeIssuer, client: OidcClient | None = None) -> Identity:
    client = client or issuer.client()
    attempt = LoginAttempt.new()
    code = issuer.open_login(await client.authorization_url(attempt))
    return await client.exchange(code, attempt)


async def test_login() -> None:
    issuer = FakeIssuer()

    identity = await log_in(issuer)

    assert (identity.issuer, identity.subject) == (ISSUER, "user-1")
    assert (identity.nickname, identity.sid) == ("길동", "sid-1")
    assert issuer.query["scope"] == "openid"


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://evil.test"},
        {"aud": ["gateway-web"]},
        {"aud": ["chartline", "gateway-web"]},
        {"aud": None},
        {"nonce": "other"},
        {"nonce": None},
        {"sub": None},
        {"exp": NOW - 61},
        {"exp": None},
        {"iat": NOW + 61},
    ],
)
async def test_rejects_id_token(claims: dict[str, Any]) -> None:
    issuer = FakeIssuer()
    issuer.claims = claims

    with pytest.raises(OidcError):
        await log_in(issuer)


async def test_allows_small_clock_skew() -> None:
    issuer = FakeIssuer()
    issuer.claims = {"iat": NOW + 30, "exp": NOW - 30}

    assert (await log_in(issuer)).subject == "user-1"


async def test_rejects_forged_signature() -> None:
    issuer = FakeIssuer()
    issuer.key = issuer.new_key("first")  # 공개한 키와 이름만 같다

    with pytest.raises(OidcError):
        await log_in(issuer)


async def test_rejects_unsigned_token() -> None:
    issuer = FakeIssuer()
    issuer.sign = lambda claims, typ="JWT": jwt.encode(
        {"alg": "HS256", "kid": "first"}, claims, "secret" * 8
    )

    with pytest.raises(OidcError):
        await log_in(issuer)


async def test_wrong_verifier() -> None:
    issuer = FakeIssuer()
    client = issuer.client()
    issuer.open_login(await client.authorization_url(LoginAttempt.new()))

    with pytest.raises(OidcError, match="400"):
        await client.exchange("code", LoginAttempt.new())


async def test_rereads_keys_when_the_issuer_changes_them() -> None:
    issuer = FakeIssuer()
    client = issuer.client()
    await log_in(issuer, client)
    issuer.key = issuer.published = issuer.new_key("second")

    with pytest.raises(OidcError):  # 방금 읽었으면 다시 읽지 않는다
        await log_in(issuer, client)
    assert issuer.requests.count("/oauth2/jwks") == 1

    issuer.now += 60
    await log_in(issuer, client)
    assert issuer.requests.count("/oauth2/jwks") == 2


async def test_forgets_withdrawn_keys() -> None:
    issuer = FakeIssuer()
    client = issuer.client()
    await log_in(issuer, client)
    issuer.published = issuer.new_key("second")
    issuer.now += 3600

    with pytest.raises(OidcError):
        await log_in(issuer, client)


async def test_logout_notice() -> None:
    issuer = FakeIssuer()

    notice = await issuer.client().logout_notice(issuer.logout_token())
    everywhere = await issuer.client().logout_notice(issuer.logout_token(sid=None))

    assert notice == LogoutNotice(ISSUER, "user-1", "sid-1")
    assert everywhere == LogoutNotice(ISSUER, "user-1", None)


@pytest.mark.parametrize(
    "changes",
    [
        {"events": None},
        {"events": {}},
        {"events": {"other": {}}},
        {"nonce": "n"},
        {"sub": None, "sid": None},
        {"aud": ["gateway-web"]},
        {"iat": None},
        {"jti": None},
        {"exp": NOW - 61},
    ],
)
async def test_rejects_logout_notice(changes: dict[str, Any]) -> None:
    issuer = FakeIssuer()

    with pytest.raises(OidcError):
        await issuer.client().logout_notice(issuer.logout_token(**changes))


@pytest.mark.parametrize("token", ["", "a.b.c", "x"])
async def test_garbage_logout_notice(token: str) -> None:
    with pytest.raises(OidcError):
        await FakeIssuer().client().logout_notice(token)


@pytest.mark.parametrize("crit", [1, None, [[]], ["b64"]])
async def test_malformed_header(crit: Any) -> None:
    header = json.dumps({"alg": "RS256", "kid": "first", "crit": crit}).encode()
    token = f"{urlsafe_b64encode(header).rstrip(b'=').decode()}.e30.AAAA"

    with pytest.raises(OidcError):
        await FakeIssuer().client().logout_notice(token)


async def test_concurrent_requests_read_keys_once() -> None:
    issuer = FakeIssuer()
    client = issuer.client()

    await asyncio.gather(*(client.logout_notice(issuer.logout_token()) for _ in range(20)))
    assert sorted(issuer.requests) == ["/.well-known/openid-configuration", "/oauth2/jwks"]

    issuer.now += 60
    issuer.key = issuer.new_key("unknown")
    notices = (client.logout_notice(issuer.logout_token()) for _ in range(20))
    results = await asyncio.gather(*notices, return_exceptions=True)
    assert all(isinstance(result, OidcError) for result in results)
    assert issuer.requests.count("/oauth2/jwks") == 2


async def test_logout_url() -> None:
    url = await FakeIssuer().client().logout_url("token", f"{SITE}/")

    assert url.startswith(f"{ISSUER}/connect/logout?")
    assert parse_qs(urlsplit(url).query) == {
        "id_token_hint": ["token"],
        "post_logout_redirect_uri": [f"{SITE}/"],
    }


async def test_issuer_down_then_back() -> None:
    issuer = FakeIssuer()
    client = issuer.client()
    issuer.down = True
    with pytest.raises(OidcError):
        await log_in(issuer, client)

    issuer.down = False
    with pytest.raises(OidcError):  # 멈춘 동안 요청마다 다시 부르지 않는다
        await log_in(issuer, client)
    assert len(issuer.requests) == 1

    issuer.now += 5
    assert (await log_in(issuer, client)).subject == "user-1"


def test_public_key_has_no_private_part() -> None:
    (key,) = CLIENT_KEY.public_jwks()["keys"]

    assert set(key) == {"kty", "n", "e", "kid", "use", "alg"}
