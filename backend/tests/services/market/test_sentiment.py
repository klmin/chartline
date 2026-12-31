import asyncio
import math
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from app.analysis.sentiment import KOREA_SYMBOLS, MIN_BARS, SYMBOLS, factors, total_score
from app.core.cache import TtlCache
from app.market.fixed import FixedSymbolSource
from app.market.http import ProviderError
from app.market.schemas import Candle, DailyCandles
from app.market.search import SymbolSearch
from app.services.chart.chart import ChartService
from app.services.market.sentiment import (
    FIRST_RETRY_SECONDS,
    MONTH_BARS,
    RETRY_SECONDS,
    MarketSentiment,
    SentimentService,
)

NOW = datetime(2026, 12, 15, 18, tzinfo=UTC)  # 뉴욕 13시: 오늘 봉은 장중이다
TODAY = date(2026, 12, 15)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def close_of(code: str, day: date) -> float:
    return 100 + 10 * math.sin(
        day.toordinal() * (0.05 + 0.03 * (*SYMBOLS, *KOREA_SYMBOLS).index(code))
    )


class Market:
    """종목마다 다르게 흔들리는 시세. absent 는 그 종목만 쉰 날"""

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
        closes = [(day, close_of(code, day)) for day in days if day != self.absent.get(code)]
        closes.append((TODAY, self.today_close))
        closes = [(day, close) for day, close in closes if start <= day <= end]
        return DailyCandles(candles=[Candle(t=t, o=c, h=c, l=c, c=c, v=1) for t, c in closes])


def service(market: Market, clock: Clock | None = None, now: datetime = NOW) -> SentimentService:
    clock = clock or Clock()
    charts = ChartService(
        market,
        SymbolSearch([FixedSymbolSource()]),
        TtlCache(ttl_seconds=1, clock=clock),
        today=lambda: TODAY,
        now=lambda: now,
    )
    cache = TtlCache[str, MarketSentiment | ProviderError](ttl_seconds=3600, clock=clock)
    return SentimentService(charts, cache, now=lambda: now)


async def test_uses_settled_days_shared_by_every_symbol() -> None:
    market = Market()
    market.absent["EEM"] = TODAY - timedelta(days=1)
    result = await service(market).current()
    assert result.as_of == TODAY - timedelta(days=2)
    assert [f.name for f in result.factors] == [
        "S&P 500 추세",
        "변동성 (VIX)",
        "하이일드 회사채와 국채 비교",
        "신흥국과 미국 주식 비교",
        "여러 종목이 고르게 오르는지",
    ]

    spiked = Market()
    spiked.today_close = 9999
    assert await service(spiked).current() == await service(Market()).current()


async def test_past_scores_are_5_and_21_bars_before_last() -> None:
    result = await service(Market()).current()
    days = [TODAY - timedelta(days=n) for n in range(MIN_BARS + MONTH_BARS, 0, -1)]
    total = total_score(factors({c: np.array([close_of(c, d) for d in days]) for c in SYMBOLS}))
    expected = [round(float(total[i]), 1) for i in (-1, -6, -22)]
    assert len(set(expected)) == 3
    assert [result.score, result.week_ago, result.month_ago] == expected


async def test_today_is_new_york_date() -> None:
    late = datetime(2026, 12, 16, 3, tzinfo=UTC)  # 뉴욕은 아직 12-15 22시
    result = await service(Market(), now=late).current()
    assert result.as_of == TODAY - timedelta(days=1)


async def test_fetches_enough_weekdays() -> None:
    """주말과 한 해 12일쯤의 휴장을 빼도 하한을 채운다"""
    calls: list[tuple[date, date]] = []

    class Recorder(Market):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            calls.append((start, end))
            return await super().daily(code, start, end)

    await service(Recorder()).current()
    start, end = calls[0]
    weekdays = sum((start + timedelta(days=n)).weekday() < 5 for n in range((end - start).days))
    assert weekdays - 12 * (end - start).days / 365 >= MIN_BARS + MONTH_BARS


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


async def test_first_failure_is_shared_and_retried_after_a_minute() -> None:
    market, clock = Market(), Clock()
    sentiment = service(market, clock)
    market.error = ProviderError("down")
    results = await asyncio.gather(*(sentiment.current() for _ in range(3)), return_exceptions=True)
    assert all(isinstance(result, ProviderError) for result in results)
    assert market.calls == len(SYMBOLS)

    market.error = None
    clock.now = FIRST_RETRY_SECONDS + 1
    assert await sentiment.current()


async def test_korea_uses_its_own_symbols_and_each_exchange_date() -> None:
    market = Market()
    before = datetime(2026, 12, 14, 23, tzinfo=UTC)  # 서울 15일 08시, 런던은 14일 23시
    result = await service(market, now=before).current("kr")
    # 서울의 14일 봉은 끝났지만 환율의 14일 봉이 끝나지 않아 13일까지 쓴다
    assert result.as_of == TODAY - timedelta(days=2)
    assert [f.name for f in result.factors] == [
        "코스피 추세",
        "코스닥 추세",
        "변동성 (코스피)",
        "원/달러 환율",
        "주식과 국채 비교",
    ]
    after = datetime(2026, 12, 15, 1, tzinfo=UTC)  # 서울 10시, 런던 15일 01시
    assert (await service(market, now=after).current("kr")).as_of == TODAY - timedelta(days=1)


async def test_markets_do_not_share_values_or_failures() -> None:
    market = Market()
    sentiment = service(market)
    us = await sentiment.current("us")
    market.error = ProviderError("down")
    with pytest.raises(ProviderError):
        await sentiment.current("kr")
    assert await sentiment.current("us") == us
