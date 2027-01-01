import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.market.search import SymbolSearch
from tests.services.economy.test_rates import Provider, service


def body(provider: Provider) -> dict[str, object]:
    app = create_app()
    app.state.fed_rates_service = service(provider)
    # lifespan 을 켜지 않아 외부를 부르지 않는다
    response = TestClient(app).get("/api/market/rates")
    assert response.status_code == 200
    result: dict[str, object] = response.json()
    return result


def test_rates() -> None:
    result = body(Provider())
    assert result["rate"] == {"day": "2026-12-30", "low": 4.0, "high": 4.25, "effective": 4.14}
    assert result["meetings"][0] == {
        "start": "2027-01-26",
        "end": "2027-01-27",
        "decides": True,
        "ends_at": "2027-01-27T14:00:00-05:00",
    }


def test_all_providers_down_still_shows_schedule() -> None:
    provider = Provider()
    provider.errors = dict.fromkeys(("rate", "dates", "news", "quotes"), ProviderError("down"))
    result = body(provider)
    assert result["meetings"]
    assert (result["rate"], result["outlook"], result["news"]) == (None, None, None)


@pytest.mark.parametrize("enabled", [True, False])
def test_setting_turns_off_only_the_outlook(monkeypatch: pytest.MonkeyPatch, enabled: bool) -> None:
    futures: list[object] = []

    def build(rate: object, dates: object, press: object, quotes: object) -> None:
        futures.append(quotes)

    monkeypatch.setattr("app.services.economy.assembly.FedRatesService", build)
    app = create_app(Settings(_env_file=None, fed_outlook_enabled=enabled))
    app.state.symbol_search = SymbolSearch([])
    with TestClient(app):
        assert [source is not None for source in futures] == [enabled]
