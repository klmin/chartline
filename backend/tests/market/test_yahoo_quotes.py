import math
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from app.market.http import ProviderError
from app.market.yahoo_quotes import MAX_CODES, YahooQuotes, fetch_extended, fetch_quotes, to_quotes
from app.market.yahoo_session import YahooResponseError
from app.services.market.overview import CODES

from .fakes import NO_WAIT
from .test_session import at, us_meta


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


def vix(**fields: Any) -> dict[str, Any]:
    """2026-12-27 실제 응답: 휴장한 12-25 에 장이 열린 것으로 오고 마지막 시세는 12-24 다. 일봉의 등락은 -5.48%"""
    meta = {
        "regularMarketPrice": 14.82,
        "regularMarketTime": 1798136100,
        "regularMarketChangePercent": 0.0,
        "chartPreviousClose": 14.82,
        "currentTradingPeriod": {"regular": {"start": 1798185600, "end": 1798233300}},
        **fields,
    }
    return row("^VIX", **meta)


OPENED = datetime.fromtimestamp(1798185600, UTC)


def test_zero_change_without_trade_since_open_is_unknown() -> None:
    quote = to_quotes(body(vix()), OPENED)["^VIX"]

    assert (quote.price, quote.change_rate) == (14.82, None)
    assert to_quotes(body(vix()))["^VIX"].change_rate is None  # 시각을 주지 않으면 지금


@pytest.mark.parametrize(
    ("fields", "now", "expected"),
    [
        ({"regularMarketTime": 1798185600}, OPENED, 0),  # 장 시작 뒤 시세가 있는 보합
        (
            {"regularMarketChangePercent": 0.132},
            OPENED,
            0.00132,
        ),  # 선물은 새 시세가 없어도 등락을 준다
        ({}, OPENED - timedelta(seconds=1), 0),  # 다음 장이 아직 열리지 않았다
        ({"currentTradingPeriod": None}, OPENED, 0),
        ({"currentTradingPeriod": {"regular": []}}, OPENED, 0),
        ({"currentTradingPeriod": {"regular": {"start": "x"}}}, OPENED, 0),
    ],
)
def test_keeps_other_changes(fields: dict[str, Any], now: datetime, expected: float) -> None:
    assert to_quotes(body(vix(**fields)), now)["^VIX"].change_rate == pytest.approx(expected)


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

    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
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
    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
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

    assert list(to_quotes(fetch_quotes(("^GSPC", "KRW=X"), 7.0, "1d"))) == ["^GSPC"]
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
        fetch_quotes(("^GSPC",), 7.0, "1d")


def test_only_unknown_codes_is_empty_not_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """2026-12-24 실제 응답: 없는 종목만 보내면 404 다(ADR 0018)"""
    monkeypatch.setattr("app.market.yahoo_session.YfData", FakeYfData)
    monkeypatch.setattr(FakeSession, "status", 404)
    with pytest.raises(ProviderError, match="404"):  # 주소가 없어진 404 는 장애다
        fetch_quotes(("NOPE",), 7.0, "1d")

    error = '{"code":"Not Found","description":"No data found for spark symbols"}'
    monkeypatch.setattr(FakeSession, "text", f'{{"spark":{{"result":null,"error":{error}}}}}')
    assert to_quotes(fetch_quotes(("NOPE",), 7.0, "1d")) == {}


async def test_permanent_error_is_not_retried() -> None:
    calls: list[tuple[str, ...]] = []

    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
        calls.append(codes)
        raise ProviderError("yahoo: HTTP 404")

    with pytest.raises(ProviderError, match="404"):
        await YahooQuotes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch).quotes(["AAPL"])
    assert len(calls) == 1


def closes(symbol: str, *values: Any) -> dict[str, Any]:
    return {"symbol": symbol, "response": [{"indicators": {"quote": [{"close": list(values)}]}}]}


async def test_month_closes_skips_blank_days_and_broken_rows() -> None:
    periods: list[str] = []

    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
        periods.append(period)
        no_days = {"symbol": "NEW", "response": [{"indicators": {"quote": [{}]}}]}
        return body(closes("A", 1, None, 2.5, math.nan), row("B"), no_days, None, closes("C"))

    source = YahooQuotes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch)
    assert await source.month_closes(["A", "B", "NEW", "C"]) == {"A": [1.0, 2.5], "C": []}
    assert periods == ["1mo"]


