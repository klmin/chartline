import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core.cache import TtlCache
from app.core.config import Settings, get_settings
from app.market.fixed import FixedSymbolSource
from app.market.http import ResilientHttp
from app.market.krx_listing import KrxListingSource
from app.market.router import router as market_router
from app.market.search import SymbolSearch
from app.market.yahoo_search import YahooSearchSource
from app.market.yfinance_candles import YFinanceCandles
from app.services.chart import ChartService

# HTTP 클라이언트의 요청 로그(INFO)에는 쿼리 문자열의 인증키가 그대로 남는다
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

USER_AGENT = "chartline/0.1"


class Health(BaseModel):
    status: str


def build_symbol_search(client: httpx2.AsyncClient, settings: Settings) -> SymbolSearch:
    key = settings.data_go_kr_service_key
    return SymbolSearch(
        [
            FixedSymbolSource(),
            KrxListingSource(
                ResilientHttp(client, name="data.go.kr", max_concurrency=2),
                key.get_secret_value() if key else None,
            ),
            YahooSearchSource(
                ResilientHttp(client, name="yahoo-search", max_concurrency=4),
                TtlCache(ttl_seconds=600, max_entries=512),
            ),
        ]
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx2.AsyncClient(
            timeout=settings.http_timeout_seconds, headers={"User-Agent": USER_AGENT}
        ) as client:
            # 테스트는 미리 넣어 둔다
            if not hasattr(app.state, "symbol_search"):
                app.state.symbol_search = build_symbol_search(client, settings)
            if not hasattr(app.state, "chart_service"):
                app.state.chart_service = ChartService(
                    YFinanceCandles(timeout_seconds=settings.http_timeout_seconds),
                    app.state.symbol_search,
                    TtlCache(ttl_seconds=3600, max_entries=256),
                )
            yield

    app = FastAPI(title="chartline", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(market_router)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok")

    return app


app = create_app()
