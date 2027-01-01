import math
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.market.http import ProviderError
from app.market.yahoo_closes import YahooCloses, to_dated_closes
from app.market.yahoo_session import YahooResponseError

from .fakes import NO_WAIT

OPEN = datetime(2026, 12, 29, 14, 30, tzinfo=UTC).timestamp()  # 뉴욕 09:30
DAY = timedelta(days=1).total_seconds()


def row(code: str, times: list[Any], closes: list[Any]) -> dict[str, Any]:
    quote = {"timestamp": times, "indicators": {"quote": [{"close": closes}]}}
    return {"symbol": code, "response": [quote]}


def body(*rows: Any) -> dict[str, Any]:
    return {"spark": {"result": list(rows), "error": None}}


def test_dates_are_exchange_local_and_blank_days_are_dropped() -> None:
    times = [OPEN - DAY, OPEN, OPEN + DAY, OPEN + 1.5 * DAY]
    result = to_dated_closes(body(row("XLB", times, [1, None, 2.5, math.nan])))
    assert result == {"XLB": {date(2026, 12, 28): 1.0, date(2026, 12, 30): 2.5}}


@pytest.mark.parametrize(
    "broken",
    [
        None,
        {"symbol": "B", "response": []},
        {"symbol": "B", "response": [{"timestamp": [OPEN]}]},
        row("B", [OPEN], [1, 2]),
        row("B", ["x"], [1]),
        row("B", [1e20], [1]),
        {"symbol": None, "response": [{}]},
    ],
)
def test_broken_row_does_not_drop_others(broken: Any) -> None:
    assert list(to_dated_closes(body(broken, row("A", [OPEN], [1])))) == ["A"]


async def test_fetches_two_years_and_retries() -> None:
    calls: list[tuple[tuple[str, ...], str]] = []

    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
        calls.append((codes, period))
        if len(calls) == 1:
            raise YahooResponseError("HTTP 503")
        return body(row("A", [OPEN], [1]))

    source = YahooCloses(timeout_seconds=1, retry=NO_WAIT, fetch=fetch)
    assert await source.daily_closes(["A", "B"]) == {"A": {date(2026, 12, 29): 1.0}}
    assert calls == [(("A", "B"), "2y")] * 2
    source.close()


async def test_gives_up_with_provider_error() -> None:
    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
        raise YahooResponseError("HTTP 503")

    with pytest.raises(ProviderError):
        await YahooCloses(timeout_seconds=1, retry=NO_WAIT, fetch=fetch).daily_closes(["A"])


@pytest.mark.live
async def test_live_closes_reflect_splits_but_not_dividends() -> None:
    """ADR 0039: XLU 는 2025-12-05 에 2대1로 나눴다. 전날 종가는 87.42, 배당까지 반영하면 42.15 다.
    2년이 지나면 최근에 나눈 다른 종목으로 바꾼다"""
    closes = (await YahooCloses(timeout_seconds=10).daily_closes(["XLU"]))["XLU"]
    assert closes[date(2025, 12, 4)] == pytest.approx(87.42 / 2, abs=0.01)
