import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.cache import TtlCache
from app.market.fomc import MEETINGS, Meeting
from app.market.http import ProviderError
from app.market.schemas import PolicyRate, PressRelease, Quote
from app.services import rates
from app.services.rates import FedRatesService, OutlookUnavailable, contracts_for, outlook

NOW = datetime(2026, 12, 31, 16, 30, tzinfo=UTC)
RATE = PolicyRate(day=date(2026, 12, 30), low=4.0, high=4.25, effective=4.14)


def quotes(prices: dict[str, float], at: datetime = NOW) -> dict[str, Quote]:
    return {
        f"ZQ{code}.CBT": Quote(code=f"ZQ{code}.CBT", price=price, change_rate=0, at=at)
        for code, price in prices.items()
    }


JANUARY = quotes({"F27": 95.835, "G27": 95.64})


def meeting(year: int, month: int, day: int) -> Meeting:
    return next(m for m in MEETINGS if m.end == date(year, month, day))


def shares(result: rates.RateOutlook) -> dict[int, float]:
    return {outcome.change_bp: outcome.probability for outcome in result.outcomes}


def test_outlook_from_real_prices() -> None:
    result = outlook(NOW, RATE, JANUARY)
    assert (result.before, result.after) == (4.136, 4.36)
    assert shares(result) == {0: 0.1, 25: 0.9}
    assert result.contracts == ["ZQF27.CBT", "ZQG27.CBT"]


@pytest.mark.parametrize(
    ("end", "codes"),
    [
        ((2027, 1, 27), ["F27", "G27"]),
        ((2027, 3, 17), ["H27"]),  # 4월에도 회의가 있다. 2월에 없어 회의 전 금리를 안다
        ((2027, 4, 28), ["J27", "K27"]),
        ((2027, 6, 9), ["M27"]),
        ((2027, 7, 28), ["N27", "Q27"]),
        ((2027, 9, 15), ["U27", "V27"]),  # 10월 회의는 금리를 정하지 않는다
        ((2027, 11, 17), ["X27", "Z27"]),
    ],
)
def test_contracts_depend_on_neighboring_meetings(
    end: tuple[int, int, int], codes: list[str]
) -> None:
    assert contracts_for(meeting(*end), MEETINGS) == [f"ZQ{code}.CBT" for code in codes]


def test_december_meeting_uses_next_years_contract() -> None:
    december, march = Meeting(date(2027, 12, 14), date(2027, 12, 15)), MEETINGS[2]
    later = Meeting(march.start.replace(year=2028), march.end.replace(year=2028))
    assert contracts_for(december, [december, later]) == ["ZQZ27.CBT", "ZQF28.CBT"]


def test_last_meeting_in_table_is_not_solved_without_knowing_the_next_month() -> None:
    with pytest.raises(OutlookUnavailable, match="앞뒤 달"):
        contracts_for(MEETINGS[-1], MEETINGS)


def test_meetings_in_three_months_in_a_row_cannot_be_solved() -> None:
    months = [Meeting(date(2027, m, 15), date(2027, m, 16)) for m in (3, 4, 5)]
    with pytest.raises(OutlookUnavailable, match="앞뒤 달"):
        contracts_for(months[1], months)


def test_early_meeting_is_not_solved_from_after() -> None:
    """2일에 끝나면 회의 전이 이틀뿐이라 월평균의 오차가 15배로 불어난다. 앞 달을 안다면 그쪽으로 푼다"""
    early = Meeting(date(2027, 6, 1), date(2027, 6, 2))
    after = Meeting(date(2027, 8, 17), date(2027, 8, 18))
    april = Meeting(date(2027, 4, 27), date(2027, 4, 28))
    may = Meeting(date(2027, 5, 11), date(2027, 5, 12))
    assert contracts_for(early, [april, early, after]) == ["ZQM27.CBT"]
    with pytest.raises(OutlookUnavailable):
        contracts_for(early, [may, early, after])


def test_march_meeting_uses_effective_rate_as_before() -> None:
    now = datetime(2027, 3, 10, 15, tzinfo=UTC)
    rate = PolicyRate(day=date(2027, 3, 9), low=4.25, high=4.5, effective=4.36)
    # 3월 평균이 (4.36*17 + 4.61*14) / 31 이면 25bp 인상이 확실하다
    price = 100 - (4.36 * 17 + 4.61 * 14) / 31
    result = outlook(now, rate, quotes({"H27": price}, now))
    assert (result.before, result.after) == (4.36, 4.61)
    assert shares(result) == {25: 1.0}


