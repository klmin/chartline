"""프론트의 정적 화면을 API 와 한 주소로 준다. PC 앱(ADR 0020)과 공개 서버(ADR 0035)가 함께 쓴다."""

import mimetypes
import os
from pathlib import Path

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

HASHED_FILES = "/_next/static/"  # 이름에 내용의 해시가 들어 있다


class Site(StaticFiles):
    """정적 내보내기 결과. `/chart` 는 `chart.html` 로 준다."""

    def __init__(self, directory: Path) -> None:
        super().__init__(directory=directory, html=True)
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
