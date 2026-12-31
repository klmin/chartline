"""시황판의 미국 기준금리: 지금 금리, 회의 일정, 다음 회의의 어림 확률, 지표 일정, 연준 보도자료(ADR 0040)."""

import asyncio
import logging
from calendar import monthrange
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, Field

from app.analysis import fed_outlook
from app.analysis.fed_outlook import Move
from app.core.cache import TtlCache
from app.market.fomc import CHECKED_ON, MEETINGS, Meeting
from app.market.http import ProviderError
from app.market.port import PolicyRateSource, PressSource, QuoteSource, ReleaseDateSource
from app.market.schemas import PolicyRate, PressRelease, Quote

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3.0  # 한 곳이 느려도 나머지를 기다리게 하지 않는다
RETRY_SECONDS = 300.0
HOUR, TEN_MINUTES = 3600.0, 600.0
NEWS_COUNT = 3

MONTH_CODES = "FGHJKMNQUVXZ"  # 선물 월물 기호, 1월부터
QUOTE_GAP = timedelta(hours=6)  # 밤에는 가까운 월물도 몇 시간씩 거래가 없다
QUOTE_AGE = timedelta(days=4)  # 연휴를 넘긴다
RATE_GAP = 0.05  # 선물로 푼 회의 전 금리와 실효금리의 차이(%p)
MAX_MOVE_BP = 75
MAX_AMPLIFICATION = 3.0  # 선물 가격의 오차가 이보다 크게 불어나는 회의는 계산하지 않는다


class FedMeeting(BaseModel):
    start: date = Field(description="미국 동부 날짜")
    end: date
    decides: bool = Field(description="거짓이면 금리를 정하지 않는 회의다")
    ends_at: datetime = Field(description="결정을 발표하는 시각")


class RateOutcome(BaseModel):
    change_bp: int = Field(description="0 은 동결, 양수는 인상")
    probability: float = Field(description="0.05 단위로 반올림했다. 1 은 확실하다는 뜻이 아니다")


class RateOutlook(BaseModel):
    """다음 금리 결정의 어림 확률. 선물 가격으로 직접 계산한 참고값이고 CME FedWatch 가 아니다"""

    before: float = Field(description="회의 전 금리(%)")
    after: float = Field(description="선물이 가리키는 회의 뒤 평균 금리(%)")
    at: datetime = Field(description="쓴 선물 시세 가운데 가장 이른 시각")
    contracts: list[str]
    outcomes: list[RateOutcome]


class ReleaseDate(BaseModel):
    name: str
    at: datetime


class FedRates(BaseModel):
    """제공처마다 따로 받는다. 받지 못한 것은 null 이다"""

    rate: PolicyRate | None
    meetings: list[FedMeeting] = Field(description="끝나지 않은 회의, 가까운 순")
    schedule_changed_on: date | None = Field(
        description="meetings 를 확인한 뒤에 연준이 새 일정을 낸 날"
    )
    outlook: RateOutlook | None
    outlook_missing: str | None = Field(
        description="outlook 이 없는 까닭. 설정으로 껐으면 둘 다 null"
    )
    releases: list[ReleaseDate] | None = Field(description="지표마다 다음 발표 하나, 가까운 순")
    news: list[PressRelease] | None


class OutlookUnavailable(Exception):  # noqa: N818 — 오류가 아니라 값을 내지 않는 까닭이다
    """메시지를 화면에 그대로 보인다"""


class _Part[T]:
    """제공처 하나의 마지막 값. 실패하면 그 값을 두고 한동안 다시 부르지 않는다"""

    def __init__(
        self,
        name: str,
        load: Callable[[], Awaitable[T]],
        fresh: TtlCache[str, bool],
        ttl_seconds: float,
    ) -> None:
        self._name = name
        self._load = load
        self._fresh = fresh
        self._ttl = ttl_seconds
        self._last: T | None = None
        self._refreshing = asyncio.Lock()

    async def get(self) -> T | None:
        async with self._refreshing:  # 함께 온 요청은 한 번 받은 것을 나눠 쓴다
            if self._fresh.get(self._name) is None:
                ttl = self._ttl
                try:
                    async with asyncio.timeout(TIMEOUT_SECONDS):
                        self._last = await self._load()
                except (ProviderError, TimeoutError) as error:
                    log.warning("%s 에서 받지 못했다: %s", self._name, error or "timeout")
                    ttl = RETRY_SECONDS
                self._fresh.set(self._name, True, ttl_seconds=ttl)
            return self._last


def contract(month: date) -> str:
    """그달 30일 연방기금 선물의 야후 코드"""
    return f"ZQ{MONTH_CODES[month.month - 1]}{month:%y}.CBT"


def _next_decision(now: datetime, meetings: Sequence[Meeting]) -> Meeting | None:
    return next((m for m in meetings if m.decides and m.ends_at > now), None)


