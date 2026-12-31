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
from app.market.schemas import DailyCandles, Dividend
from app.market.yfinance_candles import (
    YFinanceCandles,
    adjust,
    classify,
    fetch_history,
    to_daily,
)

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


def test_dividends_are_kept_even_without_a_candle() -> None:
    """빈 값·0 은 빼고, 겹친 날은 한 번만 센다"""
    data = frame().assign(Dividends=[0.0, 370.0, math.nan])
    doubled = pd.concat([data, data.iloc[[1]]])
    assert to_daily(doubled).dividends == [Dividend(t=date(2026, 12, 12), amount=370.0)]
    assert to_daily(frame()).dividends == []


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


def test_to_daily_skips_a_bar_with_only_a_close() -> None:
    """선물의 오늘 봉은 시가·고가·저가가 0 으로 온다. 봉으로 쓰면 52주 최저가 0 이 된다"""
    index = pd.DatetimeIndex(["2026-12-30", "2026-12-31"]).tz_localize("America/New_York")
    data = pd.DataFrame(
        {"Open": [5.0, 0], "High": [6.0, 0], "Low": [4.0, 0], "Close": [5.0, 5.5], "Volume": 0},
        index=index,
    )

    daily = to_daily(data)

    assert [c.t for c in daily.candles] == [date(2026, 12, 30)]
    assert daily.missing == [date(2026, 12, 31)]


def raw(close: list[float], adjusted: list[float]) -> pd.DataFrame:
    """auto_adjust=False 의 표. 시가·고가·저가는 종가에서 1 씩 다르다"""
    index = pd.bdate_range("2026-12-01", periods=len(close)).tz_localize("Asia/Seoul")
    c = pd.Series(close, index=index)
    return pd.DataFrame(
        {
            "Open": c - 1,
            "High": c + 1,
            "Low": c - 2,
            "Close": c,
            "Adj Close": pd.Series(adjusted, index=index),
            "Volume": 10,
        }
    )


def test_adjust_scales_every_price_but_not_volume() -> None:
    # 셋째 봉이 배당락: 앞의 비율은 0.9, 뒤는 1
    result = adjust(raw(close=[100, 200, 100, 110], adjusted=[90, 180, 100, 110]))

    assert result["Close"].tolist() == pytest.approx([90, 180, 100, 110])
    assert result["Open"].tolist() == pytest.approx([99 * 0.9, 199 * 0.9, 99, 109])
    assert result["High"].tolist() == pytest.approx([101 * 0.9, 201 * 0.9, 101, 111])
    assert result["Low"].tolist() == pytest.approx([98 * 0.9, 198 * 0.9, 98, 108])
    assert result["Volume"].tolist() == [10] * 4


def test_adjust_keeps_equal_prices_equal_under_provider_noise() -> None:
    """원주가가 같은 봉은 배당락 사이에서 수정주가도 정확히 같다(제공처 오차 2e-6)"""
    noise = [2e-6, 0, 0, 1e-6, -2e-6]  # 중앙값은 0
    close = [100.0] * 5
    before = [c * 0.9 * (1 + e) for c, e in zip(close, noise, strict=True)]
    result = adjust(raw(close=[*close, 100.0, 100.0], adjusted=[*before, 100.0, 100.0]))

    lows = result["Low"].tolist()
    assert len(set(lows[:5])) == 1
    assert lows[0] == pytest.approx(98 * 0.9, rel=1e-7)
    assert lows[5:] == [98.0, 98.0]


def test_adjust_keeps_ties_of_averages_whatever_the_ratio() -> None:
    """지지선은 저점의 평균이고 체결은 저가와 비교한다. 비율이 요청마다 조금 달라도 동점이 뒤집히면 안 된다"""
    for step in range(200):
        ratio = 0.97 * (1 + step * 1e-9)
        close = [1532.0, 1542.0, 1537.0]  # 저가는 2 낮다: 1530 과 1540 의 평균이 1535
        low = adjust(raw(close=close, adjusted=[c * ratio for c in close]))["Low"].tolist()
        assert (low[0] + low[1]) / 2 == low[2]
        assert sum([low[2]] * 7) / 7 == low[2]


@pytest.mark.parametrize("scale", [1, 0.01])  # 오래된 봉은 배당이 쌓여 비율이 작다
def test_adjust_keeps_small_dividends(scale: float) -> None:
    # 가장 작은 실제 배당(4.7e-5)도 다른 구간이다
    adjusted = [a * scale for a in [99.9953, 99.9953, 100.0, 100.0]]
    result = adjust(raw(close=[100.0] * 4, adjusted=adjusted))
    assert result["Close"].tolist() == pytest.approx(adjusted, rel=1e-7)


def test_adjust_separates_a_falling_ratio() -> None:
    # 비율이 내려가도 다른 구간이다
    result = adjust(raw(close=[100.0] * 4, adjusted=[100.0, 100.0, 90.0, 90.0]))
    assert result["Close"].tolist() == pytest.approx([100, 100, 90, 90], rel=1e-7)


def test_adjust_leaves_missing_bars_missing() -> None:
    nan = math.nan
    result = adjust(raw(close=[100, nan, 100, 0, 100], adjusted=[90, nan, 90, 0, 90]))
    daily = to_daily(result)

    assert [c.c for c in daily.candles] == pytest.approx([90, 90, 90])
    assert daily.missing == [date(2026, 12, 2), date(2026, 12, 4)]


