from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.market import yahoo_earnings
from app.market.http import ProviderError
from app.market.schemas import EarningsDates
from app.market.yahoo_earnings import YahooEarnings, fetch_page, to_confirmed, to_days
from app.market.yahoo_session import YahooResponseError

from .fakes import NO_WAIT

NOW = datetime(2026, 12, 29, tzinfo=UTC)
# 2026-12-29 실제 응답(SPY, 상장폐지·없는 종목도 같다)
EMPTY = '<p class="primary yf-te3rzo centerText">We couldn\'t find any results.</p>'


def page(*times: str) -> str:
    """야후처럼 최근 것부터"""
    rows = "".join(f"<tr><td>AAPL</td><td> {time} </td><td>2.92</td></tr>" for time in times)
    return f"<p>January 1, 2020 at 4 PM EST</p><table><tbody>\n{rows}</tbody></table>"


def summary(estimate: bool | None, *times: int) -> dict[str, Any]:
    earnings = {"earningsDate": list(times), "isEarningsDateEstimate": estimate}
    return {"quoteSummary": {"result": [{"calendarEvents": {"earnings": earnings}}]}}


JAN_14 = int(datetime(2027, 1, 14, 13, tzinfo=UTC).timestamp())


def source(page: Any, summary: Any = None) -> YahooEarnings:
    return YahooEarnings(
        timeout_seconds=8, retry=NO_WAIT, page=page, summary=summary, now=lambda: NOW
    )


def test_days_are_in_exchange_zone() -> None:
    """2026-12-29 실제 응답: 삼성전자의 3분기 발표는 한국 시각으로 10-29 다"""
    times = page("October 28, 2026 at 10 PM EDT", "January 27, 2026 at 5:30 AM EST")
    assert to_days("005930.KS", times) == [date(2026, 1, 27), date(2026, 10, 29)]
    assert to_days("AAPL", times) == [date(2026, 1, 27), date(2026, 10, 28)]


def test_same_day_is_kept_once() -> None:
    times = page("July 30, 2026 at 4 PM EDT", "July 30, 2026 at 8 AM EDT")
    assert to_days("AAPL", times) == [date(2026, 7, 30)]


def test_no_days_only_if_yahoo_says_so() -> None:
    assert to_days("SPY", EMPTY) == []
    for other in ("", "<h1>Will be right back</h1>", page(), page("2026-07-30 16:00")):
        with pytest.raises(YahooResponseError):
            to_days("AAPL", other)


@pytest.mark.parametrize(("estimate", "count"), [(False, 1), (True, 0), (None, 0)])
def test_only_dates_the_company_confirmed(estimate: bool | None, count: int) -> None:
    assert to_confirmed(summary(estimate, JAN_14)) == [date(2027, 1, 14)][:count]


@pytest.mark.parametrize("status", [404, 429, 503])
def test_error_page_is_not_an_empty_calendar(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    response = SimpleNamespace(status_code=status, text=EMPTY)
    monkeypatch.setattr(yahoo_earnings, "get", lambda *_: response)
    with pytest.raises((YahooResponseError, ProviderError)):
        fetch_page("AAPL", 1)


async def test_asks_about_next_only_if_there_is_one() -> None:
    asked: list[tuple[str, float]] = []

    def ask(code: str, timeout: float) -> Any:
        asked.append((code, timeout))
        return summary(False, JAN_14)

    for past in (EMPTY, page("July 30, 2026 at 4 PM EDT")):
        await source(lambda *_, past=past: past, ask).dates("JPM")
    assert asked == []

    found = await source(lambda *_: page("January 14, 2027 at 8 AM EST"), ask).dates("JPM")
    assert found == EarningsDates(days=[date(2027, 1, 14)], confirmed=[date(2027, 1, 14)])
    assert asked == [("JPM", 2)]


@pytest.mark.parametrize("error", [ProviderError("HTTP 401", status=401), RuntimeError("x"), None])
async def test_next_is_estimated_if_unknown(error: Exception | None) -> None:
    def ask(*_: Any) -> Any:
        if error:
            raise error
        return {"quoteSummary": {"result": None}}

    found = await source(lambda *_: page("January 14, 2027 at 8 AM EST"), ask).dates("JPM")
    assert found == EarningsDates(days=[date(2027, 1, 14)])


async def test_retries_then_fails() -> None:
    timeouts: list[float] = []
    answers = ["", page("July 30, 2026 at 4 PM EDT")]

    def load(_: str, timeout: float) -> str:
        timeouts.append(timeout)
        return answers.pop(0)

    assert (await source(load).dates("AAPL")).days == [date(2026, 7, 30)]
    assert timeouts == [8, 8]
    with pytest.raises(ProviderError):
        await source(lambda *_: "").dates("AAPL")


@pytest.mark.live
async def test_live_earnings() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    earnings = YahooEarnings(timeout_seconds=10)
    try:
        for code in ("AAPL", "005930.KS", "005935.KS"):
            assert len((await earnings.dates(code)).days) > 12
        for code in ("SPY", "069500.KS"):
            assert (await earnings.dates(code)).days == []
    finally:
        earnings.close()
