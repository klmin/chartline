"""거래량·거래대금·시가총액 순위와 종목 하나의 회사 값(ADR 0042)."""

import math
import re
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from weakref import WeakValueDictionary

from pydantic import BaseModel, ConfigDict, Field

from app.core.cache import TtlCache
from app.market.calendar import is_crypto
from app.market.http import ProviderError
from app.market.popular import POPULAR_ENTRIES
from app.market.port import StockListSource, StockScreenSource
from app.market.schemas import Stock
from app.services.latest import Latest, Pause
from app.services.market.korea_breadth import KoreaBreadth, count_moves

MarketKey = Literal["us", "kr"]
RankBy = Literal["volume", "turnover", "market_cap"]
Currency = Literal["USD", "KRW"]

SIZE = 100
MINUTES, HOURS = 60.0, 3600.0
_US_CODE = re.compile(r"[A-Z]+(-[A-Z]{1,3})?")  # AAPL, BRK-B
_KOREAN_NAMES = {entry.symbol.code: entry.symbol.name for entry in POPULAR_ENTRIES}


class RankedStock(BaseModel):
    rank: int
    code: str
    name: str
    price: float
    change_rate: float | None = Field(description="전 거래일 종가 대비. 0.01 = 1%")
    value: float = Field(description="순위를 매긴 값: 주, 또는 그 시장의 통화로 된 금액")
    others: list[str] = Field(description="시가총액 순위에서 한 줄로 합친 같은 회사의 다른 종목")


class Ranking(BaseModel):
    market: MarketKey
    by: RankBy
    source: str
    currency: Currency
    at: datetime | date = Field(
        description="가장 최근 시세의 시각. 날짜뿐이면 하루 한 번 나오는 값"
    )
    stale: bool = Field(description="새로 받지 못해 마지막으로 받은 값을 준다")
    items: list[RankedStock] = Field(description=f"{SIZE}위까지")