def _next_month(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def _previous_month(day: date) -> date:
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def _month_clear(month: date, meetings: Sequence[Meeting]) -> bool:
    """그달에 금리 결정이 없는지. 일정표 밖의 달은 알 수 없다"""
    if not meetings[0].end.replace(day=1) <= month <= meetings[-1].end:
        return False
    return all(m.end.replace(day=1) != month for m in meetings if m.decides)


def contracts_for(meeting: Meeting, meetings: Sequence[Meeting]) -> list[str]:
    """회의가 든 달, 그리고 다음 달에 결정이 없으면 다음 달의 월물까지. 풀 수 없는 회의면 까닭을 던진다"""
    day, days = meeting.end.day, monthrange(meeting.end.year, meeting.end.month)[1]
    following = _next_month(meeting.end)
    if _month_clear(following, meetings) and days / day <= MAX_AMPLIFICATION:
        return [contract(meeting.end), contract(following)]
    # 앞 달에 결정이 없으면 지금의 실효금리가 회의 전 금리다
    if (
        _month_clear(_previous_month(meeting.end), meetings)
        and days / (days - day) <= MAX_AMPLIFICATION
    ):
        return [contract(meeting.end)]
    raise OutlookUnavailable("앞뒤 달의 회의와 겹쳐 선물 가격으로 나눌 수 없습니다")


def outlook(
    now: datetime,
    rate: PolicyRate | None,
    quotes: dict[str, Quote] | None,
    meetings: Sequence[Meeting] = MEETINGS,
) -> RateOutlook:
    """믿을 수 없으면 OutlookUnavailable"""
    decisions = [m for m in meetings if m.decides]
    meeting = _next_decision(now, meetings)
    if meeting is None:
        raise OutlookUnavailable("다음 회의 일정을 모릅니다")
    if rate is None:
        raise OutlookUnavailable("견줄 실효금리를 받지 못했습니다")
    if any(rate.day <= m.end for m in decisions if m.ends_at <= now):
        raise OutlookUnavailable("지난 회의 결과가 실효금리에 나온 뒤에 계산합니다")
    codes = contracts_for(meeting, meetings)
    used = [quotes[code] for code in codes if quotes and code in quotes]
    if len(used) < len(codes):
        raise OutlookUnavailable("선물 시세를 받지 못했습니다")
    times = [quote.at for quote in used]
    if max(times) - min(times) > QUOTE_GAP or now - min(times) > QUOTE_AGE:
        raise OutlookUnavailable("선물 시세가 오래됐거나 시각이 서로 많이 다릅니다")

    day, days = meeting.end.day, monthrange(meeting.end.year, meeting.end.month)[1]
    month, *following = (fed_outlook.implied_rate(quote.price) for quote in used)
    move: Move = (
        fed_outlook.move_from_after(month, following[0], day, days)
        if following
        else fed_outlook.move_from_before(month, rate.effective, day, days)
    )
    if abs(move.before - rate.effective) > RATE_GAP or abs(move.change_bp) > MAX_MOVE_BP:
        raise OutlookUnavailable("선물 가격이 지금 금리와 맞지 않습니다")
    return RateOutlook(
        before=round(move.before, 3),
        after=round(move.after, 3),
        at=min(times),
        contracts=codes,
        outcomes=[
            RateOutcome(change_bp=change, probability=probability)
            for change, probability in fed_outlook.probabilities(move.change_bp).items()
        ],
    )


def _schedule_changed(news: list[PressRelease]) -> date | None:
    """일정표를 확인한 뒤 연준이 회의 일정을 새로 냈는지. 해마다 다음 해 일정이 나올 때도 걸린다"""
    for release in news:
        title = release.title.lower()
        if release.at.date() > CHECKED_ON and "schedule" in title and "meeting" in title:
            return release.at.date()
    return None


class FedRatesService:
    """futures 가 없으면 확률만 뺀다"""

    def __init__(
        self,
        rate: PolicyRateSource,
        releases: ReleaseDateSource,
        press: PressSource,
        futures: QuoteSource | None,
        fresh: TtlCache[str, bool],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._now = now
        self._futures = futures
        self._rate = _Part(rate.name, rate.latest, fresh, HOUR)
        self._releases = _Part(releases.name, releases.dates, fresh, HOUR)
        self._news = _Part(press.name, press.releases, fresh, TEN_MINUTES)
        self._quotes = _Part("fed-futures", self._load_quotes, fresh, TEN_MINUTES)

    async def current(self) -> FedRates:
        rate, dates, news, quotes = await asyncio.gather(
            self._rate.get(), self._releases.get(), self._news.get(), self._quotes.get()
        )
        now = self._now()
        found, missing = None, None
        if self._futures is not None:
            try:
                found = outlook(now, rate, quotes)
            except OutlookUnavailable as reason:
                missing = str(reason)
        return FedRates(
            rate=rate,
            meetings=[
                FedMeeting(start=m.start, end=m.end, decides=m.decides, ends_at=m.ends_at)
                for m in MEETINGS
                if m.ends_at > now
            ],
            schedule_changed_on=news and _schedule_changed(news),
            outlook=found,
            outlook_missing=missing,
            releases=None if dates is None else _upcoming(dates, now),
            news=news and news[:NEWS_COUNT],
        )

    async def _load_quotes(self) -> dict[str, Quote]:
        meeting = _next_decision(self._now(), MEETINGS)
        if self._futures is None or meeting is None:
            return {}
        return await self._futures.quotes(
            [contract(meeting.end), contract(_next_month(meeting.end))]
        )


def _upcoming(dates: dict[str, list[datetime]], now: datetime) -> list[ReleaseDate]:
    following = [
        ReleaseDate(name=name, at=min(later))
        for name, days in dates.items()
        if (later := [at for at in days if at > now])
    ]
    return sorted(following, key=lambda release: release.at)
