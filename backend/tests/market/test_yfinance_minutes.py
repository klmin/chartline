from typing import Any

import pandas as pd
import pytest
from yfinance.exceptions import YFPricesMissingError, YFTzMissingError

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.yfinance_minutes import YFinanceMinutes, to_bars

from .fakes import NO_WAIT


def frame(*rows: tuple[str, float, float], zone: str = "America/New_York") -> pd.DataFrame:
    """(시각, 종가, 거래량)"""
    index = pd.DatetimeIndex([pd.Timestamp(at, tz=zone) for at, _, _ in rows])
    prices = {name: [close for _, close, _ in rows] for name in ("Open", "High", "Low", "Close")}
    return pd.DataFrame({**prices, "Volume": [volume for *_, volume in rows]}, index=index)


def source(answer: pd.DataFrame | Exception, asked: list[Any] | None = None) -> YFinanceMinutes:
    def fetch(*args: Any) -> pd.DataFrame:
        if asked is not None:
            asked.append(args)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return YFinanceMinutes(timeout_seconds=1, retry=NO_WAIT, fetch=fetch)


def test_keeps_the_exchange_time() -> None:
    bars = to_bars(frame(("2026-12-31 09:30", 10, 5), ("2026-12-31 09:35", 11, 6)))
    assert [(bar.t.isoformat(), bar.c, bar.v) for bar in bars] == [
        ("2026-12-31T09:30:00-05:00", 10, 5),
        ("2026-12-31T09:35:00-05:00", 11, 6),
    ]


def test_drops_empty_bars_and_keeps_the_last_of_the_same_time() -> None:
    nan = float("nan")
    rows = [
        ("2026-12-31 09:35", 11, 6),
        ("2026-12-31 09:30", 10, nan),
        ("2026-12-31 09:40", nan, 0),
    ]
    bars = to_bars(frame(*rows, ("2026-12-31 09:35", 12, 7), ("2026-12-31 09:45", 0, 0)))
    assert [(bar.t.minute, bar.c, bar.v) for bar in bars] == [(30, 10, None), (35, 12, 7)]


async def test_units_match_the_daily_chart() -> None:
    answer = frame(("2026-12-31 09:30", 9, 5), zone="UTC")
    asked: list[Any] = []
    assert (await source(answer, asked).bars("JPYKRW=X", "5d", 15))[0].c == 900
    assert (await source(answer).bars("BTC-USD", "1d", 5))[0].v is None
    assert asked == [("JPYKRW=X", "5d", 15, 1)]


async def test_failures() -> None:
    assert await source(pd.DataFrame()).bars("AAPL", "1d", 5) == []
    assert await source(YFPricesMissingError("AAPL", "")).bars("AAPL", "1d", 5) == []
    with pytest.raises(CandlesNotFoundError):
        await source(YFTzMissingError("NOPE")).bars("NOPE", "1d", 5)
    with pytest.raises(ProviderError):
        await source(ConnectionError()).bars("AAPL", "1d", 5)


@pytest.mark.live
async def test_live() -> None:
    minutes = YFinanceMinutes(timeout_seconds=10)
    bars = await minutes.bars("AAPL", "5d", 15)
    minutes.close()
    assert len(bars) > 60
    assert {bar.t.hour for bar in bars} <= set(range(9, 16))
