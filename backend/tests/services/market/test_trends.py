import asyncio
from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.services.batches import RETRY_SECONDS
from app.services.market.trends import TrendService


class Source:
    name = "fake"
    max_codes = 2

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.failing: set[str] = set()

    async def month_closes(self, codes: Sequence[str]) -> dict[str, list[float]]:
        self.calls.append(tuple(codes))
        await asyncio.sleep(0)
        if self.failing & set(codes):
            raise ProviderError("down")
        return {code: [1.0, 2.0] for code in codes if code != "NOPE"}


class Clock:
    now = 0.0


def service(source: Source) -> tuple[TrendService, Clock]:
    clock = Clock()
    return TrendService(source, TtlCache(ttl_seconds=3600, clock=lambda: clock.now)), clock


async def closes(trends: TrendService, *codes: str) -> dict[str, list[float]]:
    return {item.code: item.closes for item in (await trends.trends(codes)).items}


async def test_batches_and_caches_per_code() -> None:
    source = Source()
    trends, _ = service(source)
    assert await closes(trends, "A", "NOPE", "B") == {"A": [1, 2], "NOPE": [], "B": [1, 2]}
    assert await closes(trends, "B", "C", "NOPE") == {"B": [1, 2], "C": [1, 2], "NOPE": []}
    assert source.calls == [("A", "NOPE"), ("B",), ("C",)]


async def test_concurrent_requests_share_one_call() -> None:
    source = Source()
    trends, _ = service(source)
    await asyncio.gather(*(trends.trends(["A"]) for _ in range(3)))
    assert source.calls == [("A",)]


async def test_missing_code_is_asked_again_sooner() -> None:
    source = Source()
    trends, clock = service(source)
    await trends.trends(["A", "NOPE"])
    clock.now = RETRY_SECONDS + 1
    await trends.trends(["A", "NOPE"])
    assert source.calls == [("A", "NOPE"), ("NOPE",)]


async def test_failed_batch_is_empty_and_retried_later() -> None:
    source = Source()
    source.failing = {"A"}
    trends, clock = service(source)
    assert await closes(trends, "A", "B", "C") == {"A": [], "B": [], "C": [1, 2]}
    source.failing = set()
    assert await closes(trends, "A") == {"A": []}
    clock.now = RETRY_SECONDS + 1
    assert await closes(trends, "A") == {"A": [1, 2]}
    assert len(source.calls) == 3


async def test_old_line_is_not_given_when_the_refresh_fails() -> None:
    source = Source()
    trends, clock = service(source)
    await trends.trends(["A"])
    source.failing, clock.now = {"A"}, 3601
    assert await closes(trends, "A") == {"A": []}


@pytest.mark.parametrize(("codes", "status"), [("aapl,^gspc", 200), ("A&B", 422)])
def test_api(codes: str, status: int) -> None:
    app = create_app()
    app.state.trend_service = service(Source())[0]
    response = TestClient(app).get("/api/market/trends", params={"codes": codes})
    assert response.status_code == status
    if status == 200:
        assert response.json() == {
            "source": "fake",
            "items": [{"code": "AAPL", "closes": [1, 2]}, {"code": "^GSPC", "closes": [1, 2]}],
        }