def test_cut_is_negative() -> None:
    average = (4.14 * 27 + 3.79 * 4) / 31
    result = outlook(NOW, RATE, quotes({"F27": 100 - average, "G27": 100 - 3.79}))
    assert shares(result) == {-50: 0.4, -25: 0.6}


def test_next_meeting_moves_when_the_decision_is_announced() -> None:
    """1월 27일 오후 2시(뉴욕) = 19시(UTC). 그 뒤에는 새 금리가 실효금리에 나올 때까지 계산하지 않는다"""
    before = datetime(2027, 1, 27, 18, 59, tzinfo=UTC)
    old = RATE.model_copy(update={"day": date(2027, 1, 27)})
    assert outlook(before, old, quotes({"F27": 95.835, "G27": 95.64}, before)).contracts[0] == (
        "ZQF27.CBT"
    )
    after = before + timedelta(minutes=1)
    march = quotes({"H27": 95.6}, after)
    with pytest.raises(OutlookUnavailable, match="지난 회의"):
        outlook(after, old, march)
    new = PolicyRate(day=date(2027, 1, 28), low=4.25, high=4.5, effective=4.39)
    assert outlook(after, new, march).contracts == ["ZQH27.CBT"]


def test_non_deciding_meeting_is_skipped() -> None:
    now = datetime(2027, 10, 20, 15, tzinfo=UTC)
    rate = RATE.model_copy(update={"day": date(2027, 10, 19)})
    flat = quotes({"X27": 95.86, "Z27": 95.86}, now)
    result = outlook(now, rate, flat)
    assert (result.contracts, shares(result)) == (["ZQX27.CBT", "ZQZ27.CBT"], {0: 1.0})


@pytest.mark.parametrize(
    ("rate", "prices", "reason"),
    [
        (None, JANUARY, "실효금리를 받지"),
        (RATE, None, "선물 시세를 받지"),
        (RATE, quotes({"F27": 95.835}), "선물 시세를 받지"),
        (
            RATE,
            JANUARY | quotes({"G27": 95.64}, NOW - timedelta(hours=7)),
            "시각이 서로",
        ),
        (RATE, quotes({"F27": 95.835, "G27": 95.64}, NOW - timedelta(days=5)), "오래됐거나"),
        (RATE, quotes({"F27": 95.7, "G27": 95.64}), "맞지 않습니다"),  # 회의 전이 4.29%
        (RATE, quotes({"F27": 0, "G27": 95.64}), "맞지 않습니다"),
        (RATE.model_copy(update={"day": date(2026, 12, 9)}), JANUARY, "지난 회의"),
    ],
)
def test_no_value_when_unreliable(
    rate: PolicyRate | None, prices: dict[str, Quote] | None, reason: str
) -> None:
    with pytest.raises(OutlookUnavailable, match=reason):
        outlook(NOW, rate, prices)


def test_no_value_when_move_is_absurd() -> None:
    now = datetime(2027, 3, 10, 15, tzinfo=UTC)
    rate = RATE.model_copy(update={"day": date(2027, 3, 9)})
    with pytest.raises(OutlookUnavailable, match="맞지 않습니다"):
        outlook(now, rate, quotes({"H27": 0}, now))


def test_no_value_after_table_ends() -> None:
    with pytest.raises(OutlookUnavailable, match="일정을 모릅니다"):
        outlook(datetime(2028, 2, 1, tzinfo=UTC), RATE, JANUARY)


class Provider:
    """네 제공처를 한꺼번에 흉내 낸다. errors 에 든 것은 실패한다"""

    name = "fake"
    max_codes = 20

    def __init__(self) -> None:
        self.errors: dict[str, Exception] = {}
        self.calls: list[str] = []
        self.news = [
            PressRelease(title=f"Statement {n}", url="https://www.federalreserve.gov/", at=NOW)
            for n in range(5)
        ]

    def _called(self, what: str) -> None:
        self.calls.append(what)
        if what in self.errors:
            raise self.errors[what]

    async def latest(self) -> PolicyRate:
        self._called("rate")
        return RATE

    async def dates(self) -> dict[str, list[datetime]]:
        self._called("dates")
        later, past = NOW + timedelta(days=30), NOW - timedelta(days=1)
        return {"GDP": [later + timedelta(days=30), past, later], "PCE": [past]}

    async def releases(self) -> list[PressRelease]:
        self._called("news")
        return self.news

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]:
        self._called("quotes")
        assert codes == ["ZQF27.CBT", "ZQG27.CBT"]
        return JANUARY


