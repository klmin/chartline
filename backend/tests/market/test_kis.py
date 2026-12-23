import asyncio
import json
import logging
from collections.abc import Callable
from datetime import date

import httpx2
import pytest
from pydantic import SecretStr

from app.market.http import ProviderError, RateLimiter, ResilientHttp, RetryPolicy
from app.market.kis import ERROR_CODE_FIELDS, KisDaily, KisToken

from .fakes import NO_WAIT

BASE = "https://kis.example"
KEY, SECRET, TOKEN = "APPKEY-1", "APPSECRET-1", "TOKEN-1"
DAY = date(2026, 1, 5)
Handler = Callable[[httpx2.Request], httpx2.Response]


def kis_with(daily: Handler, token: Handler | None = None) -> KisDaily:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/oauth2/tokenP":
            if token:
                return token(request)
            return httpx2.Response(200, json={"access_token": TOKEN})
        return daily(request)

    client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))

    def http(retry: RetryPolicy) -> ResilientHttp:
        return ResilientHttp(client, name="kis", retry=retry, error_code_fields=ERROR_CODE_FIELDS)

    issuer = KisToken(
        http(RetryPolicy(attempts=1)),
        base_url=BASE,
        app_key=SecretStr(KEY),
        app_secret=SecretStr(SECRET),
    )
    return KisDaily(http(NO_WAIT), issuer, base_url=BASE)


def ok(*days: str) -> httpx2.Response:
    return httpx2.Response(
        200, json={"rt_cd": "0", "output2": [{"stck_bsop_date": day} for day in days]}
    )


async def test_requests_window_with_auth_and_sorts_rows() -> None:
    requests = []

    def daily(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(
            200,
            json={
                "rt_cd": "0",
                "output2": [{"stck_bsop_date": "20260106"}, {"stck_bsop_date": "20260105"}, {}],
            },
        )

    rows = await kis_with(daily).window("005930", DAY, date(2026, 1, 6), adjusted=True)

    assert [row["stck_bsop_date"] for row in rows] == ["20260105", "20260106"]
    (request,) = requests
    assert dict(request.url.params) == {
        "FID_COND_MRKT_DIV_CODE": "J",
        "FID_INPUT_ISCD": "005930",
        "FID_INPUT_DATE_1": "20260105",
        "FID_INPUT_DATE_2": "20260106",
        "FID_PERIOD_DIV_CODE": "D",
        "FID_ORG_ADJ_PRC": "0",
    }
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert request.headers["tr_id"] == "FHKST03010100"


async def test_raw_price_flag() -> None:
    flags = []

    def daily(request: httpx2.Request) -> httpx2.Response:
        flags.append(request.url.params["FID_ORG_ADJ_PRC"])
        return ok()

    assert await kis_with(daily).window("005930", DAY, DAY, adjusted=False) == []
    assert flags == ["1"]


async def test_concurrent_requests_share_one_token() -> None:
    issued = []

    def token(request: httpx2.Request) -> httpx2.Response:
        issued.append(json.loads(request.content))
        return httpx2.Response(200, json={"access_token": TOKEN})

    kis = kis_with(lambda _: ok(), token)
    await asyncio.gather(*(kis.window("005930", DAY, DAY, adjusted=True) for _ in range(5)))

    assert issued == [{"grant_type": "client_credentials", "appkey": KEY, "appsecret": SECRET}]


async def test_token_failure_is_not_retried() -> None:
    calls = []

    def token(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(500, json={"error_code": "EGW00133"})

    with pytest.raises(ProviderError) as error:
        await kis_with(lambda _: ok(), token).window("005930", DAY, DAY, adjusted=True)
    assert (error.value.status, error.value.code, len(calls)) == (500, "EGW00133", 1)


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, json={"rt_cd": "1", "msg_cd": "ABC123", "msg1": f"{KEY} {TOKEN}"}),
        httpx2.Response(200, json={"rt_cd": "1", "msg_cd": f"{KEY} {SECRET}"}),
        httpx2.Response(500, json={"msg_cd": "EGW00201", "msg1": f"{SECRET} {TOKEN}"}),
        httpx2.Response(403, json={"msg_cd": f"{KEY} {TOKEN}"}),
        httpx2.Response(200, json={"rt_cd": "0"}),
        httpx2.Response(200, json=[KEY]),
    ],
)
async def test_failures_never_expose_keys(
    response: httpx2.Response, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(ProviderError) as error:
        await kis_with(lambda _: response).window("005930", DAY, DAY, adjusted=True)

    text = f"{error.value} {error.value.code} {caplog.text}"
    assert not any(secret in text for secret in (KEY, SECRET, TOKEN))


async def test_rate_limiter_spaces_starts_including_retries() -> None:
    starts: list[float] = []

    def handler(_: httpx2.Request) -> httpx2.Response:
        starts.append(asyncio.get_running_loop().time())
        return httpx2.Response(503) if len(starts) == 1 else httpx2.Response(200, json={})

    client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    http = ResilientHttp(client, name="t", retry=NO_WAIT, limiter=RateLimiter(50))
    await asyncio.gather(*(http.get_json("https://p.example/x") for _ in range(3)))

    assert len(starts) == 4
    assert starts[-1] - starts[0] >= 0.055  # 간격 20ms 세 번. 타이머 오차를 조금 봐준다
