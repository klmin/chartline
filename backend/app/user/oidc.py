"""인증 서버(OIDC)와 주고받는다: 인가 코드 교환, 서버가 서명한 토큰 확인(ADR 0038)."""

import asyncio
import hashlib
import hmac
import math
import secrets
import time
from base64 import urlsafe_b64encode
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import httpx2
from joserfc import jwt
from joserfc.errors import InvalidKeyIdError, JoseError
from joserfc.jwk import KeySet, RSAKey

ALGORITHM = "RS256"
LOGOUT_EVENT = "http://schemas.openid.net/event/backchannel-logout"
CLOCK_SKEW_SECONDS = 60
ASSERTION_SECONDS = 60
KEYS_MAX_AGE_SECONDS = 3600  # 인증 서버가 뺀 키를 계속 믿지 않는다
KEYS_MIN_AGE_SECONDS = 60  # 모르는 키로 서명한 토큰을 잇달아 보내도 인증 서버를 두드리지 않는다
RETRY_SECONDS = 5  # 인증 서버가 멈춘 동안 요청마다 다시 부르지 않는다


class OidcError(Exception):
    """로그인하거나 토큰을 확인하지 못했다. 메시지에 토큰과 코드를 넣지 않는다."""


@dataclass(frozen=True)
class LoginAttempt:
    """로그인을 시작한 브라우저만 아는 값. 돌아올 때까지 쿠키에 둔다."""

    state: str
    nonce: str
    verifier: str

    @classmethod
    def new(cls) -> "LoginAttempt":
        return cls(*(secrets.token_urlsafe(32) for _ in range(3)))

    @classmethod
    def from_cookie(cls, value: str) -> "LoginAttempt | None":
        parts = value.split(".")
        return cls(*parts) if len(parts) == 3 and all(parts) else None

    def to_cookie(self) -> str:
        return f"{self.state}.{self.nonce}.{self.verifier}"

    def matches(self, state: str) -> bool:
        return hmac.compare_digest(self.state.encode(), state.encode())

    @property
    def challenge(self) -> str:
        digest = hashlib.sha256(self.verifier.encode()).digest()
        return urlsafe_b64encode(digest).rstrip(b"=").decode()


@dataclass(frozen=True)
class Identity:
    """인증 서버가 확인해 준 사람."""

    issuer: str
    subject: str
    nickname: str
    sid: str | None
    id_token: str


@dataclass(frozen=True)
class LogoutNotice:
    """sid 가 있으면 그 로그인만, 없으면 그 사람의 로그인을 모두 끝낸다."""

    issuer: str
    subject: str | None
    sid: str | None


@dataclass(frozen=True)
class Metadata:
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    end_session_endpoint: str


class ClientKey:
    """함께 쓰는 비밀값 대신 이 키로 서명해 chartline 임을 보인다(private_key_jwt)."""

    def __init__(self, pem: str) -> None:
        key = RSAKey.import_key(pem)
        self.kid = key.thumbprint()
        self._key = key

    def public_jwks(self) -> dict[str, Any]:
        public = self._key.as_dict(private=False)
        return {"keys": [{**public, "kid": self.kid, "use": "sig", "alg": ALGORITHM}]}

    def sign(self, claims: dict[str, Any]) -> str:
        return jwt.encode({"alg": ALGORITHM, "kid": self.kid}, claims, self._key)


class Remote[T]:
    """인증 서버에서 읽어 두고 쓰는 것. 여럿이 함께 찾아도 한 번만 읽는다."""

    def __init__(self, load: Callable[[], Awaitable[T]], clock: Callable[[], float]) -> None:
        self._load = load
        self._clock = clock
        self._lock = asyncio.Lock()
        self._loaded: tuple[float, T] | None = None
        self._failed_at = -math.inf

    async def get(self, max_age: float = math.inf) -> T:
        async with self._lock:
            now = self._clock()
            if self._loaded and now - self._loaded[0] < max_age:
                return self._loaded[1]
            if now - self._failed_at < RETRY_SECONDS:
                raise OidcError("인증 서버가 조금 전에 답하지 않았다")
            try:
                value = await self._load()
            except OidcError:
                self._failed_at = self._clock()  # 답을 기다리느라 시간이 지났을 수 있다
                raise
            self._loaded = now, value
            return value


