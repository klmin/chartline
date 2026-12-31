import httpx2

from app.core.assembly import Assembly
from app.core.config import Settings
from app.market.bea import BeaReleases
from app.market.bea_table import BeaTable
from app.market.bls import BlsSeries
from app.market.effr import NewYorkFedRate
from app.market.fed import FedPress
from app.market.http import ResilientHttp, RetryPolicy
from app.market.port import SeriesSource
from app.market.yahoo_quotes import YahooQuotes
from app.services.economy.economy import EconomyService, Group
from app.services.economy.rates import FedRatesService

RETRY = RetryPolicy(attempts=2)


def assemble_economy(app: Assembly) -> None:
    app.provide("fed_rates_service", lambda: build_fed_rates(app))
    app.provide(
        "economy_service",
        lambda: EconomyService(
            build_series_sources(app.client, app.settings),
            BeaReleases(ResilientHttp(app.client, name="bea.gov", retry=RETRY)),
            NewYorkFedRate(ResilientHttp(app.client, name="newyorkfed.org", retry=RETRY)),
        ),
    )


def build_fed_rates(app: Assembly) -> FedRatesService:
    futures = None
    if app.settings.fed_outlook_enabled:
        futures = app.closing(
            YahooQuotes(
                timeout_seconds=app.settings.http_timeout_seconds, max_concurrency=1, retry=RETRY
            )
        )
    return FedRatesService(
        NewYorkFedRate(ResilientHttp(app.client, name="newyorkfed.org", retry=RETRY)),
        BeaReleases(ResilientHttp(app.client, name="bea.gov", retry=RETRY)),
        FedPress(ResilientHttp(app.client, name="federalreserve.gov", retry=RETRY)),
        futures,
    )


def build_series_sources(
    client: httpx2.AsyncClient, settings: Settings
) -> dict[Group, SeriesSource]:
    """키가 있는 기관만"""
    sources: dict[Group, SeriesSource] = {}
    if key := settings.bls_api_key:
        sources["labor"] = BlsSeries(ResilientHttp(client, name="bls.gov", retry=RETRY), key)
    if key := settings.bea_api_key:
        bea = ResilientHttp(client, name="bea.gov", retry=RETRY)
        sources["pce"] = BeaTable(bea, key, "T20804", "M")  # PCE 물가지수
        sources["gdp"] = BeaTable(bea, key, "T10101", "Q")  # 실질 GDP 의 전기비 연율
    return sources
