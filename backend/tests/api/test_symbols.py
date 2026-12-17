from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.market.search import SymbolSearch
from tests.market.fakes import FakeSource, stock

SOURCE = FakeSource([stock("005930.KS", "삼성전자"), stock("005935.KS", "삼성전자우")])


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app()
    app.state.symbol_search = SymbolSearch([SOURCE])
    with TestClient(app) as client:
        yield client


def test_search(client: TestClient) -> None:
    response = client.get("/api/symbols", params={"q": " 삼성 ", "limit": 1})

    assert response.status_code == 200
    assert response.json() == [
        {"code": "005930.KS", "name": "삼성전자", "market": "KOSPI", "kind": "stock"}
    ]


@pytest.mark.parametrize(
    "params", [{}, {"q": ""}, {"q": "x" * 51}, {"q": "a", "limit": 0}, {"q": "a", "limit": 51}]
)
def test_rejects_invalid_query(client: TestClient, params: dict[str, str | int]) -> None:
    assert client.get("/api/symbols", params=params).status_code == 422


def test_blank_query_returns_empty(client: TestClient) -> None:
    assert client.get("/api/symbols", params={"q": "   "}).json() == []
