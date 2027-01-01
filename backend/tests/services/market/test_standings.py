from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.services.market.standings import StandingService

NOW = datetime(2026, 12, 31, 3, tzinfo=UTC)


def service(source: AsyncMock) -> StandingService:
    source.name, source.max_codes = "fake", 2
    return StandingService(source, TtlCache(ttl_seconds=3600), now=lambda: NOW)


def test_api_keeps_the_order_and_leaves_unknown_empty() -> None:
    days = {date(2026, 12, 31) - timedelta(days=i): 100.0 + i for i in range(20)}
    old = {date(2026, 1, 1): 1.0}
    source = AsyncMock()
    source.daily_closes.return_value = {"005930.KS": days, "000020.KS": old}
    app = create_app(Settings(_env_file=None))
    app.state.standing_service = service(source)
    client = TestClient(app)

    url = "/api/market/standings?codes=NOPE,005930.ks,000020.KS"
    nope, samsung, stopped = client.get(url).json()["items"]
    assert (nope, stopped) == (
        {"code": "NOPE", "standing": None},
        {"code": "000020.KS", "standing": None},
    )
    assert samsung["code"] == "005930.KS"
    assert samsung["standing"]["as_of"] == "2026-12-31"
    assert samsung["standing"]["rsi"] == 0
    assert samsung["standing"]["from_ma60"] is None

    client.get(url)
    assert source.daily_closes.await_count == 2  # 두 종목씩 두 묶음


async def test_failure_is_empty() -> None:
    source = AsyncMock()
    source.daily_closes.side_effect = ProviderError("장애")
    found = await service(source).standings(["AAPL"])
    assert [item.standing for item in found.items] == [None]
