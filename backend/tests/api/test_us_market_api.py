from fastapi.testclient import TestClient

from app.main import create_app
from app.market.http import ProviderError
from tests.services.test_breadth import Market as BreadthMarket
from tests.services.test_sectors import Market as SectorMarket


def test_sectors() -> None:
    app = create_app()
    app.state.sector_service = SectorMarket().service()
    response = TestClient(app).get("/api/market/sectors")
    assert response.status_code == 200
    body = response.json()
    assert (body["source"], body["as_of"], len(body["items"])) == ("fake", "2026-12-14", 11)


def test_sectors_failure_is_502() -> None:
    market = SectorMarket()
    market.error = ProviderError("secret")
    app = create_app()
    app.state.sector_service = market.service()
    response = TestClient(app).get("/api/market/sectors")
    assert response.status_code == 502
    assert "secret" not in response.text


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
