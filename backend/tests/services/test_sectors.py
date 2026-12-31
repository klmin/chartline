import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.schemas import Quote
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
        self.absent: dict[str, date] = {}
        self.error: Exception | None = None
        self.quote_error: Exception | None = None
        self.calls = 0

    async def daily_closes(self, codes: Sequence[str]) -> dict[str, dict[date, float]]:
        self.calls += 1
        await asyncio.sleep(0)
        if self.error:
            raise self.error
        days = [TODAY - timedelta(days=n) for n in range(300, -1, -1)]
        return {
            code: {
                day: 9999.0 if day == TODAY else 100 + 0.01 * n * i
                for i, day in enumerate(days)
                if day != self.absent.get(code)
            }
            for n, code in enumerate(codes)
        }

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
            TtlCache(ttl_seconds=3600, clock=self.clock),
            now=lambda: NOW,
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


async def test_failure_keeps_last_value() -> None:
    market = Market()
    service = market.service()
    first, _ = await asyncio.gather(service.current(), service.current())
    assert market.calls == 1

    market.clock.now, market.error = 3601, ProviderError("down")
    for _ in range(2):
        assert (await service.current()).items == first.items
    assert market.calls == 2
    market.clock.now += RETRY_SECONDS
    market.error = None
    await service.current()
    assert market.calls == 3


async def test_first_failure_is_an_error() -> None:
    market = Market()
    market.error = ProviderError("down")
    with pytest.raises(ProviderError):
        await market.service().current()


async def test_absent_etf_is_an_error() -> None:
    class Partial(Market):
        async def daily_closes(self, codes: Sequence[str]) -> dict[str, dict[date, float]]:
            return await super().daily_closes([code for code in codes if code != BASE])

    with pytest.raises(ProviderError, match=BASE):
        await Partial().service().current()
