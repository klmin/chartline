"""공개 서버 앱(ADR 0035): 화면과 API 를 한 주소로 주고 요청 수를 제한한다.

uvicorn --factory app.public:create_public_app
"""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import Receive, Scope, Send

from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimit
from app.core.site import Site
from app.main import create_app

SITE = Path(__file__).resolve().parents[1] / "site"  # Dockerfile 이 화면을 넣어 두는 곳
REQUESTS_PER_MINUTE = 120  # 화면 하나가 열릴 때 10개쯤 부른다
PATH_REQUESTS_PER_MINUTE = {
    # 한 번에 종목을 40개까지 받아 종목마다 시세 제공처를 부른다. 화면은 관심종목이 바뀔 때와 5분~1시간마다 부른다
    "/api/market/dividends": 10,
    "/api/market/earnings": 10,
    "/api/market/filings": 10,
    "/api/symbols/{code}/profile": 30,  # 처음 보는 종목마다 시세 제공처를 부른다. 화면은 차트를 열 때 한 번 부른다
    "/api/symbols/{code}/minutes": 30,  # 1분마다 새로 받는다
    "/api/symbols/{code}/news": 10,  # 부를 때마다 하루 한도(ADR 0050)를 하나씩 쓴다
    "/api/visits": 60,  # 누구나 DB 에 쓰는 곳이다(ADR 0045)
    "/api/community/posts/{post_id}/view": 60,  # 이것도 그렇다(ADR 0049)
}


def create_public_app(settings: Settings | None = None, site: Path = SITE) -> FastAPI:
    settings = settings or get_settings()
    app = create_app(settings.model_copy(update={"cors_allow_origins": []}))
    app.mount("/api", missing_api)
    app.mount("/", Site(site))
    app.add_middleware(RateLimit, limit=REQUESTS_PER_MINUTE, path_limits=PATH_REQUESTS_PER_MINUTE)
    app.add_middleware(GZipMiddleware)  # GCP 의 로드 밸런서는 압축하지 않는다(ADR 0037)
    return app


async def missing_api(scope: Scope, receive: Receive, send: Send) -> None:
    """화면의 404 가 아니라 API 의 404 를 준다. 관리자 API 가 남에게 하는 답과 같다(ADR 0045)"""
    raise HTTPException(404, headers={"Cache-Control": "no-store"})
