"""웹 푸시 하나를 암호화해 보낸다(RFC 8030, 8188, 8291, 8292)."""

import asyncio
import json
import os
import re
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any
from urllib.parse import urlsplit

import httpx2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_pem_private_key,
)
from joserfc import jwt
from joserfc.jwk import ECKey

# 주소는 사용자가 보낸다. 여기 없는 곳은 부르지 않는다
PUSH_HOSTS = re.compile(
    r"fcm\.googleapis\.com"
    r"|([a-z0-9-]+\.)*push\.services\.mozilla\.com"
    r"|([a-z0-9-]+\.)+notify\.windows\.com"
    r"|([a-z0-9-]+\.)*push\.apple\.com"
)
PRINTABLE = re.compile(r"[!-~]+")
CURVE = ec.SECP256R1()
RECORD_BYTES = 4096
KEEP_SECONDS = 6 * 3600  # 더 늦게 온 가격 알림은 뜻이 없다
SEND_SECONDS = 10.0  # 연결부터 답까지
TOKEN_SECONDS = 12 * 3600  # 푸시 서버는 24시간까지 받는다


def is_push_endpoint(url: str) -> bool:
    """보낼 때와 같은 해석으로 본다. 다르면 여기서 본 곳과 실제로 부르는 곳이 어긋날 수 있다"""
    if not PRINTABLE.fullmatch(url):
        return False
    try:
        parts = httpx2.URL(url)
    except httpx2.InvalidURL:
        return False
    plain = parts.scheme == "https" and parts.port is None and not parts.userinfo
    return plain and PUSH_HOSTS.fullmatch(parts.host) is not None


def encode(data: bytes) -> str:
    return urlsafe_b64encode(data).rstrip(b"=").decode()


def decode(text: str) -> bytes:
    return urlsafe_b64decode(text + "=" * (-len(text) % 4))


def read_public_key(text: str) -> ec.EllipticCurvePublicKey:
    """타원 위의 점이 아니면 ValueError"""
    return ec.EllipticCurvePublicKey.from_encoded_point(CURVE, decode(text))


def encrypt(
    message: bytes,
    p256dh: str,
    auth: str,
    *,
    ours: ec.EllipticCurvePrivateKey | None = None,
    salt: bytes | None = None,
) -> bytes:
    """그 브라우저만 풀 수 있다. ours 와 salt 는 메시지마다 새로 만들어야 한다. 시험만 넣는다"""
    ours, salt = ours or ec.generate_private_key(CURVE), salt or os.urandom(16)
    theirs = read_public_key(p256dh)
    public = _point(ours.public_key())
    shared = ours.exchange(ec.ECDH(), theirs)
    secret = _hkdf(shared, decode(auth), b"WebPush: info\0" + _point(theirs) + public, 32)
    key = _hkdf(secret, salt, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _hkdf(secret, salt, b"Content-Encoding: nonce\0", 12)
    header = salt + RECORD_BYTES.to_bytes(4) + bytes([len(public)]) + public
    return header + AESGCM(key).encrypt(nonce, message + b"\x02", None)  # 2 는 마지막 조각


def _hkdf(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(hashes.SHA256(), length, salt, info).derive(secret)


def _point(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


class ServerKey:
    """푸시 서버에 같은 서버임을 보이는 키(VAPID). 바꾸면 기기마다 다시 켜야 한다"""

    def __init__(self, pem: str, contact: str) -> None:
        private = load_pem_private_key(pem.encode(), None)
        if not isinstance(private, ec.EllipticCurvePrivateKey) or private.curve.name != CURVE.name:
            raise ValueError("P-256 개인키가 아니다")
        self.public = encode(_point(private.public_key()))
        self._key = ECKey.import_key(pem)
        self._contact = contact

    def authorization(self, endpoint: str, now: float) -> str:
        parts = urlsplit(endpoint)
        claims = {
            "aud": f"{parts.scheme}://{parts.netloc}",
            "exp": int(now) + TOKEN_SECONDS,
            "sub": self._contact,
        }
        return f"vapid t={jwt.encode({'alg': 'ES256'}, claims, self._key)}, k={self.public}"


@dataclass(frozen=True)
class Target:
    endpoint: str
    p256dh: str
    auth: str


class Sent(Enum):
    OK = auto()
    GONE = auto()  # 사용자가 껐거나 브라우저를 지웠다
    FAILED = auto()  # 잠깐의 일이라 다시 보내 볼 만하다
    REFUSED = auto()  # 키나 내용이 틀렸다. 다시 보내도 같다


class WebPush:
    def __init__(
        self, http: httpx2.AsyncClient, key: ServerKey, clock: Callable[[], float] = time.time
    ) -> None:
        self._http = http
        self._key = key
        self._clock = clock

    @property
    def public_key(self) -> str:
        return self._key.public

    async def send(self, target: Target, message: dict[str, Any], keep: int = KEEP_SECONDS) -> Sent:
        """다시 보내지 않는다. 기기가 꺼져 있으면 푸시 서버가 keep 초 동안 들고 있는다"""
        body = encrypt(json.dumps(message, ensure_ascii=False).encode(), target.p256dh, target.auth)
        try:
            async with asyncio.timeout(SEND_SECONDS):
                response = await self._http.post(
                    target.endpoint,
                    content=body,
                    headers={
                        "Authorization": self._key.authorization(target.endpoint, self._clock()),
                        "Content-Encoding": "aes128gcm",
                        "Content-Type": "application/octet-stream",
                        "TTL": str(keep),
                        "Urgency": "high",
                    },
                    follow_redirects=False,
                )
        except (httpx2.HTTPError, httpx2.InvalidURL, TimeoutError):
            return Sent.FAILED
        if response.status_code in (404, 410):
            return Sent.GONE
        if response.is_success:
            return Sent.OK
        again = response.is_server_error or response.status_code == 429
        return Sent.FAILED if again else Sent.REFUSED