class Named:
    """제공처마다 이름이 달라야 캐시가 섞이지 않는다"""

    def __init__(self, provider: Provider, name: str) -> None:
        self._provider = provider
        self.name = name

    def __getattr__(self, attribute: str) -> object:
        return getattr(self._provider, attribute)


def service(
    provider: Provider, *, futures: bool = True, clock: list[float] | None = None
) -> FedRatesService:
    seconds = clock or [0.0]
    rate, dates, news = (Named(provider, name) for name in ("rate", "dates", "news"))
    return FedRatesService(
        rate,
        dates,
        news,
        provider if futures else None,
        TtlCache(ttl_seconds=3600, clock=lambda: seconds[0]),
        now=lambda: NOW,
    )


async def test_current() -> None:
    provider = Provider()
    rates_service = service(provider)
    result = await rates_service.current()

    assert result.rate == RATE
    assert result.meetings[0].end == date(2027, 1, 27)  # 끝난 12월 회의는 뺀다
    assert result.outlook is not None
    assert result.outlook_missing is None
    assert [(r.name, r.at) for r in result.releases] == [
        ("고용", datetime(2027, 1, 8, 13, 30, tzinfo=UTC)),
        ("CPI(소비자물가)", datetime(2027, 1, 13, 13, 30, tzinfo=UTC)),
        ("PPI(생산자물가)", datetime(2027, 1, 14, 13, 30, tzinfo=UTC)),
        ("GDP", NOW + timedelta(days=30)),
    ]
    assert not result.bea_dates_missing
    assert result.news is not None
    assert len(result.news) == 3
    assert result.schedule_changed_on is None

    await asyncio.gather(rates_service.current(), rates_service.current())
    assert sorted(provider.calls) == ["dates", "news", "quotes", "rate"]


@pytest.mark.parametrize(
    ("failing", "field"),
    [("rate", "rate"), ("news", "news"), ("quotes", "outlook")],
)
async def test_one_failure_leaves_the_rest(failing: str, field: str) -> None:
    provider = Provider()
    provider.errors[failing] = ProviderError("secret")
    result = (await service(provider).current()).model_dump()

    empty = {name for name in ("rate", "news", "outlook") if result[name] is None}
    # 실효금리가 없으면 확률도 견줄 수 없다
    assert empty == ({"rate", "outlook"} if failing == "rate" else {field})
    assert "secret" not in str(result)


async def test_without_bea_dates_the_other_releases_stay() -> None:
    provider = Provider()
    provider.errors["dates"] = ProviderError("down")
    result = await service(provider).current()
    assert result.bea_dates_missing
    assert [r.name for r in result.releases] == ["고용", "CPI(소비자물가)", "PPI(생산자물가)"]


async def test_failure_keeps_last_value_and_waits_before_retrying() -> None:
    provider, clock = Provider(), [0.0]
    rates_service = service(provider, clock=clock)
    await rates_service.current()
    provider.errors["rate"] = ProviderError("down")
    for seconds, calls in ((3601, 2), (3800, 2), (3902, 3)):
        clock[0] = seconds
        assert (await rates_service.current()).rate == RATE
        assert provider.calls.count("rate") == calls


async def test_slow_provider_does_not_hold_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rates, "TIMEOUT_SECONDS", 0.01)
    provider = Provider()

    async def hang() -> PolicyRate:
        await asyncio.sleep(10)
        return RATE

    provider.latest = hang
    result = await asyncio.wait_for(service(provider).current(), 1)
    assert result.rate is None
    assert result.news is not None


async def test_outlook_can_be_turned_off() -> None:
    provider = Provider()
    result = await service(provider, futures=False).current()
    assert (result.outlook, result.outlook_missing) == (None, None)
    assert result.rate is not None
    assert "quotes" not in provider.calls


@pytest.mark.parametrize(
    ("title", "day", "changed"),
    [
        ("Federal Reserve announces revised tentative schedule of FOMC meetings", 10, True),
        ("Federal Reserve announces revised tentative schedule of FOMC meetings", -30, False),
        ("Minutes of the Board's discount rate meetings", 10, False),
    ],
)
async def test_new_fed_schedule_is_reported(title: str, day: int, changed: bool) -> None:
    provider = Provider()
    at = NOW + timedelta(days=day)
    provider.news = [PressRelease(title=title, url="https://www.federalreserve.gov/", at=at)]
    result = await service(provider).current()
    assert result.schedule_changed_on == (at.date() if changed else None)
