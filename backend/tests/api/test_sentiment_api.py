from fastapi.testclient import TestClient

from app.main import create_app
from app.market.http import ProviderError
from tests.services.market.test_sentiment import Market, service


def client(market: Market) -> TestClient:
    app = create_app()
    app.state.sentiment_service = service(market)
    return TestClient(app)  # lifespan 을 켜지 않아 외부를 부르지 않는다


def test_sentiment() -> None:
    response = client(Market()).get("/api/market/sentiment")
    assert response.status_code == 200
    body = response.json()
    assert (body["source"], body["as_of"]) == ("fake", "2026-12-14")
    assert len(body["factors"]) == 5
    assert all(0 <= factor["score"] <= 10 for factor in body["factors"])


def test_market() -> None:
    api = client(Market())
    korea = api.get("/api/market/sentiment", params={"market": "kr"}).json()
    assert korea["factors"][0]["name"] == "코스피 추세"
    assert api.get("/api/market/sentiment", params={"market": "jp"}).status_code == 422


def test_provider_failure_is_502() -> None:
    market = Market()
    market.error = ProviderError("secret")
    response = client(market).get("/api/market/sentiment")
    assert response.status_code == 502
    assert "secret" not in response.text