def test_dividend_that_broke_the_ratio_is_dropped() -> None:
    """분할 전 단위의 배당(SK하이닉스 2002-12-27)은 잘라낸 뒤의 첫 봉에 남는다"""
    data = raw(close=[100, 100, 100], adjusted=[-5, 90, 100]).assign(Dividends=[0, 105, 10])
    assert [d.amount for d in to_daily(adjust(data)).dividends] == [10]


def test_bars_before_unknown_ratio_are_reported_as_cut() -> None:
    cut = to_daily(adjust(raw(close=[100, 100, 100], adjusted=[-5, 90, 100])))
    assert (len(cut.candles), cut.cut) == (2, True)
    whole = to_daily(adjust(raw(close=[100, 100, 100], adjusted=[90, 90, 100])))
    assert (len(whole.candles), whole.cut) == (3, False)


def test_adjust_handles_negative_prices_and_empty_frames() -> None:
    result = adjust(raw(close=[20.0, -37.0, 10.0], adjusted=[20.0, -37.0, 10.0]))  # 2020년 WTI
    assert result["Close"].tolist() == [20.0, -37.0, 10.0]
    assert adjust(pd.DataFrame()).empty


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
            return raw(close=[100.0, 100.0], adjusted=[50.0, 50.0])

    monkeypatch.setattr("app.market.yfinance_candles.yf.Ticker", Ticker)
    result = fetch_history("AAPL", date(2026, 12, 1), date(2026, 12, 14), 7.0)

    assert list(result["Close"]) == [50.0, 50.0]  # 수정주가

    assert seen == {
        "code": "AAPL",
        "start": "2026-12-01",
        "end": "2026-12-15",
        "interval": "1d",
        "auto_adjust": False,
        "actions": True,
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


def test_drops_bars_before_broken_dividend_adjustment() -> None:
    """SK하이닉스: 2002-12-27 배당 12,600원이 그날 종가 5,985원보다 커서 그 앞의 비율이 음수다"""
    nan = math.nan
    broken = raw(close=[100, 100, nan, 60, 50], adjusted=[-60, 40, nan, -37, 28])

    result = adjust(broken)

    assert list(result.index) == list(broken.index[4:])
    assert result["Close"].tolist() == pytest.approx([28.0])
    assert adjust(raw(close=[100, 100], adjusted=[-60, -60])).empty


def test_amount_uses_price_before_dividend_adjustment() -> None:
    index = pd.DatetimeIndex(["2026-12-14", "2026-12-11", "2026-12-15"]).tz_localize("Asia/Seoul")
    data = {
        "Open": [100.0, 100.0, 100.0],
        "High": [120.0, 100.0, 100.0],
        "Low": [90.0, 100.0, 100.0],
        "Close": [90.0, 100.0, 100.0],
        "Adj Close": [45.0, 50.0, 100.0],
        "Volume": [10.0, 3.0, math.nan],
    }
    daily = to_daily(adjust(pd.DataFrame(data, index=index)))

    assert [c.c for c in daily.candles] == [50.0, 45.0, 100.0]
    assert daily.amounts == [300.0, 1000.0, None]  # 봉과 같은 날짜 순서. 거래량을 모르면 null


async def test_crypto_volume_becomes_coins_and_weekend_gaps_are_reported() -> None:
    """야후는 코인의 거래량을 금액으로 주고, 코인은 주말도 거래일이다"""
    index = pd.DatetimeIndex(["2026-12-25", "2026-12-26", "2026-12-27"]).tz_localize("UTC")
    price = [100.0, math.nan, 50.0]
    data = {name: price for name in ("Open", "High", "Low", "Close", "Adj Close")}
    table = adjust(pd.DataFrame({**data, "Volume": [1000.0, math.nan, 1000.0]}, index=index))
    source = YFinanceCandles(timeout_seconds=1, retry=NO_WAIT, fetch=lambda *_: table)

    coin = await source.daily("BTC-USD", date(2026, 12, 25), date(2026, 12, 27))
    stock = await source.daily("AAPL", date(2026, 12, 25), date(2026, 12, 27))

    assert [c.v for c in coin.candles] == [10.0, 20.0]
    assert coin.amounts == [1000.0, 1000.0]
    assert coin.missing == [date(2026, 12, 26)]  # 토요일
    assert ([c.v for c in stock.candles], stock.missing) == ([1000.0, 1000.0], [])


async def test_yen_candles_are_per_hundred_like_the_quote() -> None:
    source = YFinanceCandles(timeout_seconds=1, retry=NO_WAIT, fetch=lambda *_: frame())

    yen = await source.daily("JPYKRW=X", date(2026, 12, 11), date(2026, 12, 14))
    dollar = await source.daily("KRW=X", date(2026, 12, 11), date(2026, 12, 14))

    first = yen.candles[0]
    assert (first.o, first.h, first.l, first.c, first.v) == (10_000, 11_000, 9_000, 10_500, 1000)
    assert dollar.candles[0].c == 105
    assert yen.missing == dollar.missing


async def test_yen_without_bars_is_empty() -> None:
    source = YFinanceCandles(timeout_seconds=1, retry=NO_WAIT, fetch=lambda *_: pd.DataFrame())
    assert await source.daily("JPYKRW=X", date(2026, 12, 12), date(2026, 12, 13)) == DailyCandles()
