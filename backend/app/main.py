import logging
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.assembly import create_lifespan
from app.community.admin_router import router as community_admin_router
from app.community.router import router as community_router
from app.core.config import Settings, get_settings
from app.push.router import router as push_router
from app.services.chart.backtest_router import router as backtest_router
from app.services.chart.chart_router import router as chart_router
from app.services.chart.compare_router import router as compare_router
from app.services.chart.formula_router import router as formula_router
from app.services.chart.minutes_router import router as minutes_router
from app.services.chart.monthly_router import router as monthly_router
from app.services.company.dividends_router import router as dividends_router
from app.services.company.earnings_router import router as earnings_router
from app.services.company.feeds_router import router as feeds_router
from app.services.economy.economy_router import router as economy_router
from app.services.economy.rates_router import router as rates_router
from app.services.market.financials_router import router as financials_router
from app.services.market.overview_router import router as overview_router
from app.services.market.quote_router import router as quote_router
from app.services.market.ranking_router import router as ranking_router
from app.services.market.us_market_router import router as us_market_router
from app.user.auth_router import router as auth_router
from app.user.data_router import router as user_data_router
from app.visit.router import router as visit_router

# HTTP 클라이언트의 요청 로그(INFO)에는 쿼리 문자열의 인증키가 그대로 남는다
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


class Health(BaseModel):
    status: str
    app: Literal["chartline"]  # PC 앱이 같은 포트의 다른 프로그램과 구별한다(ADR 0020)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="chartline", version="0.1.0", lifespan=create_lifespan(settings))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(chart_router)
    app.include_router(formula_router)
    app.include_router(overview_router)
    app.include_router(rates_router)
    app.include_router(economy_router)
    app.include_router(ranking_router)
    app.include_router(quote_router)
    app.include_router(us_market_router)
    app.include_router(backtest_router)
    app.include_router(compare_router)
    app.include_router(minutes_router)
    app.include_router(monthly_router)
    app.include_router(dividends_router)
    app.include_router(earnings_router)
    app.include_router(feeds_router)
    app.include_router(financials_router)
    app.include_router(auth_router)
    app.include_router(user_data_router)
    app.include_router(push_router)
    app.include_router(visit_router)
    app.include_router(community_router)
    app.include_router(community_admin_router)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", app="chartline")

    return app
