import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.services.chart.monthly import MonthlyService
from tests.services.chart.test_chart import FakeCandles, service


def get(code: str, error: Exception | None = None) -> Response:
    app = create_app()
    app.state.monthly_service = MonthlyService(service(FakeCandles(error)))
    # lifespan 을 켜지 않아 외부를 부르지 않는다
    return TestClient(app).get(f"/api/symbols/{code}/monthly-returns")


def test_monthly_returns() -> None:
    response = get("aapl")
    assert response.status_code == 200
    body = response.json()
    assert (body["source"], body["years"]) == ("fake", [])  # 봉이 하나뿐이다
    assert body["summary"] == [{"count": 0, "mean": None, "up_ratio": None}] * 12


@pytest.mark.parametrize(
    ("error", "status"), [(CandlesNotFoundError("X"), 404), (ProviderError("secret"), 502)]
)
def test_failures(error: Exception, status: int) -> None:
    response = get("X", error)
    assert response.status_code == status
    assert "secret" not in response.text


def test_wrong_code_is_422() -> None:
    assert get("A&B").status_code == 422
