from datetime import date
from typing import Any

import httpx2
import pytest

from app.market.effr import NewYorkFedRate
from app.market.http import ProviderError, ResilientHttp

from .fakes import http_with


def row(day: str, **changes: Any) -> dict[str, Any]:
    values = {"percentRate": 4.14, "targetRateFrom": 4.0, "targetRateTo": 4.25}
    return {"effectiveDate": day, "type": "EFFR"} | values | changes


def source(body: Any) -> NewYorkFedRate:
    return NewYorkFedRate(http_with(lambda _: httpx2.Response(200, json=body)))


async def test_latest_day_with_all_values() -> None:
    rows = [row("2026-12-29"), row("2026-12-30"), row("2026-12-31", percentRate=None)]
    rate = await source({"refRates": rows}).latest()
    assert rate.day == date(2026, 12, 30)
    assert (rate.low, rate.high, rate.effective) == (4.0, 4.25, 4.14)


@pytest.mark.parametrize(
    "body",
    [
        [],
        {},
        {"refRates": None},
        {"refRates": [None, 1, {}]},
        {"refRates": [row("2026-12-30", percentRate="NaN")]},
    ],
)
async def test_unreadable_body_is_provider_error(body: Any) -> None:
    with pytest.raises(ProviderError):
        await source(body).latest()


@pytest.mark.live
async def test_live() -> None:
    async with httpx2.AsyncClient(timeout=20) as client:
        rate = await NewYorkFedRate(ResilientHttp(client, name="effr")).latest()
    assert rate.low <= rate.effective <= rate.high


async def test_since_is_oldest_first() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path.endswith("/search.json")
        assert dict(request.url.params) == {"startDate": "2026-12-01"}
        return httpx2.Response(200, json={"refRates": [row("2026-12-10"), row("2026-12-09")]})

    rates = await NewYorkFedRate(http_with(handler)).since(date(2026, 12, 1))
    assert [rate.day.day for rate in rates] == [9, 10]


@pytest.mark.live
async def test_live_range_changes_the_day_after_the_meeting() -> None:
    async with httpx2.AsyncClient(timeout=20) as client:
        rates = await NewYorkFedRate(ResilientHttp(client, name="effr")).since(date(2026, 12, 1))
    highs = {rate.day: rate.high for rate in rates}
    assert (highs[date(2026, 12, 9)], highs[date(2026, 12, 10)]) == (4.0, 4.25)
