import time
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.market import yahoo_earnings
from app.market.http import ProviderError, RetryPolicy
from app.market.schemas import NextEvents
from app.market.yahoo_earnings import YahooEarnings, fetch_page, to_days, to_next_events
from app.market.yahoo_session import YahooResponseError

from .fakes import NO_WAIT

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
    return YahooEarnings(timeout_seconds=8, retry=NO_WAIT, page=page, summary=summary)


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
    assert to_next_events(summary(estimate, JAN_14)).confirmed == [date(2027, 1, 14)][:count]


def test_ex_dividend_is_a_utc_day() -> None:
    """2027-01-01 실제 응답(MSFT). 배당이 없는 TSLA 에는 이 항목이 없다"""
    body = summary(True, JAN_14)
    assert to_next_events(body).ex_dividend is None
    body["quoteSummary"]["result"][0]["calendarEvents"]["exDividendDate"] = 1802908800
    assert to_next_events(body).ex_dividend == date(2027, 2, 18)


@pytest.mark.parametrize("status", [404, 429, 503])
def test_error_page_is_not_an_empty_calendar(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    response = SimpleNamespace(status_code=status, text=EMPTY)
    monkeypatch.setattr(yahoo_earnings, "get", lambda *_: response)
    with pytest.raises((YahooResponseError, ProviderError)):
        fetch_page("AAPL", 1)


def test_one_odd_part_does_not_hide_the_other() -> None:
    body = summary(False, JAN_14)
    events = body["quoteSummary"]["result"][0]["calendarEvents"]
    events |= {"earnings": {}, "exDividendDate": 1802908800}
    assert to_next_events(body) == NextEvents(ex_dividend=date(2027, 2, 18))
    events["exDividendDate"] = {}
    with pytest.raises(YahooResponseError):  # 배당이 없는 종목으로 여기지 않는다
        to_next_events(body)
    with pytest.raises(YahooResponseError):
        to_next_events({"quoteSummary": {"result": None}})


async def test_next_events_survive_rejected_crumb() -> None:
    """막 켠 서버에서는 첫 요청 몇 번이 401 이다"""
    asked: list[float] = []

    def ask(_: str, timeout: float) -> Any:
        asked.append(timeout)
        if len(asked) < 3:
            raise YahooResponseError("HTTP 401")
        return summary(False, JAN_14)

    earnings = YahooEarnings(
        timeout_seconds=8,
        retry=RetryPolicy(attempts=2, base_delay=0),  # 운영의 설정. 발표일은 두 번만 부른다
        summary=ask,
    )
    assert (await earnings.next_events("JPM")).confirmed
    assert asked == [2, 2, 2]


async def test_slow_next_events_are_given_up_early() -> None:
    def ask(*_: Any) -> Any:
        time.sleep(0.4)

    earnings = YahooEarnings(
        timeout_seconds=0.4, retry=RetryPolicy(attempts=2, base_delay=0), summary=ask
    )
    started = time.monotonic()
    with pytest.raises(ProviderError, match="timeout"):
        await earnings.next_events("JPM")
    assert time.monotonic() - started < 1.0  # 0.2초씩 세 번


async def test_delisted_company_has_no_next_events() -> None:
    def ask(*_: Any) -> Any:
        raise ProviderError("HTTP 404", status=404)

    assert await source(None, ask).next_events("WBA") == NextEvents()


async def test_retries_then_fails() -> None:
    timeouts: list[float] = []
    answers = ["", page("July 30, 2026 at 4 PM EDT")]

    def load(_: str, timeout: float) -> str:
        timeouts.append(timeout)
        return answers.pop(0)

    assert await source(load).days("AAPL") == [date(2026, 7, 30)]
    assert timeouts == [8, 8]
    with pytest.raises(ProviderError):
        await source(lambda *_: "").days("AAPL")


@pytest.mark.live
async def test_live_earnings() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    earnings = YahooEarnings(timeout_seconds=10)
    try:
        for code in ("AAPL", "005930.KS", "005935.KS"):
            assert len(await earnings.days(code)) > 12
        for code in ("SPY", "069500.KS"):
            assert await earnings.days(code) == []
    finally:
        earnings.close()
