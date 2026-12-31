import asyncio
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles, Dividend
from app.services.company.trailing_dividends import RETRY_SECONDS, TrailingDividendService

TODAY = date(2026, 12, 15)


def daily(last: date, *paid: tuple[date, float]) -> DailyCandles:
    return DailyCandles(
        candles=[Candle(t=last, o=1, h=1, l=1, c=1, v=1)],
        dividends=[Dividend(t=t, amount=amount) for t, amount in paid],
    )


class Source:
    name = "fake"

    def __init__(self, **answers: DailyCandles | Exception) -> None:
        self.answers = answers
        self.calls: list[tuple[str, date, date]] = []
        self.running = self.most = 0

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append((code, start, end))
        self.running += 1
        self.most = max(self.most, self.running)
        await asyncio.sleep(0)
        self.running -= 1
        answer = self.answers.get(code, daily(TODAY))
        if isinstance(answer, Exception):
            raise answer
        return answer


class Clock:
    now = 0.0


def service(source: Source, clock: Clock | None = None) -> TrailingDividendService:
    clock = clock or Clock()
    cache: TtlCache = TtlCache(ttl_seconds=3600, clock=lambda: clock.now)
    return TrailingDividendService(source, cache, concurrency=2, today=lambda: TODAY)


async def trailing(dividends: TrailingDividendService, *codes: str) -> list[float | None]:
    result = await dividends.trailing(codes)
    assert [item.code for item in result.items] == list(codes)
    return [item.trailing for item in result.items]


async def test_sums_the_last_year() -> None:
    paid = [(date(2025, 12, 15), 9.0), (date(2026, 3, 5), 0.1), (date(2026, 9, 5), 0.2)]
    source = Source(AAPL=daily(TODAY, *paid))
    assert await trailing(service(source), "AAPL", "TSLA") == [0.3, 0]
    assert source.calls[0] == ("AAPL", date(2024, 12, 15), TODAY)


async def test_unknown_is_null_not_zero() -> None:
    source = Source(
        GONE=CandlesNotFoundError("GONE"),
        DOWN=ProviderError("down"),
        EMPTY=DailyCandles(),
        HALTED=daily(date(2025, 12, 14), (date(2025, 6, 5), 1.0)),  # 받은 기간에 1년이 다 없다
        EDGE=daily(date(2025, 12, 15), (date(2025, 6, 5), 1.0)),
    )
    codes = ("GONE", "DOWN", "EMPTY", "HALTED", "EDGE")
    assert await trailing(service(source), *codes) == [None, None, None, None, 1]


async def test_crypto_is_not_asked() -> None:
    source = Source()
    assert await trailing(service(source), "BTC-USD") == [0]
    assert source.calls == []


async def test_limits_concurrency_and_shares_calls() -> None:
    source = Source()
    dividends = service(source)
    await asyncio.gather(*(dividends.trailing(["A", "B", "C", "D"]) for _ in range(3)))
    assert sorted(code for code, *_ in source.calls) == ["A", "B", "C", "D"]
    assert source.most == 2


async def test_failure_is_asked_again_sooner() -> None:
    source, clock = Source(DOWN=ProviderError("down")), Clock()
    dividends = service(source, clock)
    await trailing(dividends, "A", "DOWN")
    source.answers = {}
    clock.now = RETRY_SECONDS - 1
    assert await trailing(dividends, "A", "DOWN") == [0, None]
    clock.now = RETRY_SECONDS + 1
    assert await trailing(dividends, "A", "DOWN") == [0, 0]
    assert [code for code, *_ in source.calls] == ["A", "DOWN", "DOWN"]


@pytest.mark.parametrize(("codes", "status"), [("aapl,gone", 200), ("A&B", 422)])
def test_api(codes: str, status: int) -> None:
    app = create_app()
    app.state.trailing_dividend_service = service(Source(GONE=ProviderError("secret")))
    response = TestClient(app).get("/api/market/dividends", params={"codes": codes})
    assert response.status_code == status
    if status == 200:
        assert response.json() == {
            "source": "fake",
            "items": [{"code": "AAPL", "trailing": 0}, {"code": "GONE", "trailing": None}],
        }