async def test_yen_is_priced_per_hundred_in_quotes_and_closes() -> None:
    """등락률은 단위와 상관없다. 다른 환율은 그대로다"""

    def fetch(codes: tuple[str, ...], timeout: float, period: str) -> Any:
        if period == "1mo":
            return body(closes("JPYKRW=X", 8.176, 8.141), closes("JPY=X", 162.8))
        price = {"regularMarketPrice": 8.141, "regularMarketChangePercent": -0.6833}
        return body(row("JPYKRW=X", **price), row("JPY=X", **price))

    source = YahooQuotes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch)
    codes = ["JPYKRW=X", "JPY=X"]
    quotes = await source.quotes(codes)

    assert [quotes[code].price for code in codes] == [814.1, 8.141]
    assert quotes["JPYKRW=X"].change_rate == pytest.approx(-0.006833)
    assert await source.month_closes(codes) == {"JPYKRW=X": [817.6, 814.1], "JPY=X": [162.8]}


def stock(code: str, traded: str, **fields: Any) -> dict[str, Any]:
    """2026-12-31 의 구간. traded 는 마지막 정규장 시세의 뉴욕 시각"""
    fields = {"regularMarketPrice": 100.0, "regularMarketChangePercent": 1.0, **fields}
    return row(code, **us_meta("2026-12-31"), regularMarketTime=at(traded), **fields)


def bars(code: str, *trades: tuple[str, Any]) -> dict[str, Any]:
    times, closes = [at(time) for time, _ in trades], [price for _, price in trades]
    quote = {"timestamp": times, "indicators": {"quote": [{"close": closes}]}}
    return {"symbol": code, "response": [quote]}


class Hours:
    """시각을 정해 두고 시세를 받는다. asked 는 시간외 가격을 물은 종목"""

    def __init__(self, now: str, rows: list[Any], extended: Any = None) -> None:
        self.asked: list[tuple[str, ...]] = []

        def fetch_extended(codes: tuple[str, ...], timeout: float) -> Any:
            self.asked.append(codes)
            if isinstance(extended, Exception):
                raise extended
            return extended

        self.codes = [r["symbol"] for r in rows]
        self.source = YahooQuotes(
            timeout_seconds=1,
            retry=NO_WAIT,
            fetch=lambda codes, timeout, period: body(*rows),
            fetch_extended=fetch_extended,
            now=lambda: datetime.fromtimestamp(at(now), UTC),
        )

    async def quotes(self) -> dict[str, Any]:
        quotes = await self.source.quotes(self.codes)
        assert all((q.price, q.change_rate) == (100.0, 0.01) for q in quotes.values())
        return {
            code: (q.session, q.extended and (q.extended.price, q.extended.change_rate))
            for code, q in quotes.items()
        }


YESTERDAY, TODAY = "2026-12-30 16:00:01", "2026-12-31 16:00:01"


async def test_pre_market_price_is_kept_apart_from_regular_close() -> None:
    trades = bars(
        "NVDA",
        ("2026-12-30 19:55", 90.0),  # 어제의 애프터마켓
        ("2026-12-31 04:00", 101.0),
        ("2026-12-31 08:00", 102.5),
        ("2026-12-31 08:05", None),
    )
    hours = Hours("2026-12-31 08:07", [stock("NVDA", YESTERDAY), row("^GSPC")], body(trades))
    quote = (await hours.source.quotes(["NVDA", "^GSPC"]))["NVDA"]

    assert hours.asked == [("NVDA",)]  # 지수는 묻지 않는다
    assert (quote.price, quote.change_rate, quote.session) == (100.0, 0.01, "pre")
    assert quote.extended is not None
    assert (quote.extended.price, quote.extended.change_rate) == (102.5, 0.025)
    assert quote.extended.at.timestamp() == at("2026-12-31 08:00")


async def test_after_market_ignores_regular_bars() -> None:
    trades = bars("NVDA", ("2026-12-31 15:55", 100.2), ("2026-12-31 16:00", 99.0))
    hours = Hours("2026-12-31 16:03", [stock("NVDA", TODAY)], body(trades))
    assert await hours.quotes() == {"NVDA": ("post", (99.0, -0.01))}


