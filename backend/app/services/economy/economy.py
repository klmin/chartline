"""경제 일정 탭: 다가오는 미국 지표 발표와 금리 결정, 지표의 최근 값(ADR 0043)."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from app.analysis.economy import (
    Measure,
    Series,
    difference,
    level,
    months_before,
    percent_change,
)
from app.market import bls_schedule
from app.market.fomc import MEETINGS, Meeting
from app.market.holidays import HOLIDAYS, Country
from app.market.http import ProviderError
from app.market.port import PolicyRateHistorySource, ReleaseDateSource, SeriesSource
from app.market.schemas import PolicyRate
from app.services.economy.rates import ReleaseDate
from app.services.latest import Latest

TIMEOUT_SECONDS = 8.0
RETRY_SECONDS = 1800.0  # 실패한 요청도 하루 한도에 든다
REFRESH_SECONDS = 6 * 3600.0
# 발표 시각이 지나도 API 에는 조금 늦게 나온다. 그동안 자주 묻는다
WATCH = timedelta(hours=2)
WATCH_SECONDS = 600.0
AFTER_RELEASE_SECONDS = 60.0

AHEAD = timedelta(days=75)  # 회의가 가장 뜸한 때(11월 → 1월)에도 다음 회의가 든다
FOMC = "FOMC(연준 금리 결정)"
SEOUL = ZoneInfo("Asia/Seoul")
HOLIDAYS_UNTIL = date(max(item.day for item in HOLIDAYS).year, 12, 31)

type Agency = Literal["bls", "bea"]
type Group = Literal["labor", "pce", "gdp"]  # 한 번의 요청으로 받는 묶음
type Period = Literal["month", "quarter"]


@dataclass(frozen=True)
class Definition:
    """지표 하나. 더하려면 GROUPS 에 한 줄을 넣는다"""

    code: str  # 제공처의 시리즈 코드
    name: str
    basis: str
    meaning: str
    measure: Measure
    unit: Literal["percent", "thousand"] = "percent"


@dataclass(frozen=True)
class GroupInfo:
    agency: Agency
    period: Period
    items: tuple[Definition, ...]


YEAR, MONTH = percent_change(12), percent_change(1)
CPI, CORE_CPI = "CUUR0000SA0", "CUUR0000SA0L1E"
PCE, CORE_PCE = "DPCERG", "DPCCRG"
GROUPS: dict[Group, GroupInfo] = {
    "labor": GroupInfo(
        "bls",
        "month",
        (
            Definition(CPI, "CPI", "1년 전 대비", "소비자가 사는 물건과 서비스의 가격", YEAR),
            Definition(
                CORE_CPI,
                "근원 CPI",
                "1년 전 대비",
                "값이 크게 출렁이는 식품과 에너지를 뺀 CPI",
                YEAR,
            ),
            Definition(
                "WPUFD4", "PPI", "1년 전 대비", "기업이 물건과 서비스를 팔고 받는 가격", YEAR
            ),
            Definition(
                "CES0000000001",
                "비농업 고용",
                "한 달 전 대비",
                "농업을 뺀 일자리가 늘거나 준 수",
                difference,
                "thousand",
            ),
            Definition(
                "LNS14000000",
                "실업률",
                "그달의 값",
                "일하려는 사람 가운데 일자리를 찾고 있는 사람의 비율",
                level,
            ),
        ),
    ),
    "pce": GroupInfo(
        "bea",
        "month",
        (
            Definition(
                PCE,
                "PCE 물가",
                "1년 전 대비",
                "소비에 쓴 돈으로 잰 물가(연준의 목표는 2%)",
                YEAR,
            ),
            Definition(PCE, "PCE 물가", "한 달 전 대비", "한 달 동안 오른 정도", MONTH),
            Definition(CORE_PCE, "근원 PCE 물가", "1년 전 대비", "식품과 에너지를 뺀 PCE", YEAR),
            Definition(CORE_PCE, "근원 PCE 물가", "한 달 전 대비", "한 달 동안 오른 정도", MONTH),
        ),
    ),
    "gdp": GroupInfo(
        "bea",
        "quarter",
        (
            Definition(
                "A191RL",
                "GDP 성장률",
                "앞 분기 대비, 연율",
                "이 속도로 1년을 가면 경제가 얼마나 커지는지(물가 영향은 뺌)",
                level,
            ),
        ),
    ),
}


class Reading(BaseModel):
    period: date = Field(description="기준 달이나 분기의 첫날")
    value: float | None = Field(description="견줄 기간의 값이 없으면 null")


class Indicator(BaseModel):
    """제공처에서 한 번도 받지 못했으면 latest, previous, received_at 이 모두 null 이다"""

    name: str
    basis: str
    meaning: str
    unit: Literal["percent", "thousand"]
    period: Period
    agency: Agency
    latest: Reading | None
    previous: Reading | None = Field(description="바로 앞 달이나 분기. 뒤에 고친 값이다")
    received_at: datetime | None
    failed: bool = Field(description="마지막 시도가 실패했다. 값은 전에 받은 것이다")


class RateDecision(BaseModel):
    """목표 범위(low~high)와 change_bp 는 결정이 실효금리 자료에 나온 뒤에 안다. 0 은 동결, 양수는 인상"""

    decided_on: date = Field(description="미국 동부 날짜")
    low: float
    high: float
    previous_low: float
    previous_high: float
    change_bp: int


class MarketHoliday(BaseModel):
    day: date = Field(description="현지 날짜")
    country: Country
    name: str
    early_close: bool = Field(description="쉬지 않고 일찍 닫는다")


class EconomicCalendar(BaseModel):
    events: list[ReleaseDate] = Field(description="앞으로 75일, 가까운 순")
    releases: list[ReleaseDate] = Field(
        description="한국 날짜로 이번 달 1일부터 휴장일 표의 마지막 달까지. 지난 것도 있다"
    )
    holidays: list[MarketHoliday] = Field(
        description="한국과 미국 주식시장이 쉬는 평일. 범위는 releases 와 같다"
    )
    bea_dates_missing: bool = Field(description="GDP·PCE 발표일을 받지 못해 events 에 없다")
    bls_dates_checked_on: date
    indicators: list[Indicator] = Field(description="API 키가 없는 기관의 지표는 들어 있지 않다")
    decision: RateDecision | None


@dataclass(frozen=True)
class _Received:
    at: datetime
    series: Mapping[str, Series]


def refresh_after(now: datetime, releases: Iterable[datetime]) -> float:
    """다시 받을 때까지의 초. 하루 몇 번이면 되지만 발표 시각에는 맞춰 받는다"""
    waits = [(at - now).total_seconds() for at in releases]
    if any(-WATCH.total_seconds() < wait <= 0 for wait in waits):
        return WATCH_SECONDS
    return min([REFRESH_SECONDS, *(wait + AFTER_RELEASE_SECONDS for wait in waits if wait > 0)])


def last_decision(
    now: datetime, rates: Sequence[PolicyRate], meetings: Sequence[Meeting] = MEETINGS
) -> RateDecision | None:
    """새 목표 범위는 회의 다음 날부터다. 아직 자료에 나오지 않은 회의는 건너뛰어 그 앞의 결정을 준다"""
    for meeting in reversed(meetings):
        if not meeting.decides or meeting.ends_at > now:
            continue
        before = [rate for rate in rates if rate.day <= meeting.end]
        after = [rate for rate in rates if rate.day > meeting.end]
        if before and after:
            old, new = before[-1], after[0]
            return RateDecision(
                decided_on=meeting.end,
                low=new.low,
                high=new.high,
                previous_low=old.low,
                previous_high=old.high,
                change_bp=round((new.high - old.high) * 100),
            )
    return None


class EconomyService:
    """sources 에 없는 묶음은 지표에서 뺀다"""

    def __init__(
        self,
        sources: Mapping[Group, SeriesSource],
        releases: ReleaseDateSource,
        rates: PolicyRateHistorySource,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._now = now
        self._rates_source = rates

        def part[T](
            name: str,
            load: Callable[[], Awaitable[T]],
            dates: Callable[[], Mapping[str, list[datetime]] | None] = dict,
        ) -> Latest[T]:
            def ttl() -> float:
                if (known := dates()) is None:
                    return RETRY_SECONDS  # 발표가 지났는지 알 수 없다. 발표일을 받을 때까지 자주 묻는다
                return refresh_after(now(), (at for days in known.values() for at in days))

            return Latest(
                name,
                load,
                ttl_seconds=ttl,
                retry_seconds=RETRY_SECONDS,
                wait_seconds=TIMEOUT_SECONDS,
                clock=clock,
            )

        self._bea_dates = part(releases.name, releases.dates)
        self._decision = part(rates.name, self._load_decision)
        dates: dict[Agency, Callable[[], Mapping[str, list[datetime]] | None]] = {
            "bls": lambda: bls_schedule.RELEASES,
            "bea": lambda: self._bea_dates.value,
        }
        self._groups = {
            group: part(source.name, self._loader(group, source), dates[GROUPS[group].agency])
            for group, source in sources.items()
        }

    async def current(self) -> EconomicCalendar:
        bea_dates = await self._bea_dates.get_or_none()  # BEA 의 값을 언제 다시 받을지 여기서 안다
        decision, *_ = await asyncio.gather(
            self._decision.get_or_none(), *(part.get_or_none() for part in self._groups.values())
        )
        now = self._now()
        releases = _releases(bea_dates or {})
        first = now.astimezone(SEOUL).date().replace(day=1)
        return EconomicCalendar(
            events=[event for event in releases if now < event.at <= now + AHEAD],
            releases=[
                event
                for event in releases
                if first <= event.at.astimezone(SEOUL).date() <= HOLIDAYS_UNTIL
            ],
            holidays=[MarketHoliday(**asdict(item)) for item in HOLIDAYS if item.day >= first],
            bea_dates_missing=bea_dates is None,
            bls_dates_checked_on=bls_schedule.CHECKED_ON,
            indicators=[
                _indicator(definition, GROUPS[group], self._groups[group])
                for group in GROUPS
                if group in self._groups
                for definition in GROUPS[group].items
            ],
            decision=decision,
        )

    def _loader(self, group: Group, source: SeriesSource) -> Callable[[], Awaitable[_Received]]:
        codes = list(dict.fromkeys(item.code for item in GROUPS[group].items))

        async def load() -> _Received:
            now = self._now()
            first = (
                now.year - 2
            )  # 1월에는 지난해 11월이 최근이다. 그 앞 달의 1년 전까지 있어야 한다
            # 값이 없는 해를 함께 물으면 BLS 가 나머지 해도 주는지 문서로 알 수 없다. 1월에는 올해를 묻지 않고,
            # 1월 값이 나오는 2월에는 올해까지 물어 실패하면 지난해까지만 다시 묻는다
            last = months_before(now.date().replace(day=1), 1)
            try:
                series = await source.series(codes, first, last.year)
            except ProviderError:
                if last.month > 1:
                    raise
                series = await source.series(codes, first, last.year - 1)
            return _Received(now, series)

        return load

    async def _load_decision(self) -> RateDecision | None:
        now = self._now()
        past = [m for m in MEETINGS if m.decides and m.ends_at <= now][-2:]
        if not past:
            return None
        rates = await self._rates_source.since(past[0].start - timedelta(days=7))
        return last_decision(now, rates)


def _releases(bea_dates: Mapping[str, list[datetime]]) -> list[ReleaseDate]:
    """아는 발표와 금리 결정 모두. 지난 것도 있다"""
    dates = {
        FOMC: [m.ends_at for m in MEETINGS if m.decides],
        **bls_schedule.RELEASES,
        **bea_dates,
    }
    events = [ReleaseDate(name=name, at=at) for name, days in dates.items() for at in days]
    return sorted(events, key=lambda event: event.at)


def _indicator(definition: Definition, group: GroupInfo, part: Latest[_Received]) -> Indicator:
    latest, previous = None, None
    if part.value is not None:
        series = part.value.series[definition.code]
        last = max(series)
        before = months_before(last, 1 if group.period == "month" else 3)
        latest, previous = (
            Reading(period=at, value=definition.measure(series, at)) for at in (last, before)
        )
    return Indicator(
        name=definition.name,
        basis=definition.basis,
        meaning=definition.meaning,
        unit=definition.unit,
        period=group.period,
        agency=group.agency,
        latest=latest,
        previous=previous,
        received_at=part.value and part.value.at,
        failed=part.stale,
    )
