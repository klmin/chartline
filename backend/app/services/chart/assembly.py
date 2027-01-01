from app.core.assembly import Assembly
from app.core.cache import TtlCache
from app.market.fixed import FixedSymbolSource
from app.market.http import ResilientHttp, RetryPolicy
from app.market.krx_listing import KrxListingSource
from app.market.popular import POPULAR_ENTRIES
from app.market.search import SOURCE_TIMEOUT_SECONDS, SymbolSearch
from app.market.yahoo_search import YahooSearchSource
from app.market.yfinance_candles import YFinanceCandles
from app.market.yfinance_minutes import YFinanceMinutes
from app.services.chart.backtest import BacktestService
from app.services.chart.chart import ChartService
from app.services.chart.compare import CompareService
from app.services.chart.minutes import MinuteService
from app.services.chart.monthly import MonthlyService


def assemble_chart(app: Assembly) -> ChartService:
    search = app.provide("symbol_search", lambda: build_symbol_search(app))
    chart = app.provide(
        "chart_service",
        lambda: ChartService(
            app.closing(YFinanceCandles(timeout_seconds=app.settings.http_timeout_seconds)),
            search,
            # 전체 기간이라 하나가 수천~만 봉이다. 많이 두지 않는다
            TtlCache(ttl_seconds=3600, max_entries=32),
        ),
    )
    app.provide(
        "minute_service",
        lambda: MinuteService(
            app.closing(
                YFinanceMinutes(
                    timeout_seconds=app.settings.http_timeout_seconds,
                    retry=RetryPolicy(attempts=2),
                )
            ),
            # 화면이 1분마다 새로 받는다. 하나가 많으면 4천 봉이라 많이 두지 않는다
            TtlCache(ttl_seconds=55, max_entries=48),
        ),
    )
    app.provide("compare_service", lambda: CompareService(chart))
    app.provide("monthly_service", lambda: MonthlyService(chart))
    app.provide(
        "backtest_service",
        lambda: BacktestService(chart, TtlCache(ttl_seconds=3600, max_entries=128)),
    )
    return chart


def build_symbol_search(app: Assembly) -> SymbolSearch:
    key = app.settings.data_go_kr_service_key
    yahoo = app.closing(
        YahooSearchSource(
            TtlCache(ttl_seconds=600, max_entries=512),
            # 사용자 요청 안에서 도는 호출이라 재시도를 줄이고, 검색이 기다리는 만큼만 스레드를 잡아 둔다
            timeout_seconds=SOURCE_TIMEOUT_SECONDS,
            retry=RetryPolicy(attempts=2),
        )
    )
    krx = app.closing(
        KrxListingSource(
            ResilientHttp(app.client, name="data.go.kr", max_concurrency=2),
            key.get_secret_value() if key else None,
        )
    )
    krx.refresh_in_background()  # 첫 목록을 미리 받는다(검색은 기다리지 않는다)
    # 국내 전체 목록이 있으면 그쪽 이름을 쓴다
    popular = FixedSymbolSource(POPULAR_ENTRIES)
    return SymbolSearch([FixedSymbolSource(), krx, popular, yahoo])
