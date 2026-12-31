import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.port import YieldSource
from app.market.schemas import Quote, YieldCurve
from app.services import overview as overview_module
from app.services.overview import CODES, OverviewQuote, OverviewService, to_overview_quote
from tests.market.fakes import FakeYields

REFRESH = 2  # 갱신 한 번의 호출 수
AT = datetime(2026, 12, 23, 11, 5, 40, tzinfo=UTC)


def quote(code: str, price: float = 110.0, rate: float | None = 0.1) -> Quote:
    return Quote(code=code, price=price, change_rate=rate, at=AT)


class FakeQuotes:
    name = "fake"
    max_codes = 20

    def __init__(self, *quotes: Quote, error: Exception | None = None) -> None:
        self.result = {q.code: q for q in quotes}
        self.error = error
        self.calls: list[tuple[str, ...]] = []

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        self.calls.append(tuple(codes))
        if self.error:
            raise self.error
        return self.result


def service(
    source: FakeQuotes, now: list[float] | None = None, yields: YieldSource | None = None
) -> OverviewService:
    clock = now or [0.0]
    return OverviewService(
        source,
        TtlCache(ttl_seconds=60, clock=lambda: clock[0]),
        yields or FakeYields(),
        TtlCache(ttl_seconds=3600, clock=lambda: clock[0]),
    )


def test_change_from_rate() -> None:
    """110 이 +10% 면 전 거래일 종가는 100, 등락폭은 10"""
    assert to_overview_quote(quote("X")) == OverviewQuote(
        price=110.0, change=10.0, change_rate=0.1, at=AT
    )
    assert to_overview_quote(quote("X", 90.0, -0.1)).change == -10.0
    unknown = to_overview_quote(quote("X", rate=None))
    assert (unknown.change, unknown.change_rate) == (None, None)


async def test_missing_items_are_null_in_fixed_order() -> None:
    source = FakeQuotes(quote("^TNX", 5.0, 0.0), quote("^GSPC"))

    result = await service(source).overview()

    items = [i for g in result.groups for i in g.items if i.has_chart]
    assert [i.code for i in items] == list(CODES)
    assert [i.code for i in items if i.quote] == ["^GSPC", "^TNX"]
    assert [i.code for i in items if i.unit == "percent"] == ["^TNX", "^TYX"]
    # 제공처가 한 번에 받는 만큼 나눠 빠짐없이 받는다
    assert [len(call) for call in source.calls] == [20, len(CODES) - 20]
    assert [code for call in source.calls for code in call] == list(CODES)


async def test_caches_for_ttl() -> None:
    source, now = FakeQuotes(quote("^GSPC")), [0.0]
    overview = service(source, now)

    await overview.overview()
    now[0] = 59.0
    await overview.overview()
    assert len(source.calls) == REFRESH
    now[0] = 60.0
    await overview.overview()
    assert len(source.calls) == REFRESH * 2


async def test_nothing_received_is_an_error_and_not_cached() -> None:
    source = FakeQuotes()
    overview = service(source)

    for _ in range(2):
        with pytest.raises(ProviderError):
            await overview.overview()
    assert len(source.calls) == REFRESH * 2


async def test_failed_batch_keeps_last_values_and_is_retried() -> None:
    class Batches(FakeQuotes):
        broken: str | None = None  # 이 항목이 든 묶음이 실패한다
        price = 100.0

        async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
            self.calls.append(tuple(codes))
            if self.broken in codes:
                raise ProviderError("x")
            return {code: quote(code, self.price) for code in codes}

    source, now = Batches(), [0.0]
    overview = service(source, now)

    async def prices() -> list[float | None]:
        result = await overview.overview()
        return [i.quote and i.quote.price for g in result.groups for i in g.items if i.has_chart]

    source.broken = "^GSPC"
    assert await prices() == [None] * 20 + [100.0] * (len(CODES) - 20)  # 앞서 받은 값이 없다

    source.broken = None
    assert await prices() == [100.0] * len(CODES)  # 캐시하지 않아 바로 다시 받는다

    now[0], source.broken, source.price = 60.0, "^GSPC", 200.0
    assert await prices() == [100.0] * 20 + [200.0] * (len(CODES) - 20)
    # 번갈아 실패해도 더 옛 값으로 돌아가지 않는다
    source.broken, source.price = "ETH-USD", 300.0
    assert await prices() == [300.0] * 20 + [200.0] * (len(CODES) - 20)
    source.broken, source.price = "^GSPC", 400.0
    assert await prices() == [300.0] * 20 + [400.0] * (len(CODES) - 20)


class SlowQuotes(FakeQuotes):
    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        await asyncio.sleep(0.01)
        return await super().quotes(codes)


async def test_concurrent_requests_share_one_refresh() -> None:
    source = SlowQuotes(quote("^GSPC"))
    overview = service(source)

    results = await asyncio.gather(*(overview.overview() for _ in range(20)))

    assert len(source.calls) == REFRESH
    assert all(r == results[0] for r in results)


async def test_failed_refresh_is_shared_then_retried() -> None:
    source = SlowQuotes(error=ProviderError("x"))
    overview = service(source)

    failed = await asyncio.gather(*(overview.overview() for _ in range(5)), return_exceptions=True)
    assert [type(r) for r in failed] == [ProviderError] * 5
    assert len(source.calls) == REFRESH

    source.error, source.result = None, {"^GSPC": quote("^GSPC")}
    assert (await overview.overview()).groups[0].items[0].quote


async def test_cancelled_request_does_not_stop_others() -> None:
    source = SlowQuotes(quote("^GSPC"))
    overview = service(source)
    first, second = (asyncio.create_task(overview.overview()) for _ in range(2))
    await asyncio.sleep(0)

    first.cancel()

    assert (await second).source == "fake"
    assert len(source.calls) == REFRESH


