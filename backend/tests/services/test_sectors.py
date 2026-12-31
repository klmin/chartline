import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles, Quote
from app.services.breadth import HOLIDAY_RETRY_SECONDS
from app.services.quotes import QuoteService
from app.services.sectors import BASE, RETRY_SECONDS, SECTORS, SectorService

NOW = datetime(2026, 12, 15, 18, tzinfo=UTC)  # 뉴욕 13시: 오늘 봉은 장중이다
TODAY = date(2026, 12, 15)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


class Market:
    """ETF 마다 하루에 오르는 폭이 다르다. SECTORS 의 뒤쪽일수록 많이 오른다"""

    name, max_codes = "fake", 20

    def __init__(self) -> None:
        self.clock = Clock()
        self.now = NOW
        self.last = TODAY - timedelta(days=1)
        self.absent: dict[str, date] = {}
        self.error: Exception | None = None
        self.quote_error: Exception | None = None
        self.calls: list[str] = []
        self.running = self.peak = 0

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append(code)
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0)
        self.running -= 1
        if self.error:
            raise self.error
        step = 0.01 * [*SECTORS, BASE].index(code)
        days = [start + timedelta(days=n) for n in range((self.last - start).days + 1)]
        closes = {day: 100 + step * i for i, day in enumerate(days) if day != self.absent.get(code)}
        closes[self.now.date()] = 9999.0
        return DailyCandles(
            candles=[Candle(t=t, o=c, h=c, l=c, c=c, v=1) for t, c in closes.items()]
        )

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        if self.quote_error:
            raise self.quote_error
        return {
            code: Quote(code=code, price=10, change_rate=0.01, at=NOW)
            for code in codes
            if code != "XLB"
        }

    def service(self) -> SectorService:
        return SectorService(
            self,
            QuoteService(self, TtlCache(ttl_seconds=60, clock=self.clock)),
            TtlCache(ttl_seconds=7 * 24 * 3600, max_entries=1, clock=self.clock),
            now=lambda: self.now,
        )


async def test_sorted_by_relative_return_of_settled_days() -> None:
    result = await Market().service().current()
    assert result.as_of == TODAY - timedelta(days=1)
    assert [item.code for item in result.items] == list(reversed(SECTORS))
    assert (result.quoted_at, result.base_change_rate) == (NOW, 0.01)
    rates = {item.code: item.change_rate for item in result.items}
    assert rates == {code: None if code == "XLB" else 0.01 for code in SECTORS}
    assert all(item.rsi and item.from_average is not None for item in result.items[:-1])


async def test_uses_last_day_shared_by_every_etf() -> None:
    market = Market()
    market.absent["XLRE"] = TODAY - timedelta(days=1)
    assert (await market.service().current()).as_of == TODAY - timedelta(days=2)


async def test_without_quotes_only_today_is_empty() -> None:
    market = Market()
    market.quote_error = ProviderError("down")
    result = await market.service().current()
    assert (result.quoted_at, result.base_change_rate) == (None, None)
    assert {item.change_rate for item in result.items} == {None}
    assert result.items[0].relative_20 is not None


async def test_once_per_trading_day() -> None:
    market = Market()
    service = market.service()
    await asyncio.gather(service.current(), service.current())
    assert sorted(market.calls) == sorted([*SECTORS, BASE])
    assert market.peak == 2
    market.clock.now += 20 * 3600
    await service.current()
    assert len(market.calls) == 12

    market.now += timedelta(days=1)
    market.last += timedelta(days=1)
    assert (await service.current()).as_of == TODAY
    assert len(market.calls) == 24


async def test_day_without_new_bar_is_checked_again_after_hours() -> None:
    market = Market()
    market.last -= timedelta(days=1)  # 어제가 휴장일이었다
    service = market.service()
    for _ in range(2):
        assert (await service.current()).as_of == TODAY - timedelta(days=2)
    assert len(market.calls) == 12
    market.clock.now += HOLIDAY_RETRY_SECONDS
    market.last += timedelta(days=1)
    assert (await service.current()).as_of == TODAY - timedelta(days=1)


async def test_failure_keeps_last_value() -> None:
    market = Market()
    service = market.service()
    first = await service.current()
    market.calls.clear()

    market.now += timedelta(days=1)
    market.error = ProviderError("down")
    for _ in range(2):
        assert (await service.current()).items == first.items
    calls = len(market.calls)
    assert calls <= 4  # 하나가 실패하면 나머지를 부르지 않는다
    market.clock.now += RETRY_SECONDS
    market.error = None
    await service.current()
    assert len(market.calls) == calls + 12


@pytest.mark.parametrize("error", [ProviderError("down"), CandlesNotFoundError("XLK")])
async def test_first_failure_is_an_error(error: Exception) -> None:
    market = Market()
    market.error = error
    with pytest.raises(ProviderError):
        await market.service().current()


async def test_etf_without_bars_is_an_error() -> None:
    class Empty(Market):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            return DailyCandles() if code == "XLB" else await super().daily(code, start, end)

    with pytest.raises(ProviderError):
        await Empty().service().current()
