import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from app.market.http import ProviderError
from app.market.schemas import PolicyRate
from app.services.economy import economy
from app.services.economy.economy import (
    CORE_CPI,
    CORE_PCE,
    CPI,
    PCE,
    EconomicCalendar,
    EconomyService,
    Group,
    Indicator,
    last_decision,
    refresh_after,
)

NOW = datetime(2026, 12, 31, 16, 30, tzinfo=UTC)
SEPTEMBER, OCTOBER, NOVEMBER = (date(2026, month, 1) for month in (9, 10, 11))
LAST_NOVEMBER = date(2025, 11, 1)  # 2025년 10월은 정부 셧다운으로 비어 있다

SERIES: dict[Group, dict[str, dict[date, float]]] = {
    "labor": {
        CPI: {LAST_NOVEMBER: 324.122, OCTOBER: 337.511, NOVEMBER: 336.04},
        CORE_CPI: {LAST_NOVEMBER: 330.425, OCTOBER: 339.921, NOVEMBER: 339.968},
        "WPUFD4": {LAST_NOVEMBER: 100, OCTOBER: 105.9, NOVEMBER: 105.7},
        "CES0000000001": {SEPTEMBER: 159071, OCTOBER: 159215, NOVEMBER: 159209},
        "LNS14000000": {OCTOBER: 4.1, NOVEMBER: 4.0},
    },
    "pce": {
        PCE: {
            date(2025, 10, 1): 127.79,
            LAST_NOVEMBER: 128.045,
            SEPTEMBER: 132.327,
            OCTOBER: 132.773,
            NOVEMBER: 132.847,
        },
        CORE_PCE: {LAST_NOVEMBER: 127.363, OCTOBER: 131.387, NOVEMBER: 131.71},
    },
    "gdp": {"A191RL": {date(2026, 4, 1): 2.2, date(2026, 7, 1): 4.3}},
}


def rate(day: date, high: float) -> PolicyRate:
    return PolicyRate(day=day, low=high - 0.25, high=high, effective=high - 0.11)


RATES = [
    rate(date(2026, 12, 8), 4.0),
    rate(date(2026, 12, 9), 4.0),  # 회의가 끝난 날은 옛 범위다
    rate(date(2026, 12, 10), 4.25),
    rate(date(2026, 12, 30), 4.25),
]


class Fake:
    """모든 제공처를 흉내 낸다. errors 에 든 것은 실패한다"""

    def __init__(self) -> None:
        self.errors: dict[str, Exception] = {}
        self.calls: list[str] = []
        self.years: set[tuple[int, int]] = set()
        self.missing_year: int | None = None  # 이 해를 물으면 요청 전체가 실패한다
        self.now = NOW
        self.seconds = 0.0

    def called(self, what: str) -> None:
        self.calls.append(what)
        if what in self.errors:
            raise self.errors[what]

    def service(self, *groups: Group) -> EconomyService:
        return EconomyService(
            {group: FakeSeries(self, group) for group in groups},
            FakeDates(self),
            FakeRates(self),
            clock=lambda: self.seconds,
            now=lambda: self.now,
        )

    def wait(self, seconds: float) -> None:
        self.seconds += seconds
        self.now += timedelta(seconds=seconds)


class FakeSeries:
    def __init__(self, fake: Fake, group: Group) -> None:
        self.name = group
        self._fake = fake
        self._group: Group = group

    async def series(
        self, codes: Sequence[str], first_year: int, last_year: int
    ) -> dict[str, dict[date, float]]:
        self._fake.called(self.name)
        self._fake.years.add((first_year, last_year))
        if last_year == self._fake.missing_year:
            raise ProviderError("값이 없는 해")
        assert set(codes) == set(SERIES[self._group])
        assert len(codes) == len(set(codes))
        return SERIES[self._group]


class FakeDates:
    name = "dates"

    def __init__(self, fake: Fake) -> None:
        self._fake = fake

    async def dates(self) -> dict[str, list[datetime]]:
        self._fake.called(self.name)
        return {"GDP": [datetime(2027, 1, 28, 13, 30, tzinfo=UTC), NOW - timedelta(days=8)]}


class FakeRates:
    name = "rates"

    def __init__(self, fake: Fake) -> None:
        self._fake = fake

    async def since(self, day: date) -> list[PolicyRate]:
        self._fake.called(self.name)
        assert day <= date(2026, 12, 8)
        return RATES


ALL: tuple[Group, ...] = ("labor", "pce", "gdp")


def named(result: EconomicCalendar) -> dict[tuple[str, str], Indicator]:
    return {(item.name, item.basis): item for item in result.indicators}


