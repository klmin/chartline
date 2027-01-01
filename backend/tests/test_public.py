from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import public
from app.core.config import Settings


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    for name in ("index", "chart", "404"):
        (tmp_path / f"{name}.html").write_text(name)
    settings = Settings(_env_file=None, cors_allow_origins=["http://localhost:3000"])
    return TestClient(public.create_public_app(settings, tmp_path))


def test_pages_and_api_on_same_origin(client: TestClient) -> None:
    assert client.get("/").text == "index"
    assert client.get("/chart?code=AAPL").text == "chart"
    assert client.get("/none").status_code == 404
    assert client.get("/health").json()["app"] == "chartline"
    assert client.get("/api/formulas").headers["content-type"] == "application/json"


def test_other_origins_cannot_read(client: TestClient) -> None:
    response = client.get("/health", headers={"origin": "http://localhost:3000"})

    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("path", public.PATH_REQUESTS_PER_MINUTE)
def test_limited_paths_exist(client: TestClient, path: str) -> None:
    assert isinstance(client.app, FastAPI)
    assert path in client.app.openapi()["paths"]


def test_api_requests_are_limited(client: TestClient) -> None:
    codes = [client.get("/api/formulas").status_code for _ in range(public.REQUESTS_PER_MINUTE + 1)]

    assert codes[-2:] == [200, 429]
    assert client.get("/").status_code == 200


def test_api_is_compressed(client: TestClient) -> None:
    response = client.get("/api/formulas", headers={"accept-encoding": "gzip"})

    assert response.headers["content-encoding"] == "gzip"
    assert response.json()
