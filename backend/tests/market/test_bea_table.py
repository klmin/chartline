from datetime import date
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.market.bea_table import BeaTable
from app.market.http import ProviderError

from .fakes import http_with

KEY = "secret-key"
# 응답은 요청을 그대로 되돌려 준다. 키도 들어 있다
ECHO = {"RequestParam": [{"ParameterName": "USERID", "ParameterValue": KEY}]}


def row(code: str, period: str, value: Any) -> dict[str, Any]:
    return {"SeriesCode": code, "TimePeriod": period, "DataValue": value, "LineNumber": "1"}


def body(*rows: Any) -> dict[str, Any]:
    return {"BEAAPI": {"Request": ECHO, "Results": {"Data": list(rows)}}}


async def load(response: Any, *codes: str) -> dict[str, dict[date, float]]:
    http = http_with(lambda _: httpx2.Response(200, json=response))
    return await BeaTable(http, SecretStr(KEY), "T1", "M").series(codes, 2025, 2026)


async def test_request() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert dict(request.url.params) == {
            "UserID": KEY,
            "method": "GetData",
            "datasetname": "NIPA",
            "TableName": "T20804",
            "Frequency": "M",
            "Year": "2024,2025,2026",
            "ResultFormat": "JSON",
        }
        return httpx2.Response(200, json=body(row("A", "2026M11", "1")))

    await BeaTable(http_with(handler), SecretStr(KEY), "T20804", "M").series(["A"], 2024, 2026)


async def test_months_and_quarters_become_first_days() -> None:
    rows = [row("A", "2026M11", "1,132.847"), row("A", "2026Q3", "4.3"), row("B", "2026M1", "9")]
    assert await load(body(*rows), "A") == {
        "A": {date(2026, 11, 1): 1132.847, date(2026, 7, 1): 4.3}
    }


@pytest.mark.parametrize(
    "response",
    [
        [],
        {"BEAAPI": {"Request": ECHO, "Results": {"Error": {"APIErrorCode": "1"}}}},
        {"BEAAPI": {"Request": ECHO, "Error": {"APIErrorCode": "3"}}},
        body(row("B", "2026M11", "1")),
        body(row("A", "2026", "1")),
        body(row("A", "2026M11", "---")),
        body(row("A", "2026M11", 1)),
        body(None),
    ],
)
async def test_unusable_response_is_provider_error_without_key(
    response: Any, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(ProviderError) as error:
        await load(response, "A")
    assert KEY not in str(error.value) + caplog.text


async def test_failure_does_not_show_key_in_url(caplog: pytest.LogCaptureFixture) -> None:
    source = BeaTable(http_with(lambda _: httpx2.Response(503)), SecretStr(KEY), "T1", "M")
    with pytest.raises(ProviderError) as error:
        await source.series(["A"], 2025, 2026)
    assert "503" in str(error.value)
    assert KEY not in str(error.value) + caplog.text
