import math
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from app.market.http import ProviderError
from app.market.yahoo_quotes import YahooQuotes, fetch_quotes, to_quotes
from app.market.yahoo_session import YahooResponseError
from app.services.overview import CODES

from .fakes import NO_WAIT


def row(symbol: str = "^GSPC", **fields: Any) -> dict[str, Any]:
    """2026-12-22 실제 응답: 전일 종가(7301.33)는 12-18 값이고, 등락률은 12-21 종가(7349.16) 대비로 맞다"""
    meta = {
        "regularMarketPrice": 7318.07,
        "regularMarketTime": 1797975415,
        "regularMarketChangePercent": -0.423,
        "chartPreviousClose": 7301.33,
        **fields,
    }
    return {"symbol": symbol, "response": [{"meta": meta}]}


def body(*rows: Any) -> dict[str, Any]:
    return {"spark": {"result": list(rows), "error": None}}


def test_uses_change_percent_not_previous_close() -> None:
    quote = to_quotes(body(row()))["^GSPC"]

    assert quote.price == 7318.07
    assert quote.change_rate == pytest.approx(-0.00423)
    assert quote.price / (1 + (quote.change_rate or 0)) == pytest.approx(7349.16, abs=0.05)
    assert quote.at == datetime(2026, 12, 22, 21, 36, 55, tzinfo=UTC)


@pytest.mark.parametrize("field", ["regularMarketPrice", "regularMarketTime"])
@pytest.mark.parametrize("value", [None, math.nan, "7318", True])
def test_drops_rows_without_price_or_time(field: str, value: Any) -> None:
    assert list(to_quotes(body(row("A", **{field: value}), row("B")))) == ["B"]


@pytest.mark.parametrize("percent", [None, math.nan, math.inf, -100])
def test_unknown_change_is_none(percent: float | None) -> None:
    assert to_quotes(body(row(regularMarketChangePercent=percent)))["^GSPC"].change_rate is None


@pytest.mark.parametrize("bad", [None, [], {}, {"spark": None}, {"spark": {"result": None}}])
def test_unexpected_shape(bad: Any) -> None:
    with pytest.raises(YahooResponseError):
        to_quotes(bad)


@pytest.mark.parametrize(
    "broken",
    [
        None,
        {"no": "symbol"},
        {"symbol": "B", "response": []},
        {"symbol": "B", "response": None},
        {"symbol": "B", "response": [{}]},
        {"symbol": "B", "response": [{"meta": None}]},
        {"symbol": "B", "response": [{"meta": []}]},
        row("B", regularMarketTime=1e20),
        row("B", regularMarketPrice=10**400),
    ],
)
def test_broken_row_does_not_drop_others(broken: Any) -> None:
    """ADR 0012 결정 7: 받지 못한 항목만 비우고 나머지를 보여 준다"""
    assert list(to_quotes(body(broken, row("A")))) == ["A"]


async def test_retries_bad_responses_then_succeeds() -> None:
    queue: list[Any] = [YahooResponseError("HTTP 503"), {"finance": {}}, body(row())]
    calls: list[tuple[str, ...]] = []

    def fetch(codes: tuple[str, ...], timeout: float) -> Any:
        calls.append(codes)
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    source = YahooQuotes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch)

    assert list(await source.quotes(["^GSPC", "^IXIC"])) == ["^GSPC"]
    assert calls == [("^GSPC", "^IXIC")] * 3
    source.close()


async def test_gives_up_with_provider_error() -> None:
    def fetch(codes: tuple[str, ...], timeout: float) -> Any:
        raise YahooResponseError("HTTP 503")

    with pytest.raises(ProviderError, match="yahoo-quote: YahooResponseError"):
        await YahooQuotes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch).quotes(["^GSPC"])


class FakeSession:
    status = 200
    text = ""
    seen: ClassVar[list[Any]] = []

    def get(self, url: str, **kwargs: Any) -> Any:
        self.seen.append((url, kwargs))
        return SimpleNamespace(status_code=self.status, text=self.text, json=lambda: body(row()))


class FakeYfData:
    _session = FakeSession()


def test_fetch_requests_all_codes_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.market.yahoo_session.YfData", FakeYfData)
    monkeypatch.setattr(FakeSession, "seen", [])

    assert list(to_quotes(fetch_quotes(("^GSPC", "KRW=X"), 7.0))) == ["^GSPC"]
    params = {"symbols": "^GSPC,KRW=X", "range": "1d", "interval": "1d"}
    # quote 주소는 인증값(crumb)이 필요해 자주 실패한다(ADR 0012)
    assert FakeSession.seen == [
        (
            "https://query1.finance.yahoo.com/v7/finance/spark",
            {"params": params, "timeout": 7.0},
        )
    ]


def test_fetch_rejects_error_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.market.yahoo_session.YfData", FakeYfData)
    monkeypatch.setattr(FakeSession, "status", 503)

    with pytest.raises(YahooResponseError, match="503"):
        fetch_quotes(("^GSPC",), 7.0)


def test_only_unknown_codes_is_empty_not_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """2026-12-24 실제 응답: 없는 종목만 보내면 404 다(ADR 0018)"""
    monkeypatch.setattr("app.market.yahoo_session.YfData", FakeYfData)
    monkeypatch.setattr(FakeSession, "status", 404)
    with pytest.raises(ProviderError, match="404"):  # 주소가 없어진 404 는 장애다
        fetch_quotes(("NOPE",), 7.0)

    error = '{"code":"Not Found","description":"No data found for spark symbols"}'
    monkeypatch.setattr(FakeSession, "text", f'{{"spark":{{"result":null,"error":{error}}}}}')
    assert to_quotes(fetch_quotes(("NOPE",), 7.0)) == {}


async def test_permanent_error_is_not_retried() -> None:
    calls: list[tuple[str, ...]] = []

    def fetch(codes: tuple[str, ...], timeout: float) -> Any:
        calls.append(codes)
        raise ProviderError("yahoo: HTTP 404")

    with pytest.raises(ProviderError, match="404"):
        await YahooQuotes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch).quotes(["AAPL"])
    assert len(calls) == 1


@pytest.mark.live
async def test_live_unknown_code_only() -> None:
    assert await YahooQuotes(timeout_seconds=10).quotes(["NOPE123.KS"]) == {}


@pytest.mark.live
async def test_live_quotes() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    quotes = await YahooQuotes(timeout_seconds=10).quotes(CODES)

    assert set(quotes) == set(CODES)
    assert all(q.price > 0 and q.change_rate is not None for q in quotes.values())
