from app.core.assembly import Assembly
from app.core.cache import TtlCache
from app.market.dart import DartFilings
from app.market.http import ResilientHttp, RetryPolicy
from app.market.naver_news import NaverNews
from app.market.yahoo_earnings import YahooEarnings
from app.market.yfinance_candles import YFinanceCandles
from app.services.chart.chart import ChartService
from app.services.company.dividends import DividendService
from app.services.company.earnings import EarningsService
from app.services.company.earnings_schedule import RETRY_SECONDS, EarningsScheduleService
from app.services.company.feeds import FilingService, NewsService
from app.services.company.financials import StatementService
from app.services.company.trailing_dividends import TrailingDividendService

DIVIDEND_CONCURRENCY = 2
SCHEDULE_CONCURRENCY = 2


def assemble_company(app: Assembly, chart: ChartService) -> StatementService | None:
    timeout, retry = app.settings.http_timeout_seconds, RetryPolicy(attempts=2)
    app.provide("dividend_service", lambda: DividendService(chart))
    earnings = app.provide(
        "earnings_service",
        lambda: EarningsService(
            app.closing(
                YahooEarnings(
                    timeout_seconds=timeout,
                    max_concurrency=SCHEDULE_CONCURRENCY + 1,  # 일정을 받는 동안에도 차트가 쓴다
                    retry=retry,
                )
            ),
            TtlCache(ttl_seconds=12 * 3600),
            TtlCache(ttl_seconds=12 * 3600),
        ),
    )
    app.provide(
        "earnings_schedule_service",
        lambda: EarningsScheduleService(
            earnings, TtlCache(ttl_seconds=RETRY_SECONDS), concurrency=SCHEDULE_CONCURRENCY
        ),
    )
    app.provide(
        "trailing_dividend_service",
        lambda: TrailingDividendService(
            # 보유 종목이 많아도 차트의 호출을 밀어내지 않게 스레드를 따로 둔다
            app.closing(
                YFinanceCandles(
                    timeout_seconds=timeout, max_concurrency=DIVIDEND_CONCURRENCY, retry=retry
                )
            ),
            TtlCache(ttl_seconds=12 * 3600),
            concurrency=DIVIDEND_CONCURRENCY,
        ),
    )
    dart = build_dart(app)
    app.provide(
        "filing_service",
        lambda: FilingService(dart, TtlCache(ttl_seconds=600, max_entries=8192)) if dart else None,
    )
    statements = app.provide(
        "statement_service",
        lambda: (
            StatementService(dart, TtlCache(ttl_seconds=12 * 3600, max_entries=8192))
            if dart
            else None
        ),
    )
    app.provide("news_service", lambda: build_news(app, chart))
    return statements


def build_dart(app: Assembly) -> DartFilings | None:
    key = app.settings.dart_api_key
    if not key:
        return None
    http = ResilientHttp(app.client, name="opendart", retry=RetryPolicy(attempts=2))
    return app.closing(DartFilings(http, key))


def build_news(app: Assembly, chart: ChartService) -> NewsService | None:
    client_id, secret = app.settings.naver_client_id, app.settings.naver_client_secret
    if not (client_id and secret):
        return None
    # 하루 한도가 작아 다시 부르지 않는다
    http = ResilientHttp(app.client, name="naver", retry=RetryPolicy(attempts=1))
    return NewsService(NaverNews(http, client_id, secret), chart)