@pytest.mark.parametrize(
    ("now", "traded", "expected"),
    [
        ("2026-12-31 12:00", "2026-12-31 11:59", "regular"),
        ("2026-12-31 12:00", YESTERDAY, "closed"),  # 휴장일에도 구간은 온다(ADR 0026)
        ("2026-12-31 20:00", TODAY, "closed"),
        ("2026-12-31 03:59", YESTERDAY, "closed"),
    ],
)
async def test_no_extended_request_outside_extended_hours(
    now: str, traded: str, expected: str
) -> None:
    hours = Hours(now, [stock("NVDA", traded)])
    assert await hours.quotes() == {"NVDA": (expected, None)}
    assert hours.asked == []


async def test_no_extended_trade_is_closed() -> None:
    """휴장일의 프리마켓 시각이거나 거래가 없는 종목. 응답에 없으면 모른다"""
    rows = [stock("NVDA", YESTERDAY), stock("SPY", YESTERDAY), stock("TLT", YESTERDAY)]
    no_bars = {"symbol": "SPY", "response": [{"indicators": {"quote": [{}]}}]}
    received = body(bars("NVDA", ("2026-12-30 16:00", 99.0)), no_bars, None)
    hours = Hours("2026-12-31 08:00", rows, received)
    assert await hours.quotes() == {
        "NVDA": ("closed", None),
        "SPY": ("closed", None),
        "TLT": (None, None),
    }


@pytest.mark.parametrize("failure", [YahooResponseError("503"), ProviderError("404"), {}])
async def test_failed_extended_request_keeps_quotes(failure: Any) -> None:
    hours = Hours("2026-12-31 08:00", [stock("NVDA", YESTERDAY)], failure)
    assert await hours.quotes() == {"NVDA": (None, None)}


@pytest.mark.parametrize(
    ("now", "traded"),
    [
        ("2026-12-31 08:00", "2026-12-31 07:59"),
        ("2026-12-31 18:00", "2026-12-31 17:59"),
    ],
)
async def test_current_price_from_extended_hours_is_not_called_a_close(
    now: str, traded: str
) -> None:
    hours = Hours(now, [stock("NVDA", traded)], body(bars("NVDA", (traded, 99.0))))
    assert await hours.quotes() == {"NVDA": (None, None)}
    assert hours.asked == []


def test_fetch_extended_asks_for_five_minute_bars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.market.yahoo_session.YfData", FakeYfData)
    monkeypatch.setattr(FakeSession, "seen", [])
    fetch_extended(("NVDA", "SPY"), 7.0)
    params = {"symbols": "NVDA,SPY", "range": "1d", "interval": "5m", "includePrePost": "true"}
    assert [kwargs["params"] for _, kwargs in FakeSession.seen] == [params]


@pytest.mark.live
async def test_live_extended_bars_and_sessions() -> None:
    """장 구분은 부른 때에 따라 다르다. 봉의 모양과, 국내와 미국 주식에만 구분이 붙는지만 본다"""
    rows = fetch_extended(("NVDA",), 10)["spark"]["result"]
    assert rows[0]["response"][0]["meta"]["hasPrePostMarketData"] is True
    source = YahooQuotes(timeout_seconds=10)
    quotes = await source.quotes(["NVDA", "005930.KS", "NQ=F", "ES=F", "BTC-USD"])
    assert {code for code, quote in quotes.items() if quote.session} == {"NVDA", "005930.KS"}


@pytest.mark.live
async def test_live_month_closes() -> None:
    result = await YahooQuotes(timeout_seconds=10).month_closes(CODES[-MAX_CODES:])
    assert set(result) == set(CODES[-MAX_CODES:])
    assert all(len(values) > 10 for values in result.values())


@pytest.mark.live
async def test_live_unknown_code_only() -> None:
    assert await YahooQuotes(timeout_seconds=10).quotes(["NOPE123.KS"]) == {}


@pytest.mark.live
async def test_live_quotes() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    quotes = await YahooQuotes(timeout_seconds=10).quotes(CODES[:MAX_CODES])

    assert set(quotes) == set(CODES[:MAX_CODES])
    assert all(q.price > 0 for q in quotes.values())
    # 휴장 뒤에는 등락을 모르는 항목이 있을 수 있다(ADR 0026)
    assert any(q.change_rate is not None for q in quotes.values())
