"""화면 파일과 API 를 한 주소로 준다. 이 PC 에서 이 주소로 연 화면의 요청만 받는다."""

import mimetypes
import os
from pathlib import Path

from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import Settings
from app.desktop import DesktopError
from app.main import create_app

# 관심종목과 설정이 주소별로 저장되므로 바꾸지 않는다. frontend/scripts/build-desktop.mjs 와 같아야 한다
HOST = "127.0.0.1"
PORT = 18765
ORIGIN = f"http://{HOST}:{PORT}"

HASHED_FILES = "/_next/static/"  # 이름에 내용의 해시가 들어 있다


def create_desktop_app(settings: Settings, site: Path) -> FastAPI:
    check_site(site)
    app = create_app(settings.model_copy(update={"cors_allow_origins": []}))
    app.mount("/", Site(directory=site, html=True))
    app.add_middleware(LocalOnly)
    return app


def check_site(site: Path) -> None:
    if not (site / "index.html").is_file():
        raise DesktopError(f"화면 파일이 없습니다: {site}")
    scripts = (site / HASHED_FILES.strip("/")).rglob("*.js")
    if not any(ORIGIN.encode() in script.read_bytes() for script in scripts):
        raise DesktopError(f"PC 앱용으로 만든 화면이 아닙니다: {site}")


class Site(StaticFiles):
    """정적 내보내기 결과. `/chart` 는 `chart.html` 로 준다."""

    def __init__(self, *, directory: Path, html: bool) -> None:
        super().__init__(directory=directory, html=html)
        # 윈도우는 레지스트리의 값을 쓰는데, .js 가 text/plain 이면 브라우저가 실행하지 않는다
        mimetypes.add_type("text/javascript", ".js")
        mimetypes.add_type("text/css", ".css")

    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        full_path, stat = super().lookup_path(f"{path}.html")
        return (full_path, stat) if stat else super().lookup_path(path)

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        # 새 버전에서 옛 화면이 뜨지 않게, 해시가 없는 파일은 매번 바뀌었는지 묻게 한다
        hashed = scope["path"].startswith(HASHED_FILES) and response.status_code < 400
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if hashed else "no-cache"
        )
        return response


class LocalOnly:
    """다른 웹사이트가 이 서버의 응답을 읽거나 시세 호출을 일으키지 못하게 한다."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            # 도메인을 127.0.0.1 로 돌린 사이트는 Host 에 그 도메인이 남는다
            if (
                headers.get("host") != f"{HOST}:{PORT}"
                or headers.get("sec-fetch-site") == "cross-site"
            ):
                await PlainTextResponse("Forbidden", 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)
