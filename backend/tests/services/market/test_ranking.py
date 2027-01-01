import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest

from app.market.http import ProviderError
from app.market.schemas import Stock
from app.services.market.ranking import (
    MarketUnavailableError,
    RankingService,
    kr_market,
    market_of,
    ranked,
    us_market,
)

NOW = datetime(2026, 12, 31, 17, 30, tzinfo=UTC)


def stock(code: str, cap: float | None = None, **fields: Any) -> Stock:
    values = {"price": 10, "change_rate": 0.01, "volume": 5, "turnover": 50, "shares": 7}
    return Stock(**{"code": code, "name": code, "market_cap": cap, "at": NOW, **values, **fields})


class Us:
    name = "fake-us"

    def __init__(self) -> None:
        self.stocks = [
            stock("AAPL", 400, per=37, pbr=43, volume=9, turnover=90),
            stock("GOOGL", 342, company="Alphabet Inc.", turnover=80),
            stock("GOOG", 338, company="Alphabet Inc.", turnover=70),
            stock("NVDA", 323, at=NOW + timedelta(minutes=1), volume=30, turnover=60),
            stock("WFC-PD"),
        ]
        self.error: ProviderError | None = None
        self.stock_error: ProviderError | None = None
        self.gate: asyncio.Event | None = None
        self.calls: list[str] = []

    async def _list(self, name: str) -> list[Stock]:
        self.calls.append(name)
        if self.error:
            raise self.error
        return self.stocks

    async def largest(self) -> list[Stock]:
        return await self._list("largest")

    async def busiest(self) -> list[Stock]:
        return await self._list("busiest")

    async def stock(self, code: str) -> Stock | None:
        self.calls.append(code)
        if self.gate:
            await self.gate.wait()
        if self.stock_error:
            raise self.stock_error
        extra = [stock("TINY", 1)]
        return next((s for s in [*self.stocks, *extra] if s.code == code), None)


class Kr:
    name = "fake-kr"
    calls = 0

    async def all(self) -> list[Stock]:
        self.calls += 1
        day = date(2026, 12, 30)
        return [
            stock("005930.KS", 590, name="삼성전자", at=day),
            stock("005935.KS", 80, name="삼성전자우", at=day),
            stock("999999.KQ", 1, name="멈춘종목", at=day, volume=0, turnover=0),
        ]


async def test_market_cap_counts_a_company_once() -> None:
    ranking = await RankingService({"us": us_market(Us())}).ranking("us", "market_cap")
    assert [(i.rank, i.code, i.value, i.others) for i in ranking.items] == [
        (1, "AAPL", 400, []),
        (2, "GOOGL", 342, ["GOOG"]),
        (3, "NVDA", 323, []),
    ]
    assert ranking.items[2].name == "엔비디아"
    assert (ranking.at, ranking.stale, ranking.currency) == (
        NOW + timedelta(minutes=1),
        False,
        "USD",
    )


async def test_volume_and_turnover_share_a_list_and_count_each_stock() -> None:
    us = Us()
    service = RankingService({"us": us_market(us)})
    turnover = await service.ranking("us", "turnover")
    volume = await service.ranking("us", "volume")
    assert [i.code for i in turnover.items] == ["AAPL", "GOOGL", "GOOG", "NVDA", "WFC-PD"]
    assert volume.items[0].code == "NVDA"
    assert us.calls == ["busiest"]


def test_ranks_up_to_100_and_breaks_ties_by_code() -> None:
    rows = ranked([stock(f"S{n:03}", 1) for n in reversed(range(150))], "market_cap")
    assert len(rows) == 100
    assert [row.stock.code for row in rows[:2]] == ["S000", "S001"]


async def test_domestic_uses_one_response_and_counts_each_stock() -> None:
    kr = Kr()
    service = RankingService({"kr": kr_market(kr)})
    caps = await service.ranking("kr", "market_cap")
    volume = await service.ranking("kr", "volume")
    profile = await service.profile("005935.KS")
    assert [i.code for i in caps.items] == ["005930.KS", "005935.KS", "999999.KQ"]
    assert [i.code for i in volume.items] == ["005930.KS", "005935.KS"]  # 거래가 없으면 뺀다
    assert profile is not None
    assert (profile.market_cap, profile.market_cap_rank, profile.per) == (80, 2, None)
    assert (caps.at, kr.calls) == (date(2026, 12, 30), 1)


async def test_company_cap_adds_every_class_of_the_company() -> None:
    day = date(2026, 12, 30)
    caps = {"005930.KS": 400, "005935.KS": 80, "00593K.KS": 5, "005940.KS": 9, "000020.KS": None}
    source = AsyncMock()
    source.name = "fake"
    source.all.return_value = [stock(code, cap, at=day) for code, cap in caps.items()]
    service = RankingService({"kr": kr_market(source)})

    assert await service.company_cap("005930.KS") == (485, day)
    assert await service.company_cap("005935.KS") == (485, day)
    assert await service.company_cap("000020.KS") is None
    assert await service.company_cap("999999.KS") is None
    assert await RankingService({}).company_cap("005930.KS") is None

    source.all.side_effect = ProviderError("장애")
    down = RankingService({"kr": kr_market(source)})
    assert await down.company_cap("005930.KS") is None


