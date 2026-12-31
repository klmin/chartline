"""글로벌 시황판: 정해 둔 항목의 현재값과 전 거래일 대비 등락(ADR 0012, phase6-market-overview.md)."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime
from itertools import batched
from math import floor, log10
from typing import Literal

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.fixed import FIXED_SYMBOLS
from app.market.http import ProviderError
from app.market.port import QuoteSource, YieldSource
from app.market.schemas import ExtendedQuote, Quote, Session, YieldCurve

log = logging.getLogger(__name__)

Curves = tuple[YieldCurve, YieldCurve]  # 가장 최근 거래일, 그 앞 거래일

# percent: 값 자체가 % 인 금리, spread: 두 금리의 차이(%p). 둘 다 등락은 bp 로 보여 준다
Unit = Literal["price", "percent", "spread"]
YIELD_TIMEOUT_SECONDS = 3.0  # 하루 한 번 바뀌는 값 때문에 시황 전체를 기다리게 하지 않는다
YIELD_RETRY_SECONDS = 300.0


@dataclass(frozen=True)
class Entry:
    """야후에서 현재값을 받는 항목"""

    code: str
    unit: Unit = "price"

    @property
    def name(self) -> str:
        return FIXED_SYMBOLS[self.code].name


@dataclass(frozen=True)
class YieldEntry:
    """재무부가 하루 한 번 내는 금리. minus 가 있으면 두 만기의 차이다"""

    code: str
    name: str
    years: float
    minus: float | None = None

    @property
    def unit(self) -> Unit:
        return "percent" if self.minus is None else "spread"

    def value(self, curve: YieldCurve) -> float | None:
        rate = curve.rates.get(self.years)
        base = 0.0 if self.minus is None else curve.rates.get(self.minus)
        return None if rate is None or base is None else rate - base


YIELD_NOTE = (
    "장단기 금리차는 10년물 금리에서 2년물이나 3개월물 금리를 뺀 값입니다. 보통은 만기가 긴 쪽이 높아 "
    "플러스이고, 마이너스(역전)면 짧은 쪽이 더 높다는 뜻입니다. 역전은 앞으로 경기가 나빠져 금리가 내릴 것으로 "
    "보는 사람이 많을 때 나타나지만, 침체가 늘 뒤따르지는 않습니다. 참고값이며 매매 신호가 아닙니다."
)
GROUPS: tuple[tuple[str, tuple[Entry | YieldEntry, ...]], ...] = (
    (
        "미국",
        (
            Entry("^GSPC"),
            Entry("^IXIC"),
            Entry("^NDX"),
            Entry("^DJI"),
            Entry("^RUT"),
            Entry("^SOX"),
            Entry("^VIX"),
            Entry("NQ=F"),
            Entry("ES=F"),
        ),
    ),
    (
        "아시아·유럽",
        (
            Entry("^KS11"),
            Entry("^KQ11"),
            Entry("^N225"),
            Entry("^HSI"),
            Entry("000001.SS"),
            Entry("^STOXX50E"),
        ),
    ),
    (
        "환율",
        (
            Entry("KRW=X"),
            Entry("JPYKRW=X"),
            Entry("EURKRW=X"),
            Entry("JPY=X"),
            Entry("EURUSD=X"),
            Entry("DX-Y.NYB"),
        ),
    ),
    (
        "미 국채 금리",
        (
            YieldEntry("US2Y", "미 국채 2년", 2),
            Entry("^TNX", "percent"),
            YieldEntry("US20Y", "미 국채 20년", 20),
            Entry("^TYX", "percent"),
            YieldEntry("US10Y-US2Y", "장단기 금리차 (10년-2년)", 10, minus=2),
            YieldEntry("US10Y-US3M", "장단기 금리차 (10년-3개월)", 10, minus=0.25),
        ),
    ),
    (
        "원자재",
        (
            Entry("CL=F"),
            Entry("BZ=F"),
            Entry("NG=F"),
            Entry("GC=F"),
            Entry("SI=F"),
            Entry("HG=F"),
        ),
    ),
    ("코인", (Entry("BTC-USD"), Entry("ETH-USD"), Entry("SOL-USD"), Entry("XRP-USD"))),
)
NOTES = {"미 국채 금리": YIELD_NOTE}
UNITS: dict[str, Unit] = {e.code: e.unit for _, entries in GROUPS for e in entries}
CODES = tuple(e.code for _, entries in GROUPS for e in entries if isinstance(e, Entry))


class OverviewQuote(BaseModel):
    """change 는 전 거래일 종가 대비 등락폭(등락률에서 계산), change_rate 는 비율(0.01 = 1%). 등락을 모르면 둘 다 null.
    금리는 등락률이 뜻이 없어 change 만 있을 수 있다. at 이 날짜뿐이면 하루 한 번 나오는 값이다.
    session 과 extended 의 뜻은 Quote 와 같다"""

    price: float
    change: float | None
    change_rate: float | None
    at: datetime | date
    session: Session | None = None
    extended: ExtendedQuote | None = None


class OverviewItem(BaseModel):
    """quote 가 null 이면 제공처가 이 항목을 주지 않았다. has_chart 가 거짓이면 일봉이 없다"""

    code: str
    name: str
    unit: Unit
    has_chart: bool
    quote: OverviewQuote | None


class OverviewGroup(BaseModel):
    name: str
    items: list[OverviewItem]
    note: str | None = Field(description="처음 보는 사람을 위한 설명")


class MarketOverview(BaseModel):
    source: str
    groups: list[OverviewGroup]


# 야후의 등락률은 % 로 소수 셋째 자리까지라(ADR 0012) 등락폭이 가격의 5e-6 까지 어긋난다
RATE_ERROR = 5e-6
KRX = (".KS", ".KQ")


def round_change(code: str, price: float, change: float) -> float:
    """오차를 덜어 낸 등락폭. 국내 종목은 10만 원 미만이면 1원, 그 이상이면 주식과 ETF 모두 5원의 배수로만
    움직이므로, 거기에 맞추면 50만 원 미만은 거의 실제 등락폭이 된다. 그 밖에는 호가를 몰라 자릿수만 줄인다"""
    if price <= 0:
        return round(change, 6)
    if code.endswith(KRX):
        tick = 1 if price < 100_000 else 5
        return float(round(change / tick) * tick)
    return round(change, 6 + floor(-log10(price * RATE_ERROR)))


def to_overview_quote(quote: Quote) -> OverviewQuote:
    rate = quote.change_rate
    change = None if rate is None else quote.price - quote.price / (1 + rate)
    return OverviewQuote(
        price=quote.price,
        change=None if change is None else round_change(quote.code, quote.price, change),
        change_rate=None if rate is None else round(rate, 6),
        at=quote.at,
        session=quote.session,
        extended=quote.extended,
    )


def to_yield_quote(entry: YieldEntry, curves: Curves) -> OverviewQuote | None:
    latest, previous = (entry.value(curve) for curve in curves)
    if latest is None:
        return None
    return OverviewQuote(
        price=round(latest, 6),
        change=None if previous is None else round(latest - previous, 6),
        change_rate=None,
        at=curves[0].day,
    )


class OverviewService:
    def __init__(
        self,
        source: QuoteSource,
        cache: TtlCache[str, MarketOverview],
        yields: YieldSource,
        yield_cache: TtlCache[str, bool],
    ) -> None:
        self._source = source
        self._yields = yields
        self._yield_cache = yield_cache
        self._last_curves: Curves | None = None
        self._cache = cache
        self._refreshing: asyncio.Task[MarketOverview] | None = None
        self._last: dict[str, Quote] = {}  # 항목마다 마지막으로 받은 값

    async def overview(self) -> MarketOverview:
        """받지 못한 항목은 비워 둔다. 하나도 받지 못하면 ProviderError(캐시하지 않는다).
        갱신은 한 번에 하나만 돌고, 그동안 온 요청은 같은 결과를 기다린다"""
        cached = self._cache.get(self._key)
        if cached is not None:
            return cached
        if self._refreshing is None:
            self._refreshing = asyncio.create_task(self._refresh())
            self._refreshing.add_done_callback(self._refreshed)
        # 한 요청이 끊겨도 함께 기다리는 요청을 위해 갱신은 계속한다
        return await asyncio.shield(self._refreshing)

    @property
    def _key(self) -> str:
        return f"overview:{self._source.name}"

    def _refreshed(self, task: asyncio.Task[MarketOverview]) -> None:
        self._refreshing = None
        if not task.cancelled():
            task.exception()  # 기다리던 요청이 모두 끊겨도 "처리하지 않은 예외" 경고를 남기지 않는다

    async def _quotes(self) -> tuple[dict[str, Quote], bool]:
        """한 번에 받을 수 있는 만큼 나눠 받는다. 둘째 값은 모든 묶음을 받았는지"""
        batches = batched(CODES, self._source.max_codes, strict=False)
        results = await asyncio.gather(*map(self._source.quotes, batches), return_exceptions=True)
        received: dict[str, Quote] = {}
        failures: list[ProviderError] = []
        for result in results:
            if isinstance(result, ProviderError):
                failures.append(result)
            elif isinstance(result, BaseException):
                raise result
            else:
                received |= result
        if not any(code in received for code in CODES):
            raise (
                failures[0] if failures else ProviderError(f"{self._source.name}: 받은 항목이 없다")
            )
        return received, not failures

    async def _curves(self) -> Curves | None:
        """실패하면 마지막으로 받은 값(날짜가 함께 보인다)을 쓰고, 한동안 다시 부르지 않는다"""
        key = self._yields.name
        if self._yield_cache.get(key) is None:
            try:
                async with asyncio.timeout(YIELD_TIMEOUT_SECONDS):
                    self._last_curves = await self._yields.latest()
                self._yield_cache.set(key, True)
            except (ProviderError, TimeoutError) as error:
                log.warning("국채 금리를 받지 못했다: %s", error or "timeout")
                self._yield_cache.set(key, True, ttl_seconds=YIELD_RETRY_SECONDS)
        return self._last_curves

    async def _refresh(self) -> MarketOverview:
        """일부 묶음만 실패하면 그 항목은 마지막으로 받은 값(기준 시각이 함께 보인다)을 쓰고, 캐시하지 않아
        다음 요청에서 다시 받는다"""
        # 시세가 먼저 실패해도 금리까지 기다린다. 안 하면 도는 중인 금리 호출을 다음 요청이 또 부른다
        received, curves = await asyncio.gather(
            self._quotes(), self._curves(), return_exceptions=True
        )
        if isinstance(received, BaseException):
            raise received
        if isinstance(curves, BaseException):
            raise curves
        quotes, complete = received
        self._last |= quotes
        if not complete:
            return to_overview(self._source.name, self._last, curves)
        result = to_overview(self._source.name, quotes, curves)
        self._cache.set(self._key, result)
        return result


def to_overview(source: str, quotes: dict[str, Quote], curves: Curves | None) -> MarketOverview:
    def quote_of(entry: Entry | YieldEntry) -> OverviewQuote | None:
        if isinstance(entry, YieldEntry):
            return curves and to_yield_quote(entry, curves)
        quote = quotes.get(entry.code)
        return None if quote is None else to_overview_quote(quote)

    def item(entry: Entry | YieldEntry) -> OverviewItem:
        return OverviewItem(
            code=entry.code,
            name=entry.name,
            unit=entry.unit,
            has_chart=isinstance(entry, Entry),
            quote=quote_of(entry),
        )

    return MarketOverview(
        source=source,
        groups=[
            OverviewGroup(name=name, items=[item(e) for e in es], note=NOTES.get(name))
            for name, es in GROUPS
        ],
    )
