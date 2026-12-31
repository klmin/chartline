"""S&P 500 의 시장 폭을 하루 한 번 계산해 둔다(ADR 0039)."""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from itertools import batched

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.breadth import breadth, last_two_days
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import ConstituentSource, DailyClosesSource

log = logging.getLogger(__name__)

CONCURRENCY = 2
PAUSE_SECONDS = 1.0  # 묶음 사이에 쉰다
# 배포하면 새 앱과 옛 앱이 잠깐 함께 뜬다. 옛 앱이 내려간 뒤에 받고, 켜지다 죽기를 되풀이해도 부르지 않는다
START_DELAY_SECONDS = 180.0
RETRY_SECONDS = 3600.0  # 실패했을 때
HOLIDAY_RETRY_SECONDS = 6 * 3600.0  # 받았는데 새 거래일이 없을 때(휴장일이거나 제공처가 늦다)
MAX_MISSING = 25  # 약 5%. 이보다 많이 빠지면 값을 내지 않는다
SP500 = "^GSPC"


class Share(BaseModel):
    """total 은 계산할 수 있던 종목 수. 상장한 지 얼마 안 된 종목은 빠진다"""

    model_config = ConfigDict(from_attributes=True)

    count: int
    total: int


class Breadth(BaseModel):
    """매매 신호가 아닌 참고값이다. 분할만 반영하고 배당은 반영하지 않은 종가로 계산한다"""

    model_config = ConfigDict(from_attributes=True)

    source: str
    as_of: date = Field(description="계산에 쓴 마지막 거래일(확정된 봉만 쓴다)")
    counted: int
    missing: int = Field(description="시세를 받지 못해 뺀 종목 수")
    advancing: int
    declining: int
    above_20: Share
    above_50: Share
    above_200: Share
    new_high: Share = Field(description="종가가 앞선 52주의 어느 종가보다 높은 종목")
    new_low: Share
    overbought: Share = Field(description="RSI(14) 70 이상")
    oversold: Share = Field(description="RSI(14) 30 이하")


class BreadthReport(BaseModel):
    """breadth 가 null 이면 아직 계산하지 못했다. failed 면 마지막 시도가 실패했고 breadth 는 전에 계산한 값이다"""

    breadth: Breadth | None
    failed: bool


def last_weekday(before: date) -> date:
    day = before - timedelta(days=1)
    return day - timedelta(days=max(0, day.weekday() - 4))


class BreadthService:
    """요청은 기다리지 않고 지금 있는 값을 받는다. 낡았으면 그때 뒤에서 새로 받는다. 보는 사람이 없으면 부르지 않는다"""

    def __init__(
        self,
        source: DailyClosesSource,
        constituents: ConstituentSource,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clock: Callable[[], float] = time.monotonic,
        start_delay: float = START_DELAY_SECONDS,
        pause: float = PAUSE_SECONDS,
    ) -> None:
        self._source = source
        self._constituents = constituents
        self._now = now
        self._clock = clock
        self._starts_at = clock() + start_delay
        self._pause = pause
        self._codes: list[str] = []
        self._last: Breadth | None = None
        self._failed = False
        self._tried: tuple[date, float] | None = None  # 받으려던 거래일, 다시 받아도 되는 때
        self._task: asyncio.Task[None] | None = None

    def report(self) -> BreadthReport:
        if self._due() and (self._task is None or self._task.done()):
            self._task = asyncio.create_task(self._refresh(), name="breadth-refresh")
        return BreadthReport(breadth=self._last, failed=self._failed)

    async def wait_idle(self) -> None:
        """진행 중인 계산이 끝날 때까지 기다린다(테스트용)"""
        if self._task is not None:
            await asyncio.shield(self._task)

    async def aclose(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _today(self) -> date:
        return exchange_today(SP500, self._now())

    def _due(self) -> bool:
        target = last_weekday(self._today())
        if self._last is not None and self._last.as_of >= target:
            return False
        return self._tried is None or self._tried[0] != target or self._clock() >= self._tried[1]

    async def _refresh(self) -> None:
        await asyncio.sleep(max(0.0, self._starts_at - self._clock()))
        today = self._today()
        try:
            self._last = await self._compute(today)
            self._failed, wait = False, HOLIDAY_RETRY_SECONDS
        except Exception as error:  # 뒤에서 도는 작업이라 여기서 남기지 않으면 아무도 모른다
            detail = error if isinstance(error, ProviderError) else type(error).__name__
            log.warning("시장 폭을 계산하지 못했다: %s", detail)
            self._failed, wait = True, RETRY_SECONDS
        self._tried = (last_weekday(today), self._clock() + wait)

    async def _compute(self, today: date) -> Breadth:
        codes = await self._load_codes()
        histories = await self._load_closes(codes)
        days = last_two_days(histories.values(), before=today)
        if days is None:
            raise ProviderError("거래일을 알 수 없다")
        result = breadth(histories.values(), *days)
        missing = len(codes) - result.counted
        if missing > MAX_MISSING:
            raise ProviderError(f"빠진 종목이 많다({missing}/{len(codes)})")
        return Breadth.model_validate(
            {**vars(result), "source": self._source.name, "as_of": days[0], "missing": missing}
        )

    async def _load_codes(self) -> list[str]:
        """목록은 계산할 때마다 새로 받는다. 받지 못하면 앞서 받은 목록을 쓴다"""
        try:
            self._codes = await self._constituents.codes()
        except ProviderError as error:
            if not self._codes:
                raise
            log.warning("S&P 500 목록을 새로 받지 못했다: %s", error)
        return self._codes

    async def _load_closes(self, codes: list[str]) -> dict[str, dict[date, float]]:
        received: dict[str, dict[date, float]] = {}
        lost = 0
        batches = batched(codes, self._source.max_codes, strict=False)

        async def work() -> None:
            nonlocal lost
            for batch in batches:  # 두 일꾼이 남은 묶음을 나눠 가진다
                if lost > MAX_MISSING:  # 이미 값을 낼 수 없다. 막힌 제공처를 더 부르지 않는다
                    return
                try:
                    closes = await self._source.daily_closes(batch)
                except ProviderError:
                    closes = {}
                received.update(closes)
                lost += sum(not closes.get(code) for code in batch)
                await asyncio.sleep(self._pause)

        await asyncio.gather(*(work() for _ in range(CONCURRENCY)))
        return received
