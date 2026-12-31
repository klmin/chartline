from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from app.market.bea import BeaReleases
from app.market.http import ProviderError, ResilientHttp

from .fakes import http_with

GDP, PCE = "Gross Domestic Product", "Personal Income and Outlays"


def days(*texts: str) -> dict[str, list[str]]:
    return {"release_dates": list(texts)}


def source(body: Any) -> BeaReleases:
    return BeaReleases(http_with(lambda _: httpx2.Response(200, json=body)))


async def test_reads_only_the_releases_we_show() -> None:
    january = "2027-01-28T13:30:00+00:00"
    body = {GDP: days(january), PCE: days(), "Other": days("x"), "file_last_updated": "2026-12-10"}
    assert await source(body).dates() == {
        "GDP(국내총생산)": [datetime(2027, 1, 28, 13, 30, tzinfo=UTC)],
        "PCE(개인소비지출) 물가": [],
    }


@pytest.mark.parametrize(
    "body",
    [
        [],
        {GDP: days()},
        {GDP: days("내일"), PCE: days()},
        {GDP: days("2027-01-28T08:30:00"), PCE: days()},  # 시간대를 모르면 쓰지 않는다
        {GDP: None, PCE: days()},
    ],
)
async def test_unreadable_body_is_provider_error(body: Any) -> None:
    with pytest.raises(ProviderError):
        await source(body).dates()


@pytest.mark.live
async def test_live() -> None:
    async with httpx2.AsyncClient(timeout=20) as client:
        dates = await BeaReleases(ResilientHttp(client, name="bea")).dates()
    assert all(any(at > datetime.now(UTC) for at in ats) for ats in dates.values())
