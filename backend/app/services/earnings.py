"""종목의 실적 발표일(ADR 0032). 차트에 찍는 지난 발표일과 다음 발표일이다."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.calendar import exchange_today, is_crypto
from app.market.port import EarningsSource
from app.market.schemas import EarningsDates


class NextEarnings(BaseModel):
    date: date
    days_left: int = Field(description="거래소의 오늘부터 남은 날. 오늘이면 0")
    estimated: bool = Field(description="회사가 확정하지 않았거나 확정했는지 모른다")


class Earnings(BaseModel):
    """발표일이 없는 종목(ETF·지수·코인 등)은 days 가 비고 next 가 null 이다"""

    source: str
    days: list[date] = Field(description="오늘까지의 발표일. 거래소 현지 날짜, 오름차순")
    next: NextEarnings | None = Field(description="오늘이나 그 뒤의 첫 발표일")


class EarningsService:
    def __init__(
        self,
        source: EarningsSource,
        cache: TtlCache[str, EarningsDates],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._cache = cache
        self._now = now

    @property
    def source(self) -> str:
        return self._source.name

    async def earnings(self, code: str) -> Earnings:
        """code 는 대문자. 제공처 장애면 ProviderError(캐시하지 않는다)"""
        dates = self._known_dates(code)
        if dates is None:
            dates = await self._source.dates(code)
            self._cache.set(code, dates)
        return self._split(code, dates)

    def known(self, code: str) -> Earnings | None:
        """제공처를 부르지 않고 아는 것만. 받아 두지 않았으면 None"""
        dates = self._known_dates(code)
        return None if dates is None else self._split(code, dates)

    def _split(self, code: str, dates: EarningsDates) -> Earnings:
        today = exchange_today(code, self._now())  # 캐시가 남은 동안에도 날짜는 바뀐다
        coming = next((day for day in dates.days if day >= today), None)
        return Earnings(
            source=self._source.name,
            days=[day for day in dates.days if day <= today],
            next=coming
            and NextEarnings(
                date=coming,
                days_left=(coming - today).days,
                estimated=not is_confirmed(coming, dates.confirmed),
            ),
        )

    def _known_dates(self, code: str) -> EarningsDates | None:
        if is_crypto(code) or "^" in code or "=" in code:  # 회사가 아니다
            return EarningsDates()
        return self._cache.get(code)


def is_confirmed(day: date, confirmed: list[date]) -> bool:
    """확정한 날짜는 UTC 로 와서 거래소의 날짜와 하루 다를 수 있다"""
    return any(abs(day - other) <= timedelta(days=1) for other in confirmed)
