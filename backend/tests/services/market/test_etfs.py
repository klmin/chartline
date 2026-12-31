import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import get_args

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles, Quote
from app.services.market.breadth import HOLIDAY_RETRY_SECONDS
from app.services.market.etfs import GROUPS, RETRY_SECONDS, SPY, EtfGroup, EtfService, GroupKey
from app.services.market.quotes import QuoteService

NOW = datetime(2026, 12, 15, 18, tzinfo=UTC)  # 뉴욕 15일 13시(장중), 서울 16일 3시
TODAY = date(2026, 12, 15)
YESTERDAY = TODAY - timedelta(days=1)
SECTORS = list(GROUPS["sector"].names)


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


class Market:
    """ETF 마다 하루에 오르는 폭이 다르다. 묶음의 뒤쪽일수록 많이 오르고 기준 ETF 는 그대로다"""

    name, max_codes = "fake", 20

    def __init__(self) -> None:
        self.clock = Clock()
        self.now = NOW
        self.last = TODAY
        self.lasts: dict[str, date] = {}  # 이 ETF 만 봉이 여기까지다
        self.errors: dict[str, Exception] = {}
        self.quote_error: Exception | None = None
        self.calls: list[str] = []
        self.running = self.peak = 0
        self.gate = asyncio.Event()  # 닫으면 일봉이 오지 않는다
        self.gate.set()

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        self.calls.append(code)
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0)
        await self.gate.wait()
        self.running -= 1
        if code in self.errors:
            raise self.errors[code]
        places = [list(g.names).index(code) for g in GROUPS.values() if code in g.names]
        step = 0.01 * places[0] if places else 0.0
        last = self.lasts.get(code, min(self.last, end))
        days = [start + timedelta(days=n) for n in range((last - start).days + 1)]
        return DailyCandles(
            candles=[
                Candle(t=t, o=c, h=c, l=c, c=c, v=1)
                for t, c in ((day, 100 + step * i) for i, day in enumerate(days))
            ]
        )

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        if self.quote_error:
            raise self.quote_error
        return {
            code: Quote(code=code, price=10, change_rate=0.01, at=NOW)
            for code in codes
            if code != "XLB"
        }

    def quote_service(self) -> QuoteService:
        return QuoteService(self, TtlCache(ttl_seconds=60, clock=self.clock))

    def service(self) -> EtfService:
        return EtfService(self, self.quote_service(), now=lambda: self.now, clock=self.clock)


async def settled(service: EtfService, key: GroupKey = "sector") -> EtfGroup:
    await service.group(key)
    await service.wait_idle()
    return await service.group(key)


def test_table() -> None:
    assert set(GROUPS) == set(get_args(GroupKey))
    codes = [code for group in GROUPS.values() for code in group.names]
    assert len(codes) == len(set(codes))
    for group in GROUPS.values():
        assert len(set(group.names.values())) == len(group.names)


async def test_does_not_wait_for_candles() -> None:
    market = Market()
    service = market.service()
    market.gate.clear()
    first = await service.group("sector")
    assert (first.pending, first.as_of) == (True, None)
    assert [item.code for item in first.items] == SECTORS
    assert {i.code: i.change_rate for i in first.items} == {
        code: None if code == "XLB" else 0.01 for code in SECTORS
    }

    market.gate.set()
    await service.wait_idle()
    result = await service.group("sector")
    assert (result.pending, result.as_of) == (False, YESTERDAY)  # 오늘 봉은 장중이라 뺀다
    assert [item.code for item in result.items] == list(reversed(SECTORS))
    assert (result.base, result.base_change_rate, result.quoted_at) == (SPY, 0.01, NOW)
    assert all(i.return_60 is not None and i.rsi is not None for i in result.items[:-1])


async def test_base_is_subtracted_only_when_the_group_has_one() -> None:
    market = Market()
    service = market.service()
    domestic = await settled(service, "domestic")
    bond = await settled(service, "bond")
    assert (domestic.base, bond.base, bond.base_change_rate) == ("069500.KS", None, None)
    assert bond.items[0].code == "HYG"
    assert (bond.items[0].return_20 or 0) > 0
    # 서울은 이미 16일이라 15일 봉이 확정됐다
    assert (domestic.as_of, bond.as_of) == (TODAY, YESTERDAY)