async def test_indicators() -> None:
    fake = Fake()
    result = await fake.service(*ALL).current()
    values = [
        (i.name, i.latest and i.latest.value, i.previous and i.previous.value)
        for i in result.indicators
    ]
    assert values == [
        ("CPI", 3.7, None),  # 1년 전인 2025년 10월이 비어 있다
        ("근원 CPI", 2.9, None),
        ("PPI", 5.7, None),
        ("비농업 고용", -6, 144),
        ("실업률", 4.0, 4.1),
        ("PCE 물가", 3.8, 3.9),
        ("PCE 물가", 0.1, 0.3),
        ("근원 PCE 물가", 3.4, None),
        ("근원 PCE 물가", 0.2, None),
        ("GDP 성장률", 4.3, 2.2),
    ]
    cpi, gdp = named(result)["CPI", "1년 전 대비"], result.indicators[-1]
    assert cpi.latest is not None
    assert cpi.previous is not None
    assert gdp.latest is not None
    assert gdp.previous is not None
    assert (cpi.latest.period, cpi.previous.period) == (NOVEMBER, OCTOBER)
    assert (gdp.latest.period, gdp.previous.period) == (date(2026, 7, 1), date(2026, 4, 1))
    assert cpi.received_at == NOW
    assert fake.years == {(2024, 2026)}


async def test_events_are_sorted_and_only_ahead() -> None:
    result = await Fake().service().current()
    first = [(event.name, event.at.astimezone(UTC)) for event in result.events[:5]]
    assert first == [
        ("고용", datetime(2027, 1, 8, 13, 30, tzinfo=UTC)),
        ("CPI(소비자물가)", datetime(2027, 1, 13, 13, 30, tzinfo=UTC)),
        ("PPI(생산자물가)", datetime(2027, 1, 14, 13, 30, tzinfo=UTC)),
        ("FOMC(연준 금리 결정)", datetime(2027, 1, 27, 19, 0, tzinfo=UTC)),
        ("GDP", datetime(2027, 1, 28, 13, 30, tzinfo=UTC)),
    ]
    assert all(NOW < event.at <= NOW + economy.AHEAD for event in result.events)


async def test_month_calendar_starts_on_the_first_in_korea() -> None:
    fake = Fake()  # 한국은 이미 1월 1일이다
    result = await fake.service().current()
    assert {item.country for item in result.holidays if item.day == date(2027, 1, 1)} == {
        "KR",
        "US",
    }
    assert result.releases[-1].at.year == 2027
    assert result.releases[-1].at > NOW + economy.AHEAD

    fake.now = datetime(2027, 1, 20, tzinfo=UTC)
    result = await fake.service().current()
    assert result.releases[0].name == "고용"  # 지난 1월 8일
    assert result.events[0].name == "FOMC(연준 금리 결정)"

    fake.now = datetime(2027, 1, 31, 15, tzinfo=UTC)  # 한국 2월 1일 0시
    result = await fake.service().current()
    assert result.releases[0].at.month == 2
    assert result.holidays[0].day == date(2027, 2, 8)


async def test_agency_without_key_is_left_out() -> None:
    fake = Fake()
    result = await fake.service("gdp").current()
    assert [item.name for item in result.indicators] == ["GDP 성장률"]
    assert result.decision is not None
    assert "labor" not in fake.calls


async def test_requests_do_not_grow_with_viewers() -> None:
    fake = Fake()
    service = fake.service(*ALL)
    await asyncio.gather(*(service.current() for _ in range(20)))
    assert sorted(fake.calls) == ["dates", "gdp", "labor", "pce", "rates"]
    for _ in range(24):  # 발표가 없는 하루
        fake.wait(3600)
        await service.current()
    assert max(fake.calls.count(name) for name in set(fake.calls)) <= 5


async def test_one_failure_leaves_the_rest_and_keeps_last_value() -> None:
    fake = Fake()
    fake.errors["labor"] = ProviderError("secret")
    service = fake.service(*ALL)
    result = await service.current()
    cpi = result.indicators[0]
    assert (cpi.latest, cpi.received_at, cpi.failed) == (None, None, True)
    assert result.indicators[-1].latest is not None
    assert "secret" not in result.model_dump_json()

    del fake.errors["labor"]
    fake.wait(economy.RETRY_SECONDS)
    received = named(await service.current())["CPI", "1년 전 대비"]
    assert (received.failed, received.latest and received.latest.value) == (False, 3.7)

    fake.errors["labor"] = ProviderError("down")
    fake.wait(economy.REFRESH_SECONDS)
    kept = named(await service.current())["CPI", "1년 전 대비"]
    assert (kept.failed, kept.latest, kept.received_at) == (
        True,
        received.latest,
        received.received_at,
    )


