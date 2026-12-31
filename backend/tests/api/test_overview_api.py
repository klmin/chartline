import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.core.config import get_settings
from app.main import create_app
from app.market.http import ProviderError, RetryPolicy
from app.market.port import QuoteSource, YieldSource
from app.market.search import SymbolSearch
from app.services.market.overview import MarketOverview, OverviewService
from tests.market.fakes import FakeYields
from tests.services.market.test_overview import FakeQuotes, quote


def get(source: FakeQuotes) -> tuple[int, object]:
    app = create_app()
    app.state.overview_service = OverviewService(
        source, TtlCache(ttl_seconds=60), FakeYields(), TtlCache(ttl_seconds=60)
    )
    response = TestClient(app).get(
        "/api/market/overview"
    )  # lifespan 을 켜지 않아 외부를 부르지 않는다
    return response.status_code, response.json()


def test_overview() -> None:
    status, body = get(FakeQuotes(quote("^KS11")))

    assert status == 200
    assert isinstance(body, dict)
    assert body["source"] == "fake"
    assert [g["name"] for g in body["groups"]] == [
        "미국",
        "아시아·유럽",
        "환율",
        "미 국채 금리",
        "원자재",
        "코인",
    ]
    assert body["groups"][1]["items"][:2] == [
        {
            "code": "^KS11",
            "name": "코스피",
            "unit": "price",
            "has_chart": True,
            "quote": {
                "price": 110.0,
                "change": 10.0,
                "change_rate": 0.1,
                "at": "2026-12-23T11:05:40Z",
                "session": None,
                "extended": None,
            },
        },
        {"code": "^KQ11", "name": "코스닥", "unit": "price", "has_chart": True, "quote": None},
    ]
    assert body["groups"][3]["items"][0] == {
        "code": "US2Y",
        "name": "미 국채 2년",
        "unit": "percent",
        "has_chart": False,
        "quote": {
            "price": 4.85,
            "change": -0.01,
            "change_rate": None,
            "at": "2026-12-24",
            "session": None,
            "extended": None,
        },
    }


@pytest.mark.parametrize(
    "source", [FakeQuotes(), FakeQuotes(error=ProviderError("yahoo-quote: timeout"))]
)
def test_provider_failure_is_502_without_details(source: FakeQuotes) -> None:
    status, body = get(source)

    assert status == 502
    assert "yahoo" not in str(body)


def test_app_wires_and_closes_yahoo_quotes(monkeypatch: pytest.MonkeyPatch) -> None:
    """실제 조립: 60초 캐시, 재시도 2회, 앱이 끝나면 스레드 풀을 닫는다"""
    made: list[tuple[str, object]] = []

    class Source(FakeQuotes):
        def __init__(self, **kwargs: object) -> None:
            super().__init__(quote("^GSPC"))
            made.append(("open", kwargs))

        def close(self) -> None:
            made.append(("close", None))

    ttls: list[float] = []

    class Service(OverviewService):
        def __init__(
            self,
            source: QuoteSource,
            cache: TtlCache[str, MarketOverview],
            yields: YieldSource,
            yield_cache: TtlCache[str, bool],
        ) -> None:
            super().__init__(source, cache, yields, yield_cache)
            ttls.extend((cache._ttl, yield_cache._ttl))

    for feature in ("market", "economy"):
        monkeypatch.setattr(f"app.services.{feature}.assembly.YahooQuotes", Source)
    monkeypatch.setattr("app.services.market.assembly.TreasuryYields", lambda http: FakeYields())
    monkeypatch.setattr("app.services.market.assembly.OverviewService", Service)
    app = create_app()
    app.state.symbol_search = SymbolSearch([])
    app.state.chart_service = None
    with TestClient(app) as client:
        assert client.get("/api/market/overview").status_code == 200
        assert client.get("/api/market/quotes?codes=^GSPC").json()["items"][0]["quote"]
        timeout = get_settings().http_timeout_seconds
        options = {"timeout_seconds": timeout, "retry": RetryPolicy(attempts=2)}
        # 추세선과 금리 선물은 현재값을 밀어내지 않게 따로 한 번에 하나씩 부른다
        assert made == [("open", options), *[("open", options | {"max_concurrency": 1})] * 2]
    assert made[3:] == [("close", None)] * 3
    assert ttls == [60, 3600]
