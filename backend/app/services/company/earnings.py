"""종목의 실적 발표일(ADR 0032). 차트에 찍는 지난 발표일과 다음 발표일이다."""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.calendar import exchange_today, is_crypto
from app.market.http import ProviderError
from app.market.port import EarningsSource
from app.market.schemas import NextEvents

log = logging.getLogger(__name__)

type Failed = Literal["failed"]
FAILED: Failed = "failed"
RETRY_SECONDS = 3600.0  # 받지 못한 다음 일정을 다시 물을 때까지
MAX_FAILURES = (
    3  # 서로 다른 종목을 잇달아 이만큼 받지 못하면 RETRY_SECONDS 동안 어느 종목도 묻지 않는다
)
EVERY = "*"  # 그동안 모든 종목을 대신하는 칸. 종목 코드에는 없는 글자다


class NextEarnings(BaseModel):
    date: date
    days_left: int = Field(description="거래소의 오늘부터 남은 날. 오늘이면 0")
    estimated: bool = Field(description="회사가 확정하지 않았거나 확정했는지 모른다")


class Earnings(BaseModel):
    """발표일이 없는 종목(ETF·지수·코인 등)은 days 가 비고 next 가 null 이다"""

    source: str
    days: list[date] = Field(description="오늘까지의 발표일. 거래소 현지 날짜, 오름차순")
    next: NextEarnings | None = Field(description="오늘이나 그 뒤의 첫 발표일")
    ex_dividend: date | None = Field(
        description="제공처가 아는 마지막 배당락일(ADR 0058). 지난 날일 수도 있다. 없거나 모르면 null"
    )
    ex_dividend_failed: bool = Field(description="배당락일을 받지 못했다")


class EarningsService:
    """발표일과 다음 일정은 주소가 달라 따로 두고, 다음 일정을 받지 못해도 발표일은 준다"""

    def __init__(
        self,
        source: EarningsSource,
        days: TtlCache[str, list[date]],
        events: TtlCache[str, NextEvents | Failed],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._days = days
        self._events = events
        self._now = now
        self._failed: set[str] = set()  # 마지막으로 성공한 뒤 다음 일정을 받지 못한 종목

    @property
    def source(self) -> str:
        return self._source.name

    async def earnings(self, code: str) -> Earnings:
        """code 는 대문자. 발표일을 받지 못하면 ProviderError(캐시하지 않는다)"""
        days = self._known_days(code)
        if days is None:
            days = await self._source.days(code)
            self._days.set(code, days)
        return self._split(code, days, self._known_events(code, days) or await self._ask(code))

    def known(self, code: str) -> Earnings | None:
        """제공처를 부르지 않고 아는 것만. 받아 두지 않았으면 None"""
        days = self._known_days(code)
        if days is None or (events := self._known_events(code, days)) is None:
            return None
        return self._split(code, days, events)

    def knows_days(self, code: str) -> bool:
        """earnings() 가 발표일을 다시 받지 않아 실패하지 않는다"""
        return self._known_days(code) is not None

    async def _ask(self, code: str) -> NextEvents | Failed:
        try:
            events = await self._source.next_events(code)
        except ProviderError as error:
            log.warning("다음 실적과 배당 일정을 받지 못했다: %s", error)
            self._failed.add(code)
            self._events.set(code, FAILED, RETRY_SECONDS)
            if len(self._failed) >= MAX_FAILURES:  # 종목이 아니라 제공처의 장애다
                self._events.set(EVERY, FAILED, RETRY_SECONDS)
                self._failed.clear()
            return FAILED
        self._failed.clear()
        self._events.set(EVERY, FAILED, 0)  # 함께 물은 종목 때문에 막혔어도 푼다
        self._events.set(code, events)
        return events

    def _split(self, code: str, days: list[date], events: NextEvents | Failed) -> Earnings:
        today = exchange_today(code, self._now())  # 캐시가 남은 동안에도 날짜는 바뀐다
        coming = next((day for day in days if day >= today), None)
        known = NextEvents() if events == FAILED else events
        return Earnings(
            source=self._source.name,
            days=[day for day in days if day <= today],
            next=coming
            and NextEarnings(
                date=coming,
                days_left=(coming - today).days,
                estimated=not is_confirmed(coming, known.confirmed),
            ),
            ex_dividend=known.ex_dividend,
            ex_dividend_failed=events == FAILED,
        )

    def _known_days(self, code: str) -> list[date] | None:
        if is_crypto(code) or "^" in code or "=" in code:  # 회사가 아니다
            return []
        return self._days.get(code)

    def _known_events(self, code: str, days: list[date]) -> NextEvents | Failed | None:
        if not days:  # 회사가 아니다
            return NextEvents()
        return self._events.get(code) or self._events.get(EVERY)


def is_confirmed(day: date, confirmed: list[date]) -> bool:
    """확정한 날짜는 UTC 로 와서 거래소의 날짜와 하루 다를 수 있다"""
    return any(abs(day - other) <= timedelta(days=1) for other in confirmed)
