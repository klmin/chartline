import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

import httpx2
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core.cache import TtlCache
from app.core.config import Settings, get_settings
from app.market.bea import BeaReleases
from app.market.bea_table import BeaTable
from app.market.bls import BlsSeries
from app.market.effr import NewYorkFedRate
from app.market.fed import FedPress
from app.market.fixed import FixedSymbolSource
from app.market.http import ResilientHttp, RetryPolicy
from app.market.krx_listing import KrxListingSource
from app.market.krx_prices import KrxPrices
from app.market.popular import POPULAR_ENTRIES
from app.market.port import SeriesSource
from app.market.search import SOURCE_TIMEOUT_SECONDS, SymbolSearch
from app.market.sp500 import Sp500List
from app.market.treasury import TreasuryYields
from app.market.yahoo_closes import YahooCloses
from app.market.yahoo_earnings import YahooEarnings
from app.market.yahoo_quotes import YahooQuotes
from app.market.yahoo_search import YahooSearchSource
from app.market.yahoo_stocks import YahooStocks
from app.market.yfinance_candles import YFinanceCandles
from app.services.chart.backtest import BacktestService
from app.services.chart.backtest_router import router as backtest_router
from app.services.chart.chart import ChartService
from app.services.chart.chart_router import router as market_router
from app.services.chart.compare import CompareService
from app.services.chart.compare_router import router as compare_router
from app.services.chart.formula_router import router as formula_router
from app.services.chart.monthly import MonthlyService
from app.services.chart.monthly_router import router as monthly_router
from app.services.company.dividends import DividendService
from app.services.company.dividends_router import router as dividends_router
from app.services.company.earnings import EarningsService
from app.services.company.earnings_router import router as earnings_router
from app.services.company.earnings_schedule import RETRY_SECONDS, EarningsScheduleService
from app.services.company.trailing_dividends import TrailingDividendService
from app.services.economy.economy import EconomyService, Group
from app.services.economy.economy_router import router as economy_router
from app.services.economy.rates import FedRatesService
from app.services.economy.rates_router import router as rates_router
from app.services.market.breadth import BreadthService
from app.services.market.etfs import CONCURRENCY as ETF_CONCURRENCY
from app.services.market.etfs import EtfService
from app.services.market.overview import OverviewService
from app.services.market.overview_router import router as overview_router
from app.services.market.quote_router import router as quote_router
from app.services.market.quotes import QuoteService
from app.services.market.ranking import Market, MarketKey, RankingService, kr_market, us_market
from app.services.market.ranking_router import router as ranking_router
from app.services.market.sentiment import SentimentService
from app.services.market.trends import TrendService
from app.services.market.us_market_router import router as us_market_router
from app.user.auth import open_auth
from app.user.auth_router import router as auth_router

# HTTP 클라이언트의 요청 로그(INFO)에는 쿼리 문자열의 인증키가 그대로 남는다
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

USER_AGENT = "chartline/0.1"
DIVIDEND_CONCURRENCY = 2
SCHEDULE_CONCURRENCY = 2


class Health(BaseModel):
    status: str
    app: Literal["chartline"]  # PC 앱이 같은 포트의 다른 프로그램과 구별한다(ADR 0020)


def build_symbol_search(
    client: httpx2.AsyncClient, settings: Settings
) -> tuple[SymbolSearch, KrxListingSource, YahooSearchSource]:
    key = settings.data_go_kr_service_key
    krx = KrxListingSource(
        ResilientHttp(client, name="data.go.kr", max_concurrency=2),
        key.get_secret_value() if key else None,
    )
    yahoo = YahooSearchSource(
        TtlCache(ttl_seconds=600, max_entries=512),
        # 사용자 요청 안에서 도는 호출이라 재시도를 줄이고, 검색이 기다리는 만큼만 스레드를 잡아 둔다
        timeout_seconds=SOURCE_TIMEOUT_SECONDS,
        retry=RetryPolicy(attempts=2),
    )
    # 국내 전체 목록이 있으면 그쪽 이름을 쓴다
    popular = FixedSymbolSource(POPULAR_ENTRIES)
    return SymbolSearch([FixedSymbolSource(), krx, popular, yahoo]), krx, yahoo


