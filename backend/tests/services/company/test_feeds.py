import asyncio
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
from app.services.company.feeds import NEWS_PER_IP, DailyLimitError, FilingService, NewsService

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

    assert (await service.filings("005930.KS", "1")).items == [FILING]
    await service.filings("005930.KS", "1")

    source.filings.assert_awaited_once_with("005930", date(2026, 1, 1), 10)  # 서울은 이미 새해다


async def test_recent_filings_of_many_stocks() -> None:
    def on(day: int, number: int, title: str) -> Filing:
        url = f"https://a.b/{number}"
        return Filing(day=date(2026, 12, day), title=title, filer="회사", url=url)

    holding = "임원소유상황보고서"
    common = [on(31, 5, holding), on(30, 4, holding), on(29, 2, "배당"), on(29, 1, "배당")]
    found = {"000010": common, "000015": common, "000020": [on(31, 7, holding)], "000030": []}

    async def filings(code: str, since: date, limit: int) -> list[Filing]:
        assert (since, limit) == (date(2026, 12, 25), 100)  # 서울의 오늘(1월 1일)에서 7일 전
        if code not in found:
            raise ProviderError("장애")
        return found[code]

    source = AsyncMock()
    source.filings.side_effect = filings
    codes = ["000010.KS", "000015.KS", "000020.KQ", "000030.KS", "000090.KS"]
    result = await filing_service(source).recent(codes, "1")

    # 지분 보고만 묶고, 우선주(000015)의 같은 공시는 되풀이하지 않는다
    assert [(i.code, i.filing.url[-1], i.count) for i in result.items] == [
        ("000020.KQ", "7", 1),
        ("000010.KS", "5", 2),
        ("000010.KS", "2", 1),
        ("000010.KS", "1", 1),
    ]
    assert (result.failed, result.days) == (1, 7)


async def test_recent_filings_stop_asking_a_broken_provider() -> None:
    source = AsyncMock()
    source.filings.side_effect = ProviderError("장애")
    result = await filing_service(source).recent([f"{n:06}.KS" for n in range(40)], "1")

    assert (result.items, result.failed) == ([], 40)
    assert source.filings.await_count <= 4


def test_recent_filings_ask_only_korean_stocks() -> None:
    source = AsyncMock()
    source.filings.return_value = [FILING]
    client = browser(filing_service(source), None)

    response = client.get("/api/market/filings?codes=AAPL,005930.ks,^GSPC")
    assert [item["code"] for item in response.json()["items"]] == ["005930.KS"]
    assert client.get("/api/market/filings?codes=" + "1," * 3).status_code == 422
    assert browser(None, None).get("/api/market/filings?codes=005930.KS").status_code == 404


async def test_recent_filings_share_one_call_and_remember_failures() -> None:
    async def filings(code: str, since: date, limit: int) -> list[Filing]:
        await asyncio.sleep(0)
        if code == "000002":
            raise ProviderError("장애")
        return [FILING]

    source = AsyncMock()
    source.filings.side_effect = filings
    service = filing_service(source)
    await asyncio.gather(*(service.recent(["000001.KS", "000002.KS"], "1") for _ in range(5)))

    assert source.filings.await_count == 2
    await asyncio.gather(*(service.recent(["000003.KS"], "1") for _ in range(5)))
    assert source.filings.await_count == 3


async def test_filings_stop_at_the_daily_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.company.feeds.FILINGS_PER_IP", 2)
    source = AsyncMock()
    source.filings.return_value = []
    service = filing_service(source)

    result = await service.recent(["000001.KS", "000002.KS", "000003.KS"], "1")
    assert (result.failed, source.filings.await_count) == (1, 2)
    with pytest.raises(DailyLimitError):
        await service.filings("000001.KS", "1")
    await service.filings("000001.KS", "2")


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
    with pytest.raises(DailyLimitError):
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