class SymbolProfile(BaseModel):
    """모르는 값은 null 이다"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    code: str
    source: str
    currency: Currency
    at: datetime | date
    stale: bool
    market_cap: float | None
    market_cap_rank: int | None = Field(description="미국은 회사, 국내는 종목마다 센다")
    outside: int | None = Field(description="이 순위 밖이다. 순위를 모르면 둘 다 null")
    per: float | None = Field(description="최근 12개월 이익 기준. 적자면 null")
    pbr: float | None
    shares: float | None = Field(description="그 종목의 상장주식수")


class MarketUnavailableError(Exception):
    """이 서버에 그 시장의 자료를 받을 인증키가 없다"""


@dataclass(frozen=True)
class Market:
    """largest 와 busiest 는 저마다 순위에 들 종목이 모두 든 목록이다. 한 응답에 다 오는 시장은 같은 것을 쓴다"""

    source: str
    currency: Currency
    largest: Latest[list[Stock]]
    busiest: Latest[list[Stock]]
    find: Callable[[str], Awaitable[tuple[Stock | None, bool]]]
    rank_age: float  # 종목 하나를 볼 때 이만큼 지난 시총 순위는 새로 받지 않는다


def us_market(
    source: StockScreenSource,
    *,
    kept: int = 512,  # 마지막 값을 두는 종목 수
    clock: Callable[[], float] = time.monotonic,
) -> Market:
    # 시간이 지나도 버리지 않는다. 장애가 길어도 마지막 값을 보인다
    recent: TtlCache[str, Latest[Stock | None]] = TtlCache(ttl_seconds=math.inf, max_entries=kept)
    # recent 에서 밀려나도 받는 중이면 남아 있어 두 번 부르지 않는다
    alive: WeakValueDictionary[str, Latest[Stock | None]] = WeakValueDictionary()
    pause = Pause()  # 야후가 막히면 종목을 바꿔도 막힌다

    async def find(code: str) -> tuple[Stock | None, bool]:
        latest = alive.get(code)
        if latest is None:
            latest = alive[code] = Latest(
                f"us-stock {code}",
                lambda: source.stock(code),
                ttl_seconds=1 * HOURS,
                pause=pause,
                clock=clock,
            )
        recent.set(code, latest)
        return await latest.get()

    return Market(
        source=source.name,
        currency="USD",
        largest=Latest("us-largest", source.largest, ttl_seconds=5 * MINUTES, clock=clock),
        busiest=Latest("us-busiest", source.busiest, ttl_seconds=5 * MINUTES, clock=clock),
        find=find,
        rank_age=1 * HOURS,
    )


def kr_market(source: StockListSource) -> Market:
    everything = Latest(
        "kr-stocks", source.all, ttl_seconds=3 * HOURS, retry_seconds=5 * MINUTES
    )  # 하루 한 번 나오지만 나오는 시각이 정해져 있지 않다

    async def find(code: str) -> tuple[Stock | None, bool]:
        stocks, stale = await everything.get()
        return next((stock for stock in stocks if stock.code == code), None), stale

    return Market(
        source=source.name,
        currency="KRW",
        largest=everything,
        busiest=everything,
        find=find,
        rank_age=3 * HOURS,
    )


def market_of(code: str) -> MarketKey | None:
    if code.endswith((".KS", ".KQ")):
        return "kr"
    return "us" if _US_CODE.fullmatch(code) and not is_crypto(code) else None


@dataclass(frozen=True)
class Row:
    stock: Stock
    value: float
    others: tuple[str, ...] = ()


def _value(stock: Stock, by: RankBy) -> float:
    return getattr(stock, by) or 0.0


def ranked(stocks: Iterable[Stock], by: RankBy) -> list[Row]:
    """큰 값부터 SIZE 개. 값이 없거나 0 이면 뺀다.

    미국의 시총은 종류주마다 회사 전체의 값으로 온다. 같은 회사는 거래대금이 가장 큰 종목 하나로 센다"""
    groups: dict[str, list[Stock]] = {}
    for stock in stocks:
        if _value(stock, by) > 0:
            company = stock.company if by == "market_cap" else None
            groups.setdefault(company or stock.code, []).append(stock)
    rows = []
    for group in groups.values():
        first, *others = sorted(group, key=lambda stock: (-stock.turnover, stock.code))
        rows.append(Row(first, _value(first, by), tuple(sorted(stock.code for stock in others))))
    rows.sort(key=lambda row: (-row.value, row.stock.code))
    return rows[:SIZE]


class RankingService:
    """markets 에 없는 시장은 인증키가 없어 쓸 수 없는 시장이다"""

    def __init__(self, markets: dict[MarketKey, Market]) -> None:
        self._markets = markets

    async def ranking(self, key: MarketKey, by: RankBy) -> Ranking:
        """제공처 장애면 ProviderError"""
        market = self._market(key)
        stocks, stale = await (market.largest if by == "market_cap" else market.busiest).get()
        return Ranking(
            market=key,
            by=by,
            source=market.source,
            currency=market.currency,
            at=max(stock.at for stock in stocks),
            stale=stale,
            items=[
                RankedStock(
                    rank=rank,
                    code=row.stock.code,
                    name=_KOREAN_NAMES.get(row.stock.code, row.stock.name),
                    price=row.stock.price,
                    change_rate=row.stock.change_rate,
                    value=row.value,
                    others=list(row.others),
                )
                for rank, row in enumerate(ranked(stocks, by), start=1)
            ],
        )

    async def korea_breadth(self) -> KoreaBreadth:
        """제공처 장애면 ProviderError"""
        market = self._market("kr")
        stocks, stale = await market.busiest.get()
        markets = count_moves(stocks)
        if not any(m.advancing + m.declining + m.unchanged for m in markets):
            raise ProviderError(f"{market.source}: 등락률을 아는 종목이 없다")
        latest = max(stock.at for stock in stocks)
        day = latest.date() if isinstance(latest, datetime) else latest
        return KoreaBreadth(source=market.source, as_of=day, stale=stale, markets=markets)

    async def company_cap(self, code: str) -> tuple[float, date] | None:
        """국내 회사의 보통주와 우선주를 더한 시가총액과 그 날짜. 종목코드는 앞 다섯 자리가 회사다.

        인증키가 없거나 받지 못했으면 None"""
        try:
            stocks, _ = await self._market("kr").largest.get()
        except (ProviderError, MarketUnavailableError):
            return None
        classes = [stock for stock in stocks if stock.code[:5] == code[:5] and stock.market_cap]
        if all(stock.code != code for stock in classes):
            return None
        day = max(stock.at for stock in classes)
        cap = sum(stock.market_cap or 0 for stock in classes)
        return cap, day.date() if isinstance(day, datetime) else day

    async def profile(self, code: str) -> SymbolProfile | None:
        """국내와 미국의 주식이 아니거나 없는 종목이면 None. 제공처 장애면 ProviderError"""
        key = market_of(code)
        if key is None:
            return None
        market = self._market(key)
        stock, stale = await market.find(code)
        if stock is None:
            return None
        rank, outside = await self._cap_rank(market, stock)
        return SymbolProfile(
            code=code,
            source=market.source,
            currency=market.currency,
            at=stock.at,
            stale=stale,
            market_cap=stock.market_cap,
            market_cap_rank=rank,
            outside=outside,
            per=stock.per,
            pbr=stock.pbr,
            shares=stock.shares,
        )

    async def _cap_rank(self, market: Market, stock: Stock) -> tuple[int | None, int | None]:
        if stock.market_cap is None:
            return None, None
        try:
            stocks, _ = await market.largest.get(market.rank_age)
        except ProviderError:  # 순위만 모르는 것으로 둔다
            return None, None
        for rank, row in enumerate(ranked(stocks, "market_cap"), start=1):
            if stock.code == row.stock.code or stock.code in row.others:
                return rank, None
        return None, SIZE

    def _market(self, key: MarketKey) -> Market:
        if key not in self._markets:
            raise MarketUnavailableError
        return self._markets[key]
