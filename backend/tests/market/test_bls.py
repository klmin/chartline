import json
from datetime import date
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.market.bls import BlsSeries, to_series
from app.market.http import ProviderError

from .fakes import http_with

KEY = "secret-key"


def row(year: int, period: str, value: str) -> dict[str, Any]:
    return {"year": str(year), "period": period, "value": value, "footnotes": [{}]}


def body(**series: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "status": "REQUEST_SUCCEEDED",
        "message": [],
        "Results": {"series": [{"seriesID": code, "data": rows} for code, rows in series.items()]},
    }


async def load(response: Any, *codes: str) -> dict[str, dict[date, float]]:
    source = BlsSeries(http_with(lambda _: httpx2.Response(200, json=response)), SecretStr(KEY))
    return await source.series(codes, 2025, 2026)


async def test_asks_for_all_series_at_once() -> None:
    sent: list[Any] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        assert KEY not in str(request.url)
        return httpx2.Response(200, json=body(A=[row(2026, "M11", "1")], B=[row(2026, "M11", "2")]))

    await BlsSeries(http_with(handler), SecretStr(KEY)).series(["A", "B"], 2025, 2026)
    assert sent == [
        {"seriesid": ["A", "B"], "startyear": "2025", "endyear": "2026", "registrationkey": KEY}
    ]


async def test_months_without_a_value_are_left_out() -> None:
    """2025년 10월은 정부 셧다운으로 조사하지 못했다. M13 은 한 해 평균이다"""
    rows = [row(2025, "M13", "322"), row(2025, "M11", "324.122"), row(2025, "M10", "-")]
    assert await load(body(A=rows), "A") == {"A": {date(2025, 11, 1): 324.122}}


@pytest.mark.parametrize(
    "response",
    [
        [],
        {},
        # 키가 틀리면 HTTP 200 과 함께 글에 키를 적어 준다
        {"status": "REQUEST_NOT_PROCESSED", "message": [f"The key:{KEY} is invalid."]},
        {"status": "REQUEST_SUCCEEDED", "Results": {}},
        body(A=[row(2026, "M11", "1")]),  # B 가 없다
        body(A=[row(2026, "M11", "1")], B=[]),
        body(A=[row(2026, "M11", "1")], B=[row(2026, "M11", "NaN")]),
        body(A=[row(2026, "M11", "1")], B=[{"year": "x", "period": "M11", "value": "1"}]),
        body(A=[row(2026, "M11", "1")], B=[{"year": "2026", "period": "M11", "value": 1}]),
    ],
)
async def test_unusable_response_is_provider_error_without_key(
    response: Any, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(ProviderError) as error:
        await load(response, "A", "B")
    assert KEY not in str(error.value) + caplog.text


@pytest.mark.live
async def test_live_shape_without_key() -> None:
    """키 없는 v1 도 응답 모양이 같다. 여럿이 함께 쓰는 주소에서는 하루 한도가 차 있을 수 있다"""
    async with httpx2.AsyncClient(timeout=20) as client:
        response = await client.get("https://api.bls.gov/publicAPI/v1/timeseries/data/LNS14000000")
    if response.json()["status"] != "REQUEST_SUCCEEDED":
        pytest.skip("BLS 의 하루 한도가 찼다")
    assert 0 < max(to_series(response.json())["LNS14000000"].items())[1] < 20
