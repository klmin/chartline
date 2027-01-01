"""관심종목의 상태 표: 여러 종목의 RSI, 이동평균과 52주 최고가까지의 거리.

차트와 같은 일봉을 쓴다. 여러 종목을 한 번에 주는 spark 는 국내 종목의 거래일이 종목마다 빠져 온다(ADR 0039)."""

import asyncio
import time
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

from pydantic import BaseModel, Field

from app.analysis.periods import months_before
from app.analysis.standing import standing
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError, CandleSource
from app.market.schemas import Candle
from app.services.batches import Batches, Found
from app.services.chart.chart import to_year_range
from app.services.latest import Pause

FETCH_MONTHS = 24  # 52주와, RSI 의 앞부분이 안정될 만큼
HALTED = timedelta(days=14)  # 이만큼 거래가 없었으면 "지금"을 말할 수 없다. 가장 긴 연휴보다 길다
MAX_FAILURES = 3  # 1분 안에 이만큼 실패하면 제공처 장애로 보고 1분 동안 부르지 않는다
PAUSE_SECONDS = 60.0


class Standing(BaseModel):
    """거리는 0.1 = 10% 위. 봉이 모자라면 null"""

    as_of: date = Field(description="계산에 쓴 마지막 봉의 날. 장중이면 지금까지의 값이다")
    rsi: float | None = Field(description="RSI(14)")
    from_ma20: float | None
    from_ma60: float | None
    from_high: float | None = Field(
        description="52주 최고가까지. 상장한 지 1년이 안 되면 상장한 뒤의 최고가"
    )


class SymbolStanding(BaseModel):
    code: str
    standing: Standing | None = Field(description="모르거나 오래 거래가 없으면 null")
    failed: bool = Field(description="새로 받지 못했다. standing 은 마지막으로 받은 값이다")


class Standings(BaseModel):
    source: str
    items: list[SymbolStanding]


def is_halted(candles: Sequence[Candle], today: date) -> bool:
    """멈춘 종목은 같은 가격에 거래량이 0 인 봉이 날마다 이어진다. 환율과 일부 지수는 거래량이 늘 0 이라 가격도 본다"""
    moved = [c.t for before, c in pairwise(candles) if c.v or c.c != before.c]
    last = moved[-1] if moved else candles[0].t
    return today - last > HALTED


class StandingService:
    def __init__(
        self,
        source: CandleSource,
        cache: TtlCache[str, Found[Standing]],
        *,
        concurrency: int,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._source = source
        self._now = now
        self._clock = clock
        self._batches = Batches("상태 표", self._load, max_codes=1, cache=cache)
        # 제공처의 스레드 풀에서 기다리는 시간은 시한에 든다. 차례가 온 것만 넘긴다
        self._slots = asyncio.Semaphore(concurrency)
        self._failures: list[float] = []  # 최근에 실패한 때
        self._pause = Pause()

    async def standings(self, codes: Sequence[str]) -> Standings:
        """codes 는 중복 없는 대문자 코드"""
        found = await self._batches.get(codes)
        return Standings(
            source=self._source.name,
            items=[
                SymbolStanding(code=code, standing=item.value, failed=item.failed)
                for code, item in found.items()
            ],
        )

    async def _load(self, codes: Sequence[str]) -> dict[str, Standing]:
        (code,) = codes
        async with self._slots:
            if self._pause.error and self._pause.active(self._clock()):
                raise self._pause.error
            item = await self._standing(code)
        return {code: item} if item else {}

    async def _standing(self, code: str) -> Standing | None:
        today = exchange_today(code, self._now())
        start = months_before(today, FETCH_MONTHS)
        try:
            daily = await self._source.daily(code, start, today)
        except CandlesNotFoundError:
            return None
        except ProviderError as error:
            self._count(error)
            raise
        if not daily.candles:  # 없는 종목일 수도 있어 장애로 세지는 않는다
            raise ProviderError(f"{code} 의 봉이 비어 있다")
        if is_halted(daily.candles, today):
            return None
        found, year = standing([c.c for c in daily.candles]), to_year_range(daily, start)
        return Standing(
            as_of=daily.candles[-1].t,
            rsi=found.rsi,
            from_ma20=found.from_ma20,
            from_ma60=found.from_ma60,
            from_high=year.from_high if year else None,
        )

    def _count(self, error: ProviderError) -> None:
        """성공이 섞여도 센다. 시한까지 기다리는 실패가 이어지면 다른 요청도 그만큼 기다린다"""
        now = self._clock()
        self._failures = [at for at in self._failures if now - at < PAUSE_SECONDS] + [now]
        if len(self._failures) >= MAX_FAILURES:
            self._pause.start(now + PAUSE_SECONDS, error)
