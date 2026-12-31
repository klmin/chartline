import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.market.http import ProviderError
from tests.services.market.test_breadth import Market as BreadthMarket
from tests.services.market.test_etfs import Market as EtfMarket


def test_quotes_only_tables() -> None:
    app = create_app()
    app.state.quote_service = EtfMarket().quote_service()
    client = TestClient(app)
    assert len(client.get("/api/market/sectors").json()["items"]) == 11
    assert {len(row["etfs"]) for row in client.get("/api/market/leverage").json()["rows"]} == {6}


@pytest.mark.parametrize("path", ["sectors", "leverage"])
def test_failure_is_502(path: str) -> None:
    market = EtfMarket()
    market.quote_error = ProviderError("secret")
    app = create_app()
    app.state.quote_service = market.quote_service()
    response = TestClient(app).get(f"/api/market/{path}")
    assert response.status_code == 502
    assert "secret" not in response.text


def test_etfs_do_not_wait() -> None:
    app = create_app()
    app.state.symbol_search = app.state.chart_service = app.state.overview_service = None
    market = EtfMarket()
    market.gate.clear()
    service = app.state.etf_service = market.service()
    client = TestClient(app)
    with client:
        body = client.get("/api/market/etfs", params={"group": "dividend"}).json()
        assert (body["pending"], body["items"][0]["rsi"]) == (True, None)
        assert client.portal
        client.portal.call(market.gate.set)
        client.portal.call(service.wait_idle)
        body = client.get("/api/market/etfs", params={"group": "dividend"}).json()
        assert (body["pending"], body["as_of"], body["base"]) == (False, "2026-12-14", "SPY")
        assert client.get("/api/market/etfs", params={"group": "x"}).status_code == 422


def test_breadth_does_not_wait_or_expose_codes() -> None:
    market = BreadthMarket()
    app = create_app()
    app.state.symbol_search = app.state.chart_service = app.state.overview_service = None
    service = app.state.breadth_service = market.service()
    client = TestClient(app)
    with client:  # 요청 사이에도 같은 이벤트 루프가 돌아야 뒤의 계산이 끝난다
        assert client.get("/api/market/breadth").json() == {"breadth": None, "failed": False}
        assert client.portal
        client.portal.call(service.wait_idle)
        response = client.get("/api/market/breadth")
    assert response.json()["breadth"]["counted"] == 500
    assert "C1" not in response.text
