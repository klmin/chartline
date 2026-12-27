import asyncio
from datetime import UTC, date, datetime, timedelta

import pytest

from app.analysis.sentiment import MIN_BARS, SYMBOLS
from app.core.cache import TtlCache
from app.market.fixed import FixedSymbolSource
from app.market.http import ProviderError
from app.market.schemas import Candle, DailyCandles
from app.market.search import SymbolSearch
from app.services.chart import ChartService
from app.services.sentiment import MONTH_BARS, RETRY_SECONDS, MarketSentiment, SentimentService

NOW = datetime(2026, 12, 15, 18, tzinfo=UTC)  # 뉴욕 13시: 오늘 봉은 장중이다
TODAY = date(2026, 12, 15)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


class Market:
    """날마다 1씩 오르는 시세. absent 는 그 종목만 쉰 날"""

    name = "fake"

    def __init__(self, days: int = MIN_BARS + MONTH_BARS + 5) -> None:
        self.days = days
        self.absent: dict[str, date] = {}
        self.today_close = 1.0
        self.error: Exception | None = None
        self.calls = 0

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls += 1
        await asyncio.sleep(0)
        if self.error:
            raise self.error
        days = [TODAY - timedelta(days=n) for n in range(self.days, 0, -1)]
        closes = [(day, 100.0 + i) for i, day in enumerate(days) if day != self.absent.get(code)]
        closes.append((TODAY, self.today_close))
        return DailyCandles(candles=[Candle(t=t, o=c, h=c, l=c, c=c, v=1) for t, c in closes])


def service(market: Market, clock: Clock | None = None) -> SentimentService:
    clock = clock or Clock()
    charts = ChartService(
        market,
        SymbolSearch([FixedSymbolSource()]),
        TtlCache(ttl_seconds=1, clock=clock),
        today=lambda: TODAY,
        now=lambda: NOW,
    )
    cache = TtlCache[str, MarketSentiment](ttl_seconds=3600, clock=clock)
    return SentimentService(charts, cache, now=lambda: NOW)


async def test_uses_settled_days_shared_by_every_symbol() -> None:
    market = Market()
    market.absent["EEM"] = TODAY - timedelta(days=1)
    result = await service(market).current()
    assert result.as_of == TODAY - timedelta(days=2)
    assert [f.name for f in result.factors] == ["추세", "변동성", "회사채", "신흥국", "상승 폭"]

    spiked = Market()
    spiked.today_close = 9999
    assert await service(spiked).current() == await service(Market()).current()


async def test_too_few_bars_is_an_error() -> None:
    assert await service(Market(MIN_BARS + MONTH_BARS)).current()
    with pytest.raises(ProviderError):
        await service(Market(MIN_BARS + MONTH_BARS - 1)).current()


async def test_concurrent_requests_share_one_fetch() -> None:
    market = Market()
    sentiment = service(market)
    await asyncio.gather(sentiment.current(), sentiment.current())
    assert market.calls == len(SYMBOLS)


async def test_failure_keeps_last_value_and_waits_before_retry() -> None:
    market, clock = Market(), Clock()
    sentiment = service(market, clock)
    first = await sentiment.current()

    market.error = ProviderError("down")
    clock.now = 3601
    assert await sentiment.current() == first
    calls = market.calls
    assert await sentiment.current() == first
    assert market.calls == calls

    clock.now += RETRY_SECONDS + 1
    market.error, market.days = None, market.days + 1
    await sentiment.current()
    assert market.calls == calls + len(SYMBOLS)


async def test_failure_without_last_value_is_an_error() -> None:
    market = Market()
    market.error = ProviderError("down")
    with pytest.raises(ProviderError):
        await service(market).current()
