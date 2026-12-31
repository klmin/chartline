import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.services.economy.assembly import build_series_sources
from app.services.economy.economy import Group
from tests.services.economy.test_economy import ALL, Fake


def test_calendar() -> None:
    app = create_app()
    app.state.economy_service = Fake().service(*ALL)
    body = TestClient(app).get("/api/market/calendar").json()
    assert body["events"][0] == {"name": "고용", "at": "2027-01-08T08:30:00-05:00"}
    assert body["indicators"][0]["latest"] == {"period": "2026-11-01", "value": 3.7}
    assert body["decision"]["change_bp"] == 25


def test_all_providers_down_still_shows_dates() -> None:
    fake = Fake()
    fake.errors = dict.fromkeys([*ALL, "dates", "rates"], ProviderError("secret"))
    app = create_app()
    app.state.economy_service = fake.service(*ALL)
    response = TestClient(app).get("/api/market/calendar")
    assert response.status_code == 200
    assert response.json()["events"]
    assert "secret" not in response.text


@pytest.mark.parametrize(
    ("keys", "groups"),
    [
        ({}, set()),
        ({"bls_api_key": SecretStr("b")}, {"labor"}),
        ({"bea_api_key": SecretStr("e")}, {"pce", "gdp"}),
    ],
)
async def test_only_agencies_with_keys(keys: dict[str, SecretStr], groups: set[Group]) -> None:
    async with httpx2.AsyncClient() as client:
        settings = Settings(_env_file=None, bls_api_key=None, bea_api_key=None)
        assert set(build_series_sources(client, settings.model_copy(update=keys))) == groups
