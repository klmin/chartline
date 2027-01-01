"""관심종목의 상태 표: 여러 종목의 RSI, 이동평균과 52주 최고가까지의 거리."""

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.standing import Standing, standing
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.port import DailyClosesSource
from app.services.batches import Batches, Found


class StandingOut(BaseModel):
    """거리는 0.1 = 10% 위. 봉이 모자라면 null"""

    model_config = ConfigDict(from_attributes=True)

    as_of: date = Field(description="계산에 쓴 마지막 봉의 날. 장중이면 지금까지의 값이다")
    rsi: float | None = Field(description="RSI(14)")
    from_ma20: float | None
    from_ma60: float | None
    from_high: float | None = Field(
        description="52주의 가장 높은 종가까지. 상장하거나 거래를 다시 시작한 지 1년이 안 되면 null"
    )


class SymbolStanding(BaseModel):
    code: str
    standing: StandingOut | None = Field(description="모르거나 오래 거래가 없으면 null")
    failed: bool = Field(description="새로 받지 못했다. standing 은 마지막으로 받은 값이다")


class Standings(BaseModel):
    """분할만 반영하고 배당은 반영하지 않은 종가로 계산한다"""

    source: str
    items: list[SymbolStanding]


class StandingService:
    def __init__(
        self,
        source: DailyClosesSource,
        cache: TtlCache[str, Found[Standing]],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._now = now
        self._batches = Batches("상태 표", self._load, max_codes=source.max_codes, cache=cache)

    async def standings(self, codes: Sequence[str]) -> Standings:
        """codes 는 중복 없는 대문자 코드"""
        found = await self._batches.get(codes)
        return Standings(
            source=self._source.name,
            items=[
                SymbolStanding(
                    code=code,
                    standing=item.value and StandingOut.model_validate(item.value),
                    failed=item.failed,
                )
                for code, item in found.items()
            ],
        )

    async def _load(self, codes: Sequence[str]) -> dict[str, Standing]:
        closes, now = await self._source.daily_closes(codes), self._now()
        found = {code: standing(days, exchange_today(code, now)) for code, days in closes.items()}
        return {code: item for code, item in found.items() if item}
