"""공개 서버 앱(ADR 0035): 화면과 API 를 한 주소로 주고 요청 수를 제한한다.

uvicorn --factory app.public:create_public_app
"""

from pathlib import Path

from fastapi import FastAPI

from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimit
from app.core.site import Site
from app.main import create_app

SITE = Path(__file__).resolve().parents[1] / "site"  # Dockerfile 이 화면을 넣어 두는 곳
REQUESTS_PER_MINUTE = 120  # 화면 하나가 열릴 때 10개쯤 부른다


def create_public_app(settings: Settings | None = None, site: Path = SITE) -> FastAPI:
    settings = settings or get_settings()
    app = create_app(settings.model_copy(update={"cors_allow_origins": []}))
    app.mount("/", Site(site))
    app.add_middleware(RateLimit, limit=REQUESTS_PER_MINUTE)
    return app