async def test_missing_bea_dates_are_reported() -> None:
    fake = Fake()
    fake.errors["dates"] = ProviderError("down")
    result = await fake.service("gdp").current()
    assert result.bea_dates_missing
    assert "GDP" not in {event.name for event in result.events}
    assert result.indicators[0].latest is not None


async def test_gdp_is_asked_right_after_the_release_even_if_dates_came_late() -> None:
    fake = Fake()
    fake.now = datetime(2027, 1, 28, 12, 0, tzinfo=UTC)  # GDP 90분 전
    fake.errors["dates"] = ProviderError("down")
    service = fake.service("gdp")
    result = await service.current()
    assert (result.bea_dates_missing, result.indicators[0].failed) == (True, False)

    del fake.errors["dates"]
    fake.wait(economy.RETRY_SECONDS)
    assert not (await service.current()).bea_dates_missing
    before = fake.calls.count("gdp")
    fake.wait(3600)  # 발표 시각
    await service.current()
    assert fake.calls.count("gdp") == before
    fake.wait(economy.AFTER_RELEASE_SECONDS)
    await service.current()
    assert fake.calls.count("gdp") == before + 1


@pytest.mark.parametrize(
    ("month", "asked"),
    [(1, {(2025, 2026)}), (2, {(2025, 2027), (2025, 2026)}), (3, {(2025, 2027)})],
)
async def test_year_without_values_does_not_fail_the_rest(
    month: int, asked: set[tuple[int, int]]
) -> None:
    fake = Fake()
    fake.now = datetime(2027, month, 2, tzinfo=UTC)
    fake.missing_year = 2027 if month < 3 else None
    result = await fake.service("labor").current()
    assert result.indicators[0].latest is not None
    assert fake.years == asked


async def test_slow_source_does_not_hold_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(economy, "TIMEOUT_SECONDS", 0.01)
    fake = Fake()

    async def hang(*_: object) -> dict[str, dict[date, float]]:
        await asyncio.sleep(10)
        return {}

    monkeypatch.setattr(FakeSeries, "series", hang)
    result = await asyncio.wait_for(fake.service("gdp").current(), 1)
    assert result.indicators[0].failed
    assert result.events


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (-600, 6 * 3600),
        (-60, 3660),  # 발표 1분 뒤에 받는다
        (0, 600),
        (119, 600),
        (120, 6 * 3600),
    ],
)
def test_refresh_follows_the_release(minutes: int, expected: float) -> None:
    release = datetime(2027, 1, 13, 13, 30, tzinfo=UTC)
    now = release + timedelta(minutes=minutes)
    later = release + timedelta(days=29)
    assert refresh_after(now, [later, release]) == expected


async def test_values_are_asked_again_right_after_the_release() -> None:
    fake = Fake()
    fake.now = datetime(2027, 1, 13, 13, 0, tzinfo=UTC)  # CPI 30분 전
    service = fake.service("labor")
    calls = []
    for minutes in (0, 30, 1, 5, 5):
        fake.wait(minutes * 60)
        await service.current()
        calls.append(fake.calls.count("labor"))
    assert calls == [1, 1, 2, 2, 3]


def test_decision_compares_ranges_around_the_meeting() -> None:
    result = last_decision(NOW, RATES)
    assert result is not None
    assert (result.decided_on, result.change_bp) == (date(2026, 12, 9), 25)
    assert (result.previous_low, result.previous_high, result.low, result.high) == (
        3.75,
        4.0,
        4.0,
        4.25,
    )


@pytest.mark.parametrize(("high", "change"), [(4.25, 0), (3.75, -50)])
def test_hold_and_cut(high: float, change: int) -> None:
    now = datetime(2027, 1, 29, tzinfo=UTC)
    rates = [*RATES, rate(date(2027, 1, 27), 4.25), rate(date(2027, 1, 28), high)]
    result = last_decision(now, rates)
    assert result is not None
    assert (result.decided_on, result.change_bp) == (date(2027, 1, 27), change)


def test_decision_not_in_data_yet_falls_back_to_the_one_before() -> None:
    announced = datetime(2027, 1, 27, 19, 1, tzinfo=UTC)
    result = last_decision(announced, [*RATES, rate(date(2027, 1, 26), 4.25)])
    assert result is not None
    assert result.decided_on == date(2026, 12, 9)
    assert last_decision(NOW, RATES[:2]) is None
