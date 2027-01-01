import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import MinuteBar
from app.services.chart.minutes import MinuteService, Span

BAR = MinuteBar(t=datetime(2026, 12, 31, 14, 30, tzinfo=UTC), o=1, h=2, l=1, c=2, v=None)


@pytest.fixture
def source() -> AsyncMock:
    source = AsyncMock()
    source.name = "시세"
    source.bars.return_value = [BAR]
    return source


@pytest.fixture
def service(source: AsyncMock) -> MinuteService:
    return MinuteService(source, TtlCache(ttl_seconds=60))


async def test_each_span_has_its_own_bar(service: MinuteService, source: AsyncMock) -> None:
    assert [(await service.chart("AAPL", span)).minutes for span in Span] == [5, 15, 60]
    await service.chart("AAPL", Span.DAY)
    assert [call.args for call in source.bars.await_args_list] == [
        ("AAPL", "1d", 5),
        ("AAPL", "5d", 15),
        ("AAPL", "1mo", 60),
    ]


async def test_same_requests_share_one_fetch(service: MinuteService, source: AsyncMock) -> None:
    await asyncio.gather(*(service.chart("AAPL", Span.DAY) for _ in range(5)))
    source.bars.assert_awaited_once()


async def test_empty_answer_is_asked_again(service: MinuteService, source: AsyncMock) -> None:
    source.bars.return_value = []
    await service.chart("AAPL", Span.DAY)
    source.bars.return_value = [BAR]
    assert (await service.chart("AAPL", Span.DAY)).bars == [BAR]


@pytest.mark.parametrize(
    ("error", "status"), [(CandlesNotFoundError("X"), 404), (ProviderError("x"), 502)]
)
def test_api(service: MinuteService, source: AsyncMock, error: Exception, status: int) -> None:
    app = create_app(Settings(_env_file=None))
    app.state.minute_service = service
    with TestClient(app) as client:
        answer = client.get("/api/symbols/aapl/minutes").json()
        assert answer["bars"][0] == {
            "t": "2026-12-31T14:30:00Z",
            "o": 1.0,
            "h": 2.0,
            "l": 1.0,
            "c": 2.0,
            "v": None,
        }
        source.bars.side_effect = error
        assert client.get("/api/symbols/aapl/minutes?span=5d").status_code == status
        assert client.get("/api/symbols/aapl/minutes?span=1y").status_code == 422
