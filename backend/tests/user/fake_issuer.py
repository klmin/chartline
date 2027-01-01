"""인증 서버 흉내. auth.klmin.dev 처럼 답하고, 받은 client_assertion 과 PKCE 를 확인한다."""

import hashlib
from base64 import urlsafe_b64encode
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlsplit

import httpx2
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

from app.user.oidc import LOGOUT_EVENT, ClientKey, OidcClient

ISSUER = "https://auth.test"
SITE = "https://chart.test"
NOW = 1_800_000_000
CLIENT_KEY = ClientKey(RSAKey.generate_key(2048).as_pem(private=True).decode())


class FakeIssuer:
    def __init__(self) -> None:
        self.key = self.new_key("first")
        self.published = self.key
        self.now = float(NOW)
        self.requests: list[str] = []
        self.query: dict[str, str] = {}  # 브라우저가 로그인 화면으로 가져온 것
        self.claims: dict[str, Any] = {}  # ID 토큰에서 바꿀 것
        self.down = False

    @staticmethod
    def new_key(kid: str) -> RSAKey:
        return RSAKey.generate_key(2048, {"kid": kid, "use": "sig", "alg": "RS256"})

    def client(self) -> OidcClient:
        return OidcClient(
            httpx2.AsyncClient(transport=httpx2.MockTransport(self.handle)),
            issuer=ISSUER,
            client_id="chartline",
            key=CLIENT_KEY,
            redirect_uri=f"{SITE}/api/auth/callback",
            clock=lambda: self.now,
        )

    def open_login(self, url: str) -> str:
        """로그인 화면을 열고 인가 코드를 준다"""
        self.query = dict(parse_qsl(urlsplit(url).query))
        return "code"

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request.url.path)
        if self.down:
            raise httpx2.ConnectError("down")
        match request.url.path:
            case "/.well-known/openid-configuration":
                return httpx2.Response(
                    200,
                    json={
                        "issuer": ISSUER,
                        "authorization_endpoint": f"{ISSUER}/oauth2/authorize",
                        "token_endpoint": f"{ISSUER}/oauth2/token",
                        "jwks_uri": f"{ISSUER}/oauth2/jwks",
                        "end_session_endpoint": f"{ISSUER}/connect/logout",
                    },
                )
            case "/oauth2/jwks":
                return httpx2.Response(200, json=KeySet([self.published]).as_dict())
            case "/oauth2/token":
                return self.token({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        return httpx2.Response(404)

    def token(self, form: dict[str, str]) -> httpx2.Response:
        keys = KeySet.import_key_set(CLIENT_KEY.public_jwks())
        assertion = jwt.decode(form["client_assertion"], keys, algorithms=["RS256"]).claims
        challenge = urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest())
        valid = (
            form["code"] == "code"
            and form["redirect_uri"] == self.query["redirect_uri"]
            and challenge.rstrip(b"=").decode() == self.query["code_challenge"]
            and assertion["iss"] == assertion["sub"] == "chartline"
            and assertion["aud"] == ISSUER
            and assertion["exp"] > self.now
        )
        if not valid:
            return httpx2.Response(400, json={"error": "invalid_grant"})
        return httpx2.Response(200, json={"access_token": "unused", "id_token": self.id_token()})

    def id_token(self) -> str:
        claims = {"sub": "user-1", "nickname": "길동", "sid": "sid-1", "nonce": self.query["nonce"]}
        return self.sign({**claims, **self.claims})

    def logout_token(self, **changes: Any) -> str:
        claims = {"sub": "user-1", "sid": "sid-1", "jti": "1", "events": {LOGOUT_EVENT: {}}}
        return self.sign({**claims, **changes}, typ="logout+jwt")

    def sign(self, claims: dict[str, Any], typ: str = "JWT") -> str:
        """값이 None 인 것은 뺀다"""
        base = {"iss": ISSUER, "aud": ["chartline"], "iat": self.now, "exp": self.now + 120}
        merged = {k: v for k, v in {**base, **claims}.items() if v is not None}
        header = {"alg": "RS256", "kid": self.key.kid, "typ": typ}
        return jwt.encode(header, merged, self.key)