def build_ranking(
    client: httpx2.AsyncClient, settings: Settings
) -> tuple[RankingService, YahooStocks]:
    """인증키가 없으면 국내를 뺀다"""
    retry = RetryPolicy(attempts=2)
    yahoo = YahooStocks(timeout_seconds=settings.http_timeout_seconds, retry=retry)
    markets: dict[MarketKey, Market] = {"us": us_market(yahoo)}
    if key := settings.data_go_kr_service_key:
        http = ResilientHttp(client, name="data.go.kr", max_concurrency=1, retry=retry)
        markets["kr"] = kr_market(KrxPrices(http, key.get_secret_value()))
    return RankingService(markets), yahoo


def build_series_sources(
    client: httpx2.AsyncClient, settings: Settings
) -> dict[Group, SeriesSource]:
    """키가 있는 기관만"""
    retry = RetryPolicy(attempts=2)
    sources: dict[Group, SeriesSource] = {}
    if key := settings.bls_api_key:
        sources["labor"] = BlsSeries(ResilientHttp(client, name="bls.gov", retry=retry), key)
    if key := settings.bea_api_key:
        bea = ResilientHttp(client, name="bea.gov", retry=retry)
        sources["pce"] = BeaTable(bea, key, "T20804", "M")  # PCE 물가지수
        sources["gdp"] = BeaTable(bea, key, "T10101", "Q")  # 실질 GDP 의 전기비 연율
    return sources


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with (
            httpx2.AsyncClient(
                timeout=settings.http_timeout_seconds, headers={"User-Agent": USER_AGENT}
            ) as client,
            open_auth(settings) as auth,
        ):
            app.state.auth = auth
            krx, yahoo_search, candles, quotes, trends = None, None, None, None, None
            recent_candles, earnings, futures, stocks = None, None, None, None
            closes, etf_candles, etfs, breadth = None, None, None, None
            if not hasattr(app.state, "symbol_search"):  # 테스트는 미리 넣어 둔다
                app.state.symbol_search, krx, yahoo_search = build_symbol_search(client, settings)
                krx.refresh_in_background()  # 첫 목록을 미리 받는다(검색은 기다리지 않는다)
            if not hasattr(app.state, "chart_service"):
                candles = YFinanceCandles(timeout_seconds=settings.http_timeout_seconds)
                app.state.chart_service = ChartService(
                    candles,
                    app.state.symbol_search,
                    # 전체 기간이라 하나가 수천~만 봉이다. 많이 두지 않는다
                    TtlCache(ttl_seconds=3600, max_entries=32),
                )
            if not hasattr(app.state, "compare_service"):
                app.state.compare_service = CompareService(app.state.chart_service)
            if not hasattr(app.state, "monthly_service"):
                app.state.monthly_service = MonthlyService(app.state.chart_service)
            if not hasattr(app.state, "dividend_service"):
                app.state.dividend_service = DividendService(app.state.chart_service)
            if not hasattr(app.state, "earnings_service"):
                earnings = YahooEarnings(
                    timeout_seconds=settings.http_timeout_seconds,
                    max_concurrency=SCHEDULE_CONCURRENCY + 1,  # 일정을 받는 동안에도 차트가 쓴다
                    retry=RetryPolicy(attempts=2),
                )
                app.state.earnings_service = EarningsService(
                    earnings, TtlCache(ttl_seconds=12 * 3600)
                )
            if not hasattr(app.state, "earnings_schedule_service"):
                app.state.earnings_schedule_service = EarningsScheduleService(
                    app.state.earnings_service,
                    TtlCache(ttl_seconds=RETRY_SECONDS),
                    concurrency=SCHEDULE_CONCURRENCY,
                )
            if not hasattr(app.state, "trailing_dividend_service"):
                # 보유 종목이 많아도 차트의 호출을 밀어내지 않게 스레드를 따로 둔다
                recent_candles = YFinanceCandles(
                    timeout_seconds=settings.http_timeout_seconds,
                    max_concurrency=DIVIDEND_CONCURRENCY,
                    retry=RetryPolicy(attempts=2),
                )
                app.state.trailing_dividend_service = TrailingDividendService(
                    recent_candles,
                    TtlCache(ttl_seconds=12 * 3600),
                    concurrency=DIVIDEND_CONCURRENCY,
                )
            if not hasattr(app.state, "sentiment_service"):
                app.state.sentiment_service = SentimentService(
                    app.state.chart_service, TtlCache(ttl_seconds=3600)
                )
            if not hasattr(app.state, "backtest_service"):
                app.state.backtest_service = BacktestService(
                    app.state.chart_service, TtlCache(ttl_seconds=3600, max_entries=128)
                )
            if not hasattr(app.state, "overview_service"):
                # 사용자 요청 안에서 도는 호출이라 재시도를 줄인다. 시황판과 관심종목이 동시 호출 제한을 함께 쓴다
                quotes = YahooQuotes(
                    timeout_seconds=settings.http_timeout_seconds, retry=RetryPolicy(attempts=2)
                )
                # 곁들이는 그림이 현재값 호출을 밀어내지 않게 스레드를 따로 둔다
                trends = YahooQuotes(
                    timeout_seconds=settings.http_timeout_seconds,
                    max_concurrency=1,
                    retry=RetryPolicy(attempts=2),
                )
                treasury = ResilientHttp(client, name="treasury.gov", retry=RetryPolicy(attempts=2))
                app.state.overview_service = OverviewService(
                    quotes,
                    TtlCache(ttl_seconds=60),
                    TreasuryYields(treasury),
                    TtlCache(ttl_seconds=3600),  # 하루 한 번 나온다
                )
                app.state.quote_service = QuoteService(quotes, TtlCache(ttl_seconds=60))
                app.state.trend_service = TrendService(trends, TtlCache(ttl_seconds=3600))
                closes = YahooCloses(
                    timeout_seconds=settings.http_timeout_seconds, retry=RetryPolicy(attempts=2)
                )
                # 차트의 캐시와 스레드를 쓰지 않게 따로 받는다
                etf_candles = YFinanceCandles(
                    timeout_seconds=settings.http_timeout_seconds,
                    max_concurrency=ETF_CONCURRENCY,
                    retry=RetryPolicy(attempts=2),
                )
                etfs = app.state.etf_service = EtfService(etf_candles, app.state.quote_service)
                breadth = BreadthService(closes, Sp500List(ResilientHttp(client, name="github")))
                app.state.breadth_service = breadth
            if not hasattr(app.state, "fed_rates_service"):
                retry = RetryPolicy(attempts=2)
                if settings.fed_outlook_enabled:
                    futures = YahooQuotes(
                        timeout_seconds=settings.http_timeout_seconds,
                        max_concurrency=1,
                        retry=retry,
                    )
                app.state.fed_rates_service = FedRatesService(
                    NewYorkFedRate(ResilientHttp(client, name="newyorkfed.org", retry=retry)),
                    BeaReleases(ResilientHttp(client, name="bea.gov", retry=retry)),
                    FedPress(ResilientHttp(client, name="federalreserve.gov", retry=retry)),
                    futures,
                )
            if not hasattr(app.state, "economy_service"):
                retry = RetryPolicy(attempts=2)
                app.state.economy_service = EconomyService(
                    build_series_sources(client, settings),
                    BeaReleases(ResilientHttp(client, name="bea.gov", retry=retry)),
                    NewYorkFedRate(ResilientHttp(client, name="newyorkfed.org", retry=retry)),
                )
            if not hasattr(app.state, "ranking_service"):
                app.state.ranking_service, stocks = build_ranking(client, settings)
            try:
                yield
            finally:
                if krx is not None:
                    await krx.aclose()
                if breadth is not None:
                    await breadth.aclose()
                if etfs is not None:
                    await etfs.aclose()
                if closes is not None:
                    closes.close()
                if etf_candles is not None:
                    etf_candles.close()
                if yahoo_search is not None:
                    yahoo_search.close()
                if candles is not None:
                    candles.close()
                if earnings is not None:
                    earnings.close()
                if recent_candles is not None:
                    recent_candles.close()
                if quotes is not None:
                    quotes.close()
                if trends is not None:
                    trends.close()
                if futures is not None:
                    futures.close()
                if stocks is not None:
                    stocks.close()

    app = FastAPI(title="chartline", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(market_router)
    app.include_router(formula_router)
    app.include_router(overview_router)
    app.include_router(rates_router)
    app.include_router(economy_router)
    app.include_router(ranking_router)
    app.include_router(quote_router)
    app.include_router(us_market_router)
    app.include_router(backtest_router)
    app.include_router(compare_router)
    app.include_router(monthly_router)
    app.include_router(dividends_router)
    app.include_router(earnings_router)
    app.include_router(auth_router)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", app="chartline")

    return app
