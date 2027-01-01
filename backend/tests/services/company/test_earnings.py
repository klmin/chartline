from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.market.schemas import NextEvents
from app.services.company.earnings import MAX_FAILURES, RETRY_SECONDS, EarningsService

NOW = datetime(2026, 12, 15, 3, tzinfo=UTC)  # 서울 12-15, 뉴욕 12-14
DAYS = [date(2026, 9, 1), date(2026, 12, 15), date(2027, 3, 1)]
EVENTS = NextEvents(confirmed=[date(2026, 12, 14)], ex_dividend=date(2026, 12, 30))


class Source:
    name = "fake"

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error  # 발표일을 받지 못한다
        self.down = False  # 다음 일정을 받지 못한다
        self.bad: str | None = None  # 이 종목만 다음 일정을 받지 못한다
        self.calls: list[str] = []
        self.event_calls: list[str] = []

    async def days(self, code: str) -> list[date]:
        self.calls.append(code)
        if self.error:
            raise self.error
        return DAYS

    async def next_events(self, code: str) -> NextEvents:
        self.event_calls.append(code)
        if self.down or code == self.bad:
            raise ProviderError("HTTP 401", status=401)
        return EVENTS


def get(source: Source, code: str, *, now: datetime = NOW, times: int = 1) -> Response:
    app = create_app()
    app.state.earnings_service = EarningsService(
        source, TtlCache(ttl_seconds=60), TtlCache(ttl_seconds=60), now=lambda: now
    )
    client = TestClient(app)
    return [client.get(f"/api/symbols/{code}/earnings") for _ in range(times)][-1]


def test_splits_by_exchange_today() -> None:
    body = get(Source(), "aapl").json()
    assert body == {
        "source": "fake",
        "days": ["2026-09-01"],  # 뉴욕은 아직 12-14 다
        "next": {"date": "2026-12-15", "days_left": 1, "estimated": False},
        "ex_dividend": "2026-12-30",
        "ex_dividend_failed": False,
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
        body = get(source, code).json()
        assert (body["days"], body["next"], body["ex_dividend"]) == ([], None, None)
    assert source.calls == ["AAPL"]


@pytest.mark.parametrize("times", [2])
def test_failure_is_not_cached(times: int) -> None:
    source = Source(ProviderError("secret"))
    response = get(source, "AAPL", times=times)
    assert response.status_code == 502
    assert "secret" not in response.text
    assert len(source.calls) == times


async def test_outage_of_next_events_keeps_days_and_stops_asking() -> None:
    source, seconds = Source(), [0.0]
    source.down = True
    half_day, clock = 12 * 3600.0, lambda: seconds[0]
    service = EarningsService(
        source, TtlCache(half_day, clock=clock), TtlCache(half_day, clock=clock), now=lambda: NOW
    )
    codes = [f"A{i}" for i in range(6)]
    for code in codes:
        found = await service.earnings(code)
        assert found.next
        assert (found.next.estimated, found.ex_dividend_failed) == (True, True)
        assert service.known(code) == found
    assert source.event_calls == codes[:MAX_FAILURES]

    seconds[0] = RETRY_SECONDS + 1
    source.down = False
    assert service.known("A0") is None
    for code in codes:
        assert (await service.earnings(code)).ex_dividend == EVENTS.ex_dividend
    assert source.calls == codes  # 발표일은 다시 받지 않는다
    assert source.event_calls == codes[:MAX_FAILURES] + codes


async def test_scattered_failures_do_not_stop_the_rest() -> None:
    source = Source()
    service = EarningsService(source, TtlCache(60), TtlCache(60), now=lambda: NOW)
    codes = [f"A{i}" for i in range(8)]
    for index, code in enumerate(codes):
        source.down = index % 2 == 0
        assert (await service.earnings(code)).ex_dividend_failed is source.down
    assert source.event_calls == codes


async def test_one_bad_symbol_never_blocks_the_rest() -> None:
    source, seconds = Source(), [0.0]
    source.bad = "BAD"
    service = EarningsService(
        source,
        TtlCache(12 * 3600, clock=lambda: seconds[0]),
        TtlCache(12 * 3600, clock=lambda: seconds[0]),
        now=lambda: NOW,
    )
    for _ in range(MAX_FAILURES + 1):  # 한 시간마다 혼자 실패한다
        assert (await service.earnings("BAD")).ex_dividend_failed
        seconds[0] += RETRY_SECONDS + 1
    assert not (await service.earnings("AAPL")).ex_dividend_failed


async def test_one_failure_after_an_outage_does_not_block_again() -> None:
    source, seconds = Source(), [0.0]
    source.down = True
    service = EarningsService(
        source,
        TtlCache(12 * 3600, clock=lambda: seconds[0]),
        TtlCache(12 * 3600, clock=lambda: seconds[0]),
        now=lambda: NOW,
    )
    for index in range(MAX_FAILURES):
        await service.earnings(f"A{index}")
    seconds[0] += RETRY_SECONDS + 1
    source.down, source.bad = False, "A0"
    assert (await service.earnings("A0")).ex_dividend_failed
    assert not (await service.earnings("A1")).ex_dividend_failed
