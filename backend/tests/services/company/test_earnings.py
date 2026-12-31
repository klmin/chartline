from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.market.schemas import EarningsDates
from app.services.company.earnings import EarningsService

NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)  # 서울 12-15, 뉴욕 12-14
DATES = EarningsDates(
    days=[date(2026, 9, 1), date(2026, 12, 15), date(2027, 3, 1)], confirmed=[date(2026, 12, 14)]
)


class Source:
    name = "fake"

    def __init__(self, answer: EarningsDates | Exception = DATES) -> None:
        self.answer = answer
        self.calls: list[str] = []

    async def dates(self, code: str) -> EarningsDates:
        self.calls.append(code)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def get(source: Source, code: str, *, now: datetime = NOW, times: int = 1) -> Response:
    app = create_app()
    app.state.earnings_service = EarningsService(source, TtlCache(ttl_seconds=60), now=lambda: now)
    client = TestClient(app)
    return [client.get(f"/api/symbols/{code}/earnings") for _ in range(times)][-1]


def test_splits_by_exchange_today() -> None:
    body = get(Source(), "aapl").json()
    assert body == {
        "source": "fake",
        "days": ["2026-09-01"],  # 뉴욕은 아직 12-14 다
        "next": {"date": "2026-12-15", "days_left": 1, "estimated": False},
    }
    # 발표하는 날에는 양쪽에 다 있다
    body = get(Source(), "005930.KS").json()
    assert body["days"] == ["2026-09-01", "2026-12-15"]
    assert (body["next"]["date"], body["next"]["days_left"]) == ("2026-12-15", 0)


def test_unconfirmed_next_is_estimated_and_may_be_missing() -> None:
    later = datetime(2026, 12, 20, tzinfo=UTC)
    assert get(Source(), "AAPL", now=later).json()["next"] == {
        "date": "2027-03-01",
        "days_left": 72,
        "estimated": True,
    }
    assert get(Source(), "AAPL", now=datetime(2027, 4, 1, tzinfo=UTC)).json()["next"] is None


def test_caches_and_skips_what_is_not_a_company() -> None:
    source = Source()
    get(source, "AAPL", times=2)
    assert source.calls == ["AAPL"]
    for code in ("BTC-USD", "^GSPC", "CL=F"):
        assert get(source, code).json() == {"source": "fake", "days": [], "next": None}
    assert source.calls == ["AAPL"]


@pytest.mark.parametrize("times", [2])
def test_failure_is_not_cached(times: int) -> None:
    source = Source(ProviderError("secret"))
    response = get(source, "AAPL", times=times)
    assert response.status_code == 502
    assert "secret" not in response.text
    assert len(source.calls) == times
