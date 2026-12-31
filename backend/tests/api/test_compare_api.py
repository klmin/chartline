from fastapi.testclient import TestClient
from httpx2 import Response

from app.main import create_app
from app.market.http import ProviderError
from app.services.chart.compare import CompareService
from tests.services.chart.test_chart import FakeCandles, service


def get(error: Exception | None = None, **params: str) -> Response:
    app = create_app()
    app.state.compare_service = CompareService(service(FakeCandles(error)))
    # lifespan 을 켜지 않아 외부를 부르지 않는다
    return TestClient(app).get("/api/compare", params=params)


def test_compare() -> None:
    period = {"from": "2026-12-01", "to": "2026-12-14"}
    response = get(codes="005930.ks,005935.KS,005930.KS", **period)
    assert response.status_code == 200
    body = response.json()
    assert (body["source"], body["base_date"], body["unavailable"]) == ("fake", "2026-12-14", [])
    assert body["items"][0] == {
        "symbol": {"code": "005930.KS", "name": "삼성전자", "market": "KOSPI", "kind": "stock"},
        "total_return": 0.0,
        "max_drawdown": 0.0,
        "points": [{"t": "2026-12-14", "v": 0.0}],
    }
    assert [item["symbol"]["code"] for item in body["items"]] == ["005930.KS", "005935.KS"]


def test_wrong_input_is_422() -> None:
    assert get().status_code == 422
    assert get(codes="A,,B").status_code == 422
    assert get(codes="A,B,C,D,E,F").status_code == 422
    assert get(codes="A", **{"from": "2026-12-14", "to": "2026-12-01"}).status_code == 422


def test_provider_failure_is_502() -> None:
    assert get(ProviderError("secret"), codes="A").status_code == 502
