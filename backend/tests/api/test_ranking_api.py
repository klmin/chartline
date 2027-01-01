from contextlib import AsyncExitStack

import httpx2
import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import State

from app.core.assembly import Assembly
from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.services.market.assembly import build_ranking
from app.services.market.ranking import MarketUnavailableError, RankingService, us_market
from tests.services.market.test_ranking import Us


def client(us: Us) -> TestClient:
    app = create_app()
    app.state.ranking_service = RankingService({"us": us_market(us)})
    return TestClient(app)  # lifespan 을 켜지 않아 외부를 부르지 않는다


def test_ranking() -> None:
    response = client(Us()).get("/api/market/ranking", params={"market": "us", "by": "market_cap"})
    assert response.status_code == 200
    assert response.json()["items"][1] == {
        "rank": 2,
        "code": "GOOGL",
        "name": "알파벳 A",
        "price": 10,
        "change_rate": 0.01,
        "value": 342,
        "others": ["GOOG"],
    }


def test_failures() -> None:
    us = Us()
    us.error = ProviderError("down")
    api = client(us)
    assert api.get("/api/market/ranking?market=us&by=volume").status_code == 502
    assert api.get("/api/market/ranking?market=kr&by=volume").status_code == 503
    assert api.get("/api/market/ranking?market=us&by=price").status_code == 422
    assert api.get("/api/market/korea-breadth").status_code == 503
    assert api.get("/api/symbols/005930.KS/profile").status_code == 503
    assert api.get("/api/symbols/CL=F/profile").status_code == 404


def test_profile() -> None:
    body = client(Us()).get("/api/symbols/aapl/profile").json()
    assert (body["code"], body["market_cap_rank"], body["shares"]) == ("AAPL", 1, 7)


@pytest.mark.parametrize("key", [None, "KEY"])
async def test_domestic_needs_a_key(key: str | None) -> None:
    def refuse(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(403)

    settings = Settings(_env_file=None, data_go_kr_service_key=key or "")
    async with (
        httpx2.AsyncClient(transport=httpx2.MockTransport(refuse)) as http,
        AsyncExitStack() as stack,
    ):
        service = build_ranking(Assembly(settings, http, State(), stack))
        with pytest.raises(ProviderError if key else MarketUnavailableError):
            await service.ranking("kr", "volume")
