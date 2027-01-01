from app.core.assembly import Assembly
from app.core.cache import TtlCache
from app.market.http import ResilientHttp, RetryPolicy
from app.market.krx_prices import KrxPrices
from app.market.sp500 import Sp500List
from app.market.treasury import TreasuryYields
from app.market.yahoo_closes import YahooCloses
from app.market.yahoo_quotes import YahooQuotes
from app.market.yahoo_stocks import YahooStocks
from app.market.yfinance_candles import YFinanceCandles
from app.services.chart.chart import ChartService
from app.services.company.financials import StatementService
from app.services.market.breadth import BreadthService
from app.services.market.etfs import CONCURRENCY as ETF_CONCURRENCY
from app.services.market.etfs import EtfService
from app.services.market.financials import FinancialsService
from app.services.market.overview import OverviewService
from app.services.market.quotes import QuoteService
from app.services.market.ranking import Market, MarketKey, RankingService, kr_market, us_market
from app.services.market.sentiment import SentimentService
from app.services.market.standings import StandingService
from app.services.market.trends import TrendService

STANDING_CONCURRENCY = 3
RETRY = RetryPolicy(attempts=2)  # 사용자 요청 안에서 도는 호출이라 재시도를 줄인다


def assemble_market(
    app: Assembly, chart: ChartService, statements: StatementService | None
) -> None:
    timeout = app.settings.http_timeout_seconds
    # 시황판과 관심종목이 동시 호출 제한을 함께 쓴다
    quotes = app.closing(YahooQuotes(timeout_seconds=timeout, retry=RETRY))
    app.provide(
        "overview_service",
        lambda: OverviewService(
            quotes,
            TtlCache(ttl_seconds=60),
            TreasuryYields(ResilientHttp(app.client, name="treasury.gov", retry=RETRY)),
            TtlCache(ttl_seconds=3600),  # 하루 한 번 나온다
        ),
    )
    quote_service = app.provide(
        "quote_service", lambda: QuoteService(quotes, TtlCache(ttl_seconds=60))
    )
    app.provide(
        "trend_service",
        lambda: TrendService(
            # 곁들이는 그림이 현재값 호출을 밀어내지 않게 스레드를 따로 둔다
            app.closing(YahooQuotes(timeout_seconds=timeout, max_concurrency=1, retry=RETRY)),
            TtlCache(ttl_seconds=3600),
        ),
    )
    app.provide(
        "standing_service",
        lambda: StandingService(
            # 차트의 캐시와 스레드를 쓰지 않게 따로 받는다
            app.closing(
                YFinanceCandles(
                    timeout_seconds=timeout / 2,  # 한 종목이 늦으면 표 전체가 기다린다
                    max_concurrency=STANDING_CONCURRENCY,
                    retry=RetryPolicy(attempts=1),
                )
            ),
            TtlCache(ttl_seconds=2 * 3600),
            concurrency=STANDING_CONCURRENCY,
        ),
    )
    app.provide("etf_service", lambda: build_etfs(app, quote_service))
    app.provide("breadth_service", lambda: build_breadth(app))
    app.provide("sentiment_service", lambda: SentimentService(chart, TtlCache(ttl_seconds=3600)))
    ranking = app.provide("ranking_service", lambda: build_ranking(app))
    app.provide(
        "financials_service", lambda: FinancialsService(statements, ranking) if statements else None
    )


def build_etfs(app: Assembly, quotes: QuoteService) -> EtfService:
    # 차트의 캐시와 스레드를 쓰지 않게 따로 받는다
    candles = YFinanceCandles(
        timeout_seconds=app.settings.http_timeout_seconds,
        max_concurrency=ETF_CONCURRENCY,
        retry=RETRY,
    )
    return app.closing(EtfService(app.closing(candles), quotes))


def build_breadth(app: Assembly) -> BreadthService:
    closes = YahooCloses(timeout_seconds=app.settings.http_timeout_seconds, retry=RETRY)
    constituents = Sp500List(ResilientHttp(app.client, name="github"))
    return app.closing(BreadthService(app.closing(closes), constituents))


def build_ranking(app: Assembly) -> RankingService:
    """인증키가 없으면 국내를 뺀다"""
    yahoo = YahooStocks(timeout_seconds=app.settings.http_timeout_seconds, retry=RETRY)
    markets: dict[MarketKey, Market] = {"us": us_market(app.closing(yahoo))}
    if key := app.settings.data_go_kr_service_key:
        http = ResilientHttp(app.client, name="data.go.kr", max_concurrency=1, retry=RETRY)
        markets["kr"] = kr_market(KrxPrices(http, key.get_secret_value()))
    return RankingService(markets)