async def test_korea_breadth_counts_traded_stocks_by_market() -> None:
    day = date(2026, 12, 30)
    moves = {"1.KS": 0.3, "2.KS": 0.01, "3.KS": -0.02, "4.KS": 0.0, "5.KQ": -0.2998, "6.KQ": None}
    stocks = [stock(code, 1, at=day, change_rate=rate) for code, rate in moves.items()]
    stocks.append(stock("7.KS", 1, at=day, change_rate=0.0, volume=0, turnover=0))  # 거래정지
    source = AsyncMock()
    source.name, source.all.return_value = "fake", stocks
    result = await RankingService({"kr": kr_market(source)}).korea_breadth()

    assert (result.as_of, result.stale) == (day, False)
    kospi, kosdaq = result.markets
    assert (kospi.advancing, kospi.declining, kospi.unchanged) == (2, 1, 1)
    assert (kospi.surged, kospi.plunged) == (1, 0)
    assert kospi.turnover == sum(s.turnover for s in stocks[:4])
    assert (kosdaq.advancing, kosdaq.declining, kosdaq.plunged) == (0, 1, 1)

    source.all.return_value = stocks[-1:]  # 셀 것이 없으면 0 이라고 하지 않는다
    with pytest.raises(ProviderError):
        await RankingService({"kr": kr_market(source)}).korea_breadth()


async def test_profile_and_rank() -> None:
    us = Us()
    service = RankingService({"us": us_market(us)})
    apple, goog, tiny = [await service.profile(code) for code in ("AAPL", "GOOG", "TINY")]
    assert apple is not None
    assert goog is not None
    assert tiny is not None
    assert (apple.market_cap_rank, apple.outside, apple.per, apple.pbr) == (1, None, 37, 43)
    assert (goog.market_cap_rank, goog.market_cap) == (2, 338)
    assert (tiny.market_cap_rank, tiny.outside) == (None, 100)
    await service.profile("AAPL")
    assert us.calls == ["AAPL", "largest", "GOOG", "TINY"]


async def test_profile_without_cap_or_ranking() -> None:
    us = Us()
    service = RankingService({"us": us_market(us)})
    preferred = await service.profile("WFC-PD")
    assert preferred is not None
    assert (preferred.market_cap_rank, preferred.outside) == (None, None)

    us.error = ProviderError("down")
    apple = await service.profile("AAPL")
    assert apple is not None
    assert (apple.market_cap, apple.market_cap_rank, apple.outside) == (400, None, None)


async def test_one_failed_stock_pauses_the_others_but_not_the_ranking() -> None:
    us, now = Us(), 0.0
    market = us_market(us, clock=lambda: now)
    service = RankingService({"us": market})
    assert await market.find("AAPL") == (us.stocks[0], False)
    now, us.stock_error = 2 * 3600, ProviderError("down")
    for code in ("NVDA", "GOOG", "NVDA"):
        with pytest.raises(ProviderError, match="down"):
            await market.find(code)
    assert await market.find("AAPL") == (us.stocks[0], True)
    assert us.calls == ["AAPL", "NVDA"]

    us.stock_error = None
    assert (await service.ranking("us", "volume")).items
    now += 60
    assert await market.find("GOOG") == (us.stocks[2], False)
    assert await market.find("AAPL") == (us.stocks[0], False)


async def test_last_value_stays_until_pushed_out_by_other_stocks() -> None:
    us, now = Us(), 0.0
    market = us_market(us, kept=2, clock=lambda: now)
    await market.find("AAPL")
    now, us.stock_error = 30 * 24 * 3600, ProviderError("down")
    assert await market.find("AAPL") == (us.stocks[0], True)
    now, us.stock_error = now + 60, None
    await market.find("NVDA")
    await market.find("GOOG")
    us.calls.clear()
    await market.find("NVDA")
    assert us.calls == []
    await market.find("AAPL")
    assert us.calls == ["AAPL"]


async def test_stock_pushed_out_while_loading_is_not_asked_twice() -> None:
    us = Us()
    us.gate = asyncio.Event()
    market = us_market(us, kept=1)
    waiting = [asyncio.create_task(market.find("AAPL"))]
    await asyncio.sleep(0)
    waiting.append(asyncio.create_task(market.find("NVDA")))
    await asyncio.sleep(0)
    waiting.append(asyncio.create_task(market.find("AAPL")))
    await asyncio.sleep(0)
    us.gate.set()
    first, _, again = await asyncio.gather(*waiting)
    assert first == again == (us.stocks[0], False)
    assert us.calls == ["AAPL", "NVDA"]


async def test_unknown_or_unavailable() -> None:
    service = RankingService({"us": us_market(Us())})
    assert await service.profile("NONE") is None
    assert await service.profile("BTC-USD") is None
    with pytest.raises(MarketUnavailableError):
        await service.ranking("kr", "volume")
    with pytest.raises(MarketUnavailableError):
        await service.korea_breadth()


@pytest.mark.parametrize(
    ("code", "market"),
    [
        ("AAPL", "us"),
        ("BRK-B", "us"),
        ("005930.KS", "kr"),
        ("247540.KQ", "kr"),
        ("BTC-USD", None),
        ("^GSPC", None),
        ("CL=F", None),
        ("7203.T", None),
    ],
)
def test_market_of(code: str, market: str | None) -> None:
    assert market_of(code) == market