async def test_once_per_trading_day_and_only_the_asked_group() -> None:
    market = Market()
    service = market.service()
    await asyncio.gather(service.group("sector"), service.group("sector"), service.group("theme"))
    await service.wait_idle()
    assert sorted(market.calls) == sorted([*SECTORS, *GROUPS["theme"].names, SPY])
    assert market.peak == 2
    calls = len(market.calls)
    market.clock.now += 20 * 3600
    await settled(service)
    assert len(market.calls) == calls

    market.now += timedelta(days=1)
    market.last += timedelta(days=1)
    stale = await service.group("sector")
    assert (stale.pending, stale.as_of) == (True, YESTERDAY)  # 받는 동안에는 앞의 값을 준다
    assert (await settled(service)).as_of == TODAY
    assert len(market.calls) == calls + len(SECTORS) + 1


async def test_day_without_new_bar_is_checked_again_after_hours() -> None:
    market = Market()
    market.last = YESTERDAY - timedelta(days=1)  # 어제가 휴장일이었다
    service = market.service()
    for _ in range(2):
        assert (await settled(service)).as_of == market.last
    assert len(market.calls) == len(SECTORS) + 1
    market.clock.now += HOLIDAY_RETRY_SECONDS
    market.last = YESTERDAY
    assert (await settled(service)).as_of == YESTERDAY


@pytest.mark.parametrize("error", [ProviderError("x"), CandlesNotFoundError("XLK"), ValueError()])
async def test_one_failure_leaves_the_rest(error: Exception) -> None:
    market = Market()
    market.errors["XLK"] = error
    service = market.service()
    result = await settled(service)
    assert (result.pending, result.as_of) == (False, YESTERDAY)
    items = {item.code: item for item in result.items}
    assert (items["XLK"].as_of, items["XLK"].rsi, items["XLK"].change_rate) == (None, None, 0.01)
    assert items["XLF"].return_20 is not None
    market.calls.clear()

    await settled(service)
    assert market.calls == []
    market.clock.now += RETRY_SECONDS
    market.errors.clear()
    result = await settled(service)
    assert market.calls == ["XLK"]  # 실패한 것만 다시 받는다
    assert all(item.as_of == YESTERDAY for item in result.items)


async def test_without_base_only_relative_returns_are_empty() -> None:
    market = Market()
    market.errors[SPY] = ProviderError("down")
    item = (await settled(market.service())).items[0]
    assert (item.return_20, item.return_60) == (None, None)
    assert item.from_average is not None


async def test_late_etf_keeps_its_own_day() -> None:
    market = Market()
    market.lasts["XLU"] = YESTERDAY - timedelta(days=3)
    result = await settled(market.service())
    assert result.as_of == YESTERDAY
    days = {item.code: item.as_of for item in result.items}
    assert days.pop("XLU") == YESTERDAY - timedelta(days=3)
    assert set(days.values()) == {YESTERDAY}


async def test_late_base_leaves_rsi_and_average_of_the_day() -> None:
    market = Market()
    fresh = {item.code: item for item in (await settled(market.service())).items}
    market.lasts[SPY] = YESTERDAY - timedelta(days=1)
    for item in (await settled(market.service())).items:
        same = fresh[item.code]
        assert item.as_of == YESTERDAY
        assert (item.rsi, item.from_average) == (same.rsi, same.from_average)
        assert (item.return_20, item.return_60) == (None, None)


async def test_failure_keeps_last_value() -> None:
    market = Market()
    service = market.service()
    first = await settled(service)
    market.now += timedelta(days=1)
    market.errors = {code: ProviderError("down") for code in [*SECTORS, SPY]}
    assert (await settled(service)).items == first.items


async def test_without_quotes_only_today_is_empty() -> None:
    market = Market()
    market.quote_error = ProviderError("down")
    result = await settled(market.service())
    assert (result.quoted_at, result.base_change_rate) == (None, None)
    assert {item.change_rate for item in result.items} == {None}
    assert result.items[0].return_20 is not None


async def test_close_cancels_refresh() -> None:
    market = Market()
    market.gate.clear()
    service = market.service()
    await service.group("sector")
    await service.aclose()
    await asyncio.wait_for(service.wait_idle(), 1)
