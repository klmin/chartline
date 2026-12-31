from app.core.assembly import Assembly
from app.core.cache import TtlCache
from app.market.http import RetryPolicy
from app.market.yahoo_earnings import YahooEarnings
from app.market.yfinance_candles import YFinanceCandles
from app.services.chart.chart import ChartService
from app.services.company.dividends import DividendService
from app.services.company.earnings import EarningsService
from app.services.company.earnings_schedule import RETRY_SECONDS, EarningsScheduleService
from app.services.company.trailing_dividends import TrailingDividendService

DIVIDEND_CONCURRENCY = 2
SCHEDULE_CONCURRENCY = 2


def assemble_company(app: Assembly, chart: ChartService) -> None:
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