class OidcClient:
    def __init__(
        self,
        http: httpx2.AsyncClient,
        *,
        issuer: str,
        client_id: str,
        key: ClientKey,
        redirect_uri: str,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._http = http
        self._issuer = issuer
        self._client_id = client_id
        self._key = key
        self._redirect_uri = redirect_uri
        self._clock = clock
        self._metadata = Remote(self._load_metadata, clock)
        self._keys = Remote(self._load_keys, clock)

    async def authorization_url(self, attempt: LoginAttempt) -> str:
        metadata = await self._metadata.get()
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "scope": "openid",
            "state": attempt.state,
            "nonce": attempt.nonce,
            "code_challenge": attempt.challenge,
            "code_challenge_method": "S256",
        }
        return f"{metadata.authorization_endpoint}?{urlencode(query)}"

    async def exchange(self, code: str, attempt: LoginAttempt) -> Identity:
        """access token 과 refresh token 은 쓸 곳이 없어 버린다"""
        metadata = await self._metadata.get()
        now = int(self._clock())
        assertion = self._key.sign(
            {
                "iss": self._client_id,
                "sub": self._client_id,
                "aud": self._issuer,
                "jti": str(uuid4()),
                "iat": now,
                "exp": now + ASSERTION_SECONDS,
            }
        )
        body = await self._json(
            "POST",
            metadata.token_endpoint,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._redirect_uri,
                "code_verifier": attempt.verifier,
                "client_id": self._client_id,
                "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                "client_assertion": assertion,
            },
        )
        id_token = body.get("id_token")
        if not isinstance(id_token, str):
            raise OidcError("ID 토큰이 없다")
        claims = await self._verify(id_token, sub={"essential": True}, nonce={"essential": True})
        if claims["nonce"] != attempt.nonce:
            raise OidcError("nonce 가 다르다")
        return Identity(
            issuer=self._issuer,
            subject=claims["sub"],
            nickname=_text(claims, "nickname") or "회원",
            sid=_text(claims, "sid"),
            id_token=id_token,
        )

    async def logout_notice(self, logout_token: str) -> LogoutNotice:
        claims = await self._verify(
            logout_token,
            iat={"essential": True},
            jti={"essential": True},
            events={"essential": True},
        )
        events = claims["events"]
        if not isinstance(events, dict) or LOGOUT_EVENT not in events or "nonce" in claims:
            raise OidcError("로그아웃 알림이 아니다")  # ID 토큰을 대신 보낸 것을 막는다
        notice = LogoutNotice(self._issuer, _text(claims, "sub"), _text(claims, "sid"))
        if notice.subject is None and notice.sid is None:
            raise OidcError("누구의 로그아웃인지 없다")
        return notice

    async def logout_url(self, id_token: str, return_to: str) -> str:
        """인증 서버에서도 로그아웃하는 주소"""
        metadata = await self._metadata.get()
        query = {"id_token_hint": id_token, "post_logout_redirect_uri": return_to}
        return f"{metadata.end_session_endpoint}?{urlencode(query)}"

    async def _verify(self, token: str, **required: Any) -> dict[str, Any]:
        registry = jwt.JWTClaimsRegistry(
            now=lambda: int(self._clock()),
            leeway=CLOCK_SKEW_SECONDS,
            iss={"essential": True, "value": self._issuer},
            aud={"essential": True},
            exp={"essential": True},
            **required,
        )
        try:
            claims = await self._decode(token)
            registry.validate(claims)
        except (
            JoseError,
            TypeError,
            ValueError,
        ) as error:  # 헤더의 형식이 틀리면 TypeError 도 난다
            raise OidcError(f"토큰을 믿을 수 없다({type(error).__name__})") from None
        if claims["aud"] not in (self._client_id, [self._client_id]):
            raise OidcError("chartline 에 준 토큰이 아니다")
        return claims

    async def _decode(self, token: str) -> dict[str, Any]:
        keys = await self._keys.get(KEYS_MAX_AGE_SECONDS)
        try:
            return jwt.decode(token, keys, algorithms=[ALGORITHM]).claims
        except InvalidKeyIdError:  # 인증 서버가 키를 바꿨을 수 있다
            keys = await self._keys.get(KEYS_MIN_AGE_SECONDS)
            return jwt.decode(token, keys, algorithms=[ALGORITHM]).claims

    async def _load_keys(self) -> KeySet:
        metadata = await self._metadata.get()
        body: Any = await self._json("GET", metadata.jwks_uri)
        try:
            return KeySet.import_key_set(body)
        except (JoseError, KeyError, TypeError, ValueError):
            raise OidcError("인증 서버의 공개키를 읽지 못했다") from None

    async def _load_metadata(self) -> Metadata:
        body = await self._json("GET", f"{self._issuer}/.well-known/openid-configuration")
        if body.get("issuer") != self._issuer:
            raise OidcError("발급자가 다르다")
        try:
            return Metadata(**{k: body[k] for k in Metadata.__annotations__})
        except KeyError as error:
            raise OidcError(f"인증 서버의 설정에 {error} 가 없다") from None

    async def _json(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = await self._http.request(method, url, **kwargs)
            response.raise_for_status()
            body = response.json()
        except httpx2.HTTPStatusError as error:
            raise OidcError(f"인증 서버가 {error.response.status_code} 로 답했다") from None
        except (httpx2.HTTPError, ValueError) as error:
            raise OidcError(f"인증 서버와 통신하지 못했다({type(error).__name__})") from None
        if not isinstance(body, dict):
            raise OidcError("인증 서버의 답을 읽지 못했다")
        return body


def _text(claims: dict[str, Any], name: str) -> str | None:
    value = claims.get(name)
    return value if isinstance(value, str) and value else None