async def treasury(overview: OverviewService) -> dict[str, OverviewQuote | None]:
    result = await overview.overview()
    return {i.code: i.quote for g in result.groups for i in g.items if not i.has_chart}


async def test_treasury_yields_and_spread() -> None:
    items = await treasury(service(FakeQuotes(quote("^GSPC"))))

    day = date(2026, 12, 24)
    assert items == {
        "US2Y": OverviewQuote(price=4.85, change=-0.01, change_rate=None, at=day),
        "US20Y": OverviewQuote(price=5.46, change=0.01, change_rate=None, at=day),
        "US10Y-US2Y": OverviewQuote(price=0.19, change=0.02, change_rate=None, at=day),
        "US10Y-US3M": OverviewQuote(price=-0.06, change=0.03, change_rate=None, at=day),  # 역전
    }


async def test_only_yields_explain_inversion() -> None:
    groups = (await service(FakeQuotes(quote("^GSPC"))).overview()).groups

    assert [g.name for g in groups if g.note] == ["미 국채 금리"]
    note = next(g.note for g in groups if g.note)
    assert "역전" in note
    assert "매매 신호가 아닙니다" in note


async def test_blank_maturity_hides_only_what_uses_it() -> None:
    yields = FakeYields()
    today, before = yields.result
    yields.result = (
        YieldCurve(day=today.day, rates={2: 4.85, 20: 5.46}),
        YieldCurve(day=before.day, rates={2: 4.86, 10: 5.03}),
    )
    items = await treasury(service(FakeQuotes(quote("^GSPC")), yields=yields))

    assert items == {
        "US2Y": OverviewQuote(price=4.85, change=-0.01, change_rate=None, at=today.day),
        "US20Y": OverviewQuote(price=5.46, change=None, change_rate=None, at=today.day),
        "US10Y-US2Y": None,
        "US10Y-US3M": None,
    }


async def test_treasury_is_called_hourly_and_keeps_last_values_on_failure() -> None:
    yields, now = FakeYields(), [0.0]
    overview = service(FakeQuotes(quote("^GSPC")), now, yields)

    async def at(seconds: float) -> tuple[int, bool]:
        now[0] = seconds
        return yields.calls, all((await treasury(overview)).values())

    await at(0)
    assert await at(3599) == (1, True)
    yields.error = ProviderError("x")
    assert await at(3660) == (1, True)  # 부르지만 실패한다. 마지막 값을 둔다
    assert await at(3720) == (2, True)  # 5분 동안은 다시 부르지 않는다
    assert yields.calls == 2
    await at(3961)
    assert yields.calls == 3


async def test_slow_treasury_does_not_hold_the_overview(monkeypatch: pytest.MonkeyPatch) -> None:
    class Stuck(FakeYields):
        async def latest(self) -> tuple[YieldCurve, YieldCurve]:
            await asyncio.sleep(60)
            return self.result

    monkeypatch.setattr(overview_module, "YIELD_TIMEOUT_SECONDS", 0.01)
    overview = service(FakeQuotes(quote("^GSPC")), yields=Stuck())

    assert set((await treasury(overview)).values()) == {None}
    assert (await overview.overview()).groups[0].items[0].quote


def test_codes_match_plan() -> None:
    """phase6-market-overview.md "항목\""""
    assert CODES == (
        "^GSPC", "^IXIC", "^NDX", "^DJI", "^RUT", "^SOX", "^VIX", "NQ=F", "ES=F",
        "^KS11", "^KQ11", "^N225", "^HSI", "000001.SS", "^STOXX50E",
        "KRW=X", "JPYKRW=X", "EURKRW=X", "JPY=X", "EURUSD=X", "DX-Y.NYB",
        "^TNX", "^TYX", "CL=F", "BZ=F", "NG=F", "GC=F", "SI=F", "HG=F",
        "BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD",
    )  # fmt: skip


async def test_yield_fetch_is_not_repeated_while_quotes_fail() -> None:
    class Slow(FakeYields):
        async def latest(self) -> tuple[YieldCurve, YieldCurve]:
            result = await super().latest()
            await asyncio.sleep(0.01)
            return result

    yields = Slow()
    overview = service(FakeQuotes(error=ProviderError("x")), yields=yields)
    for _ in range(3):
        with pytest.raises(ProviderError):
            await overview.overview()
    assert yields.calls == 1


@pytest.mark.parametrize(
    ("code", "price", "before"),
    [
        ("005930.KS", 178_700, 183_700),
        ("005930.KS", 178_200, 170_200),
        ("000660.KS", 499_500, 460_000),
        ("069500.KS", 100_005, 100_000),  # ETF 의 호가는 5원이다
        ("069500.KS", 1_999, 2_005),
        ("035720.KQ", 1_704, 1_678),
    ],
)
def test_krx_change_is_exact(code: str, price: float, before: float) -> None:
    rate = round((price / before - 1) * 100, 3) / 100  # 야후가 주는 자릿수
    assert to_overview_quote(quote(code, price, rate)).change == price - before


def test_change_keeps_digits_elsewhere() -> None:
    """싼 코인의 등락이 0 이 되거나 비싼 주식의 센트가 사라지지 않는다"""
    assert to_overview_quote(quote("SHIB-USD", 3.0e-6, 0.01)).change == pytest.approx(2.9703e-8)
    assert to_overview_quote(quote("NVR", 4612.76, -0.00434)).change == pytest.approx(
        -20.107, abs=1e-3
    )
    assert to_overview_quote(quote("X", 0.0, 0.01)).change == 0
