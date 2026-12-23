import asyncio
import math
import threading
import time
from datetime import date
from typing import Any

import pandas as pd
import pytest
import yfinance.exceptions as yfe

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import DailyCandles
from app.market.yfinance_candles import YFinanceCandles, classify, fetch_history, to_daily

from .fakes import NO_WAIT


def frame(tz: str = "Asia/Seoul") -> pd.DataFrame:
    index = pd.DatetimeIndex(["2026-12-11", "2026-12-12", "2026-12-14"]).tz_localize(tz)
    return pd.DataFrame(
        {
            "Open": [100.0, math.nan, 102.0],
            "High": [110.0, 1.0, 112.0],
            "Low": [90.0, 1.0, 92.0],
            "Close": [105.0, 1.0, 107.0],
            "Volume": [1000, 0, math.nan],
        },
        index=index,
    )


def test_to_candles_uses_exchange_local_date_and_drops_nan() -> None:
    candles = to_daily(frame("America/New_York")).candles

    assert [(c.t, c.o, c.c, c.v) for c in candles] == [
        (date(2026, 12, 11), 100.0, 105.0, 1000.0),
        (date(2026, 12, 14), 102.0, 107.0, None),  # 거래량 NaN 은 null
    ]


def test_to_candles_sorts_and_keeps_last_of_duplicate_days() -> None:
    index = pd.DatetimeIndex(["2026-12-14", "2026-12-11", "2026-12-14"]).tz_localize("Asia/Seoul")
    data = {
        "Open": [1.0, 2.0, 3.0],
        "High": [1.0, 2.0, 3.0],
        "Low": [1.0, 2.0, 3.0],
        "Close": [1.0, 2.0, 3.0],
    }
    candles = to_daily(pd.DataFrame({**data, "Volume": [1, 2, 3]}, index=index)).candles

    assert [(c.t, c.c) for c in candles] == [(date(2026, 12, 11), 2.0), (date(2026, 12, 14), 3.0)]


def test_to_candles_empty() -> None:
    assert to_daily(pd.DataFrame()) == DailyCandles()


def test_to_daily_reports_empty_trading_days() -> None:
    days = {
        "2026-12-22": math.nan,  # 화: 빈 봉
        "2026-12-20": math.nan,  # 일: 거래일이 아니다(달러인덱스)
        "2026-12-21": 0.0,  # 월: 모두 0 도 빈 봉
        "2026-12-19": math.nan,  # 토
        "2026-12-18": math.nan,  # 금
        "2026-12-17": 5.0,
        "2026-12-23": 7.0,
    }
    index = pd.DatetimeIndex([*days, "2026-12-23"]).tz_localize("America/New_York")
    prices = [*days.values(), math.nan]  # 같은 날이 겹치면 값이 있는 행을 쓴다
    columns = ["Open", "High", "Low", "Close"]
    data = pd.DataFrame({**dict.fromkeys(columns, prices), "Volume": 0}, index=index)

    daily = to_daily(data)

    assert [(c.t, c.c) for c in daily.candles] == [
        (date(2026, 12, 17), 5.0),
        (date(2026, 12, 23), 7.0),
    ]
    assert daily.missing == [date(2026, 12, 18), date(2026, 12, 21), date(2026, 12, 22)]


class HttpError(Exception):
    def __init__(self, status: int) -> None:
        self.response = type("R", (), {"status_code": status})()


@pytest.mark.parametrize(
    ("error", "verdict"),
    [
        (yfe.YFTzMissingError("X"), "not-found"),
        (yfe.YFPricesMissingError("X", ""), "empty"),
        (HttpError(401), "retry"),  # crumb 인증 실패도 401 이다
        (HttpError(404), "not-found"),
        (HttpError(429), "retry"),
        (HttpError(503), "retry"),
        (ConnectionError(), "retry"),
    ],
)
def test_classify(error: Exception, verdict: str) -> None:
    assert classify(error) == verdict


def source(*results: Any) -> tuple[YFinanceCandles, list[tuple[str, date, date]]]:
    calls: list[tuple[str, date, date]] = []
    queue = list(results)

    def fetch(code: str, start: date, end: date, timeout: float) -> pd.DataFrame:
        calls.append((code, start, end))
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        assert isinstance(result, pd.DataFrame)
        return result

    return YFinanceCandles(timeout_seconds=1, retry=NO_WAIT, fetch=fetch), calls


async def test_retries_then_succeeds() -> None:
    yf, calls = source(HttpError(503), ConnectionError(), frame())

    daily = await yf.daily("005930.KS", date(2026, 12, 1), date(2026, 12, 14))

    assert len(daily.candles) == 2
    assert len(calls) == 3


async def test_gives_up_with_provider_error() -> None:
    yf, calls = source(HttpError(503), HttpError(503), HttpError(503))

    with pytest.raises(ProviderError, match="yfinance: HttpError"):
        await yf.daily("AAPL", date(2026, 12, 1), date(2026, 12, 14))
    assert len(calls) == 3


async def test_not_found_is_not_retried() -> None:
    yf, calls = source(yfe.YFTzMissingError("999999.KS"))

    with pytest.raises(CandlesNotFoundError):
        await yf.daily("999999.KS", date(2026, 12, 1), date(2026, 12, 14))
    assert len(calls) == 1


async def test_range_without_bars_is_empty() -> None:
    yf, _ = source(yfe.YFPricesMissingError("AAPL", ""))

    assert await yf.daily("AAPL", date(2026, 12, 12), date(2026, 12, 13)) == DailyCandles()


@pytest.mark.live
async def test_live_yfinance_daily() -> None:
    """실제 Yahoo 호출: uv run pytest -m live"""
    daily = await YFinanceCandles(timeout_seconds=10).daily(
        "AAPL", date(2026, 11, 2), date(2026, 11, 30)
    )
    candles = daily.candles

    assert 15 <= len(candles) <= 21
    assert all(c.l <= min(c.o, c.c) <= max(c.o, c.c) <= c.h for c in candles)


def test_fetch_history_passes_adjusted_inclusive_range(monkeypatch: pytest.MonkeyPatch) -> None:
    """수정주가·일봉, end 는 yfinance 에서 제외라 하루 더한다 — 이 단계 정확성의 핵심 인자"""
    seen: dict[str, Any] = {}

    class Ticker:
        def __init__(self, code: str) -> None:
            seen["code"] = code

        def history(self, **kwargs: Any) -> pd.DataFrame:
            seen.update(kwargs)
            return frame()

    monkeypatch.setattr("app.market.yfinance_candles.yf.Ticker", Ticker)
    fetch_history("AAPL", date(2026, 12, 1), date(2026, 12, 14), 7.0)

    assert seen == {
        "code": "AAPL",
        "start": "2026-12-01",
        "end": "2026-12-15",
        "interval": "1d",
        "auto_adjust": True,
        "actions": False,
        "keepna": True,
        "timeout": 7.0,
    }


async def test_pool_bounds_running_fetches() -> None:
    """기다림이 끊겨도 스레드는 계속 돈다 — 동시에 도는 호출 수가 풀 크기를 넘지 않는다"""
    running, peak, lock = 0, 0, threading.Lock()

    def fetch(code: str, start: date, end: date, timeout: float) -> pd.DataFrame:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return frame()

    yf = YFinanceCandles(timeout_seconds=1, max_concurrency=2, retry=NO_WAIT, fetch=fetch)
    await asyncio.gather(
        *(yf.daily("AAPL", date(2026, 12, 1), date(2026, 12, 14)) for _ in range(6))
    )
    yf.close()

    assert peak <= 2
