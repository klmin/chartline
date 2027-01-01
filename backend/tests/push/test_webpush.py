import json
from collections.abc import Callable

import httpx2
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)
from joserfc import jwt
from joserfc.jwk import ECKey

from app.push.webpush import (
    CURVE,
    Sent,
    ServerKey,
    Target,
    WebPush,
    decode,
    encode,
    encrypt,
    is_push_endpoint,
)

# RFC 8291 의 5장과 부록 A
THEIRS = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
OURS = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
SALT = "DGv6ra1nlYgDCS1FRnbzlw"
ENCRYPTED = (
    "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6Tl"
    "zAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
)
TARGET = Target("https://fcm.googleapis.com/fcm/send/abc", THEIRS, AUTH)


def new_key() -> ServerKey:
    pem = ec.generate_private_key(CURVE).private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )
    return ServerKey(pem.decode(), "https://chart.example")


def test_encrypts_like_the_standard() -> None:
    ours = ec.derive_private_key(int.from_bytes(decode(OURS)), CURVE)
    message = b"When I grow up, I want to be a watermelon"
    assert encode(encrypt(message, THEIRS, AUTH, ours=ours, salt=decode(SALT))) == ENCRYPTED


def test_never_repeats_a_key_or_salt() -> None:
    first, second = (encrypt(b"x", THEIRS, AUTH) for _ in range(2))
    assert first[:16] != second[:16]
    assert first[21:86] != second[21:86]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://fcm.googleapis.com/fcm/send/a:b", True),
        ("https://updates.push.services.mozilla.com/wpush/v2/x", True),
        ("https://web.push.apple.com/Q", True),
        ("https://wns2-pn1p.notify.windows.com/w/?token=x", True),
        ("http://fcm.googleapis.com/x", False),
        ("https://fcm.googleapis.com:8443/x", False),
        ("https://fcm.googleapis.com@10.0.0.1/x", False),
        ("https://fcm.googleapis.com.evil.com/x", False),
        ("https://evil-push.apple.com/x", False),
        ("https://metadata.google.internal/x", False),
        ("https://[::1/x", False),
        ("https://web.push.apple.com:x/", False),
    ],
)
def test_calls_only_known_push_servers(url: str, expected: bool) -> None:
    assert is_push_endpoint(url) is expected


def reply(status: int) -> Callable[[httpx2.Request], httpx2.Response]:
    return lambda _: httpx2.Response(status, headers={"location": "http://10.0.0.1/"})


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (201, Sent.OK),
        (404, Sent.GONE),
        (410, Sent.GONE),
        (302, Sent.REFUSED),
        (403, Sent.REFUSED),
        (429, Sent.FAILED),
        (503, Sent.FAILED),
    ],
)
async def test_tells_a_gone_browser_from_a_failure(status: int, expected: Sent) -> None:
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(reply(status))) as http:
        assert await WebPush(http, new_key()).send(TARGET, {"title": "도달"}) is expected


async def test_no_answer_is_a_failure() -> None:
    def refuse(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("x")

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(refuse)) as http:
        assert await WebPush(http, new_key()).send(TARGET, {}) is Sent.FAILED


async def test_shows_who_sends_and_hides_what() -> None:
    requests: list[httpx2.Request] = []

    def accept(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(201)

    key = new_key()
    async with httpx2.AsyncClient(transport=httpx2.MockTransport(accept)) as http:
        await WebPush(http, key, clock=lambda: 1000.0).send(TARGET, {"title": "삼성전자"})

    [request] = requests
    token, public = request.headers["authorization"].removeprefix("vapid t=").split(", k=")
    assert public == key.public
    x, y = decode(public)[1:33], decode(public)[33:]
    verifying = ECKey.import_key({"kty": "EC", "crv": "P-256", "x": encode(x), "y": encode(y)})
    assert jwt.decode(token, verifying, algorithms=["ES256"]).claims == {
        "aud": "https://fcm.googleapis.com",
        "exp": 1000 + 12 * 3600,
        "sub": "https://chart.example",
    }
    assert json.dumps("삼성전자", ensure_ascii=False).encode() not in request.content
    assert (request.headers["ttl"], request.headers["content-encoding"]) == ("21600", "aes128gcm")
