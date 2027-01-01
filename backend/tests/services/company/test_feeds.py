from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.cache import TtlCache
from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.market.schemas import Filing, NewsItem, Symbol
from app.services.company.feeds import NEWS_PER_IP, FilingService, NewsLimitError, NewsService

FILING = Filing(day=date(2026, 12, 30), title="사업보고서", filer="삼성전자", url="https://a.b/1")
NEWS = NewsItem(title="기사", url="https://a.b/2", at=datetime(2026, 12, 30, tzinfo=UTC))


def filing_service(source: AsyncMock) -> FilingService:
    source.name = "공시"
    return FilingService(
        source, TtlCache(ttl_seconds=600), now=lambda: datetime(2026, 12, 31, 16, tzinfo=UTC)
    )


def news_service(source: AsyncMock) -> NewsService:
    source.name = "뉴스"
    chart = AsyncMock()
    chart.symbol.return_value = Symbol(code="NVDA", name="엔비디아", market="NASDAQ", kind="stock")
    return NewsService(source, chart)


def browser(filings: FilingService | None, news: NewsService | None) -> TestClient:
    app = create_app(Settings(_env_file=None))
    app.state.filing_service, app.state.news_service = filings, news
    return TestClient(app)


async def test_filings_are_kept_for_a_while() -> None:
    source = AsyncMock()
    source.filings.return_value = [FILING]
    service = filing_service(source)

    assert (await service.filings("005930.KS")).items == [FILING]
    await service.filings("005930.KS")

    source.filings.assert_awaited_once_with("005930", date(2026, 1, 1), 10)  # 서울은 이미 새해다


async def test_news_is_asked_every_time() -> None:
    """약관이 캐시를 막는다"""
    source = AsyncMock()
    source.search.return_value = [NEWS]
    service = news_service(source)

    first = await service.news("NVDA", "1")
    assert first is not None
    assert first.query == "엔비디아 주가"
    await service.news("NVDA", "1")

    assert source.search.await_count == 2


async def test_one_person_cannot_spend_the_day() -> None:
    now = datetime(2026, 12, 31, tzinfo=UTC)
    chart = AsyncMock()
    chart.symbol.return_value = Symbol(code="NVDA", name="엔비디아", market="NASDAQ", kind="stock")
    source = AsyncMock()
    source.name, source.search.return_value = "뉴스", []
    service = NewsService(source, chart, now=lambda: now)
    for _ in range(NEWS_PER_IP):
        await service.news("NVDA", "1")
    with pytest.raises(NewsLimitError):
        await service.news("NVDA", "1")
    await service.news("NVDA", "2")

    now += timedelta(days=1)
    await service.news("NVDA", "1")


@pytest.mark.parametrize(
    "symbol",
    [
        Symbol(code="ZZ0", name="ZZ0", market="", kind="stock"),
        Symbol(code="^GSPC", name="S&P 500", market="INDEX", kind="index"),
    ],
)
async def test_only_known_stocks_are_searched(symbol: Symbol) -> None:
    source, chart = AsyncMock(), AsyncMock()
    chart.symbol.return_value = symbol
    assert await NewsService(source, chart).news(symbol.code, "1") is None
    source.search.assert_not_awaited()


def test_says_what_is_on() -> None:
    source = AsyncMock()
    source.filings.return_value = [FILING]
    with browser(filing_service(source), None) as client:
        assert client.get("/api/feeds").json() == {"filings": True, "news": False}
        assert client.get("/api/symbols/005930.KS/filings").json()["source"] == "공시"
        assert client.get("/api/symbols/AAPL/filings").status_code == 422
        assert client.get("/api/symbols/AAPL/news").status_code == 404


def test_news_is_not_stored_on_the_way() -> None:
    source = AsyncMock()
    source.search.return_value = [NEWS]
    with browser(None, news_service(source)) as client:
        response = client.get("/api/symbols/nvda/news")
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["items"][0]["title"] == "기사"
        assert client.get("/api/symbols/005930.KS/filings").status_code == 404


def test_provider_failure() -> None:
    source = AsyncMock()
    source.filings.side_effect = source.search.side_effect = ProviderError("x")
    with browser(filing_service(source), news_service(source)) as client:
        assert client.get("/api/symbols/005930.KS/filings").status_code == 502
        assert client.get("/api/symbols/NVDA/news").status_code == 502


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        ({}, {"filings": False, "news": False}),
        ({"dart_api_key": "a"}, {"filings": True, "news": False}),
        ({"naver_client_id": "a"}, {"filings": False, "news": False}),
        ({"naver_client_id": "a", "naver_client_secret": "b"}, {"filings": False, "news": True}),
    ],
)
def test_keys_turn_them_on(keys: dict[str, str], expected: dict[str, bool]) -> None:
    settings = Settings(_env_file=None).model_copy(
        update={name: SecretStr(value) for name, value in keys.items()}
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/feeds").json() == expected
