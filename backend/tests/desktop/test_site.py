from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.desktop import DesktopError
from app.desktop.site import ORIGIN, create_desktop_app


@pytest.fixture
def site(tmp_path: Path) -> Path:
    static = tmp_path / "site" / "_next" / "static"
    static.mkdir(parents=True)
    (static / "a1b2.js").write_text(f'const api="{ORIGIN}"')
    root = static.parents[1]
    for name in ("index", "chart", "404"):
        (root / f"{name}.html").write_text(name)
    (root / "chart").mkdir()  # 내보내기가 만드는 같은 이름의 폴더
    (tmp_path / "secret.html").write_text("secret")
    return root


@pytest.fixture
def client(site: Path) -> TestClient:
    settings = Settings(_env_file=None, cors_allow_origins=["http://localhost:3000"])
    return TestClient(create_desktop_app(settings, site), base_url=ORIGIN)


@pytest.mark.parametrize(
    ("path", "status", "text"),
    [
        ("/", 200, "index"),
        ("/chart?code=AAPL", 200, "chart"),
        ("/chart.html", 200, "chart"),
        ("/none", 404, "404"),
        ("/%2e%2e/secret", 404, "404"),
    ],
)
def test_pages(client: TestClient, path: str, status: int, text: str) -> None:
    response = client.get(path)

    assert (response.status_code, response.text) == (status, text)
    assert response.headers["cache-control"] == "no-cache"


def test_api_on_same_origin(client: TestClient) -> None:
    assert client.get("/health").json()["app"] == "chartline"
    assert client.get("/api/formulas").headers["content-type"] == "application/json"


def test_hashed_files_are_cached(client: TestClient) -> None:
    response = client.get("/_next/static/a1b2.js")

    assert response.headers["content-type"].startswith("text/javascript")
    assert "immutable" in response.headers["cache-control"]
    assert client.get("/_next/static/none.js").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/", "/health"])
@pytest.mark.parametrize(
    "headers",
    [
        {"host": "evil.example:18765"},
        {"host": "127.0.0.1"},
        {"sec-fetch-site": "cross-site"},
    ],
)
def test_other_sites_are_rejected(client: TestClient, path: str, headers: dict[str, str]) -> None:
    assert client.get(path, headers=headers).status_code == 403


@pytest.mark.parametrize("site_header", ["none", "same-origin"])
def test_own_window_is_allowed(client: TestClient, site_header: str) -> None:
    assert client.get("/health", headers={"sec-fetch-site": site_header}).status_code == 200


def test_cors_setting_is_ignored(client: TestClient) -> None:
    response = client.get("/health", headers={"origin": "http://localhost:3000"})

    assert "access-control-allow-origin" not in response.headers


def test_site_missing_or_built_for_other_address(site: Path) -> None:
    (site / "_next" / "static" / "a1b2.js").write_text('const api="http://localhost:8000"')
    with pytest.raises(DesktopError, match="PC 앱용"):
        create_desktop_app(Settings(_env_file=None), site)

    (site / "index.html").unlink()
    with pytest.raises(DesktopError, match="화면 파일이 없습니다"):
        create_desktop_app(Settings(_env_file=None), site)
