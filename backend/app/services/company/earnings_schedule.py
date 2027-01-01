"""여러 종목의 다음 실적 발표일. 첫 화면의 실적 일정에 쓴다(phase11-ui.md 11-25)."""

import asyncio
import logging
from collections.abc import Sequence

from pydantic import BaseModel, Field

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.services.company.earnings import EarningsService, NextEarnings

log = logging.getLogger(__name__)

# 받지 못한 종목은 이만큼 다시 부르지 않는다. 화면이 5분 뒤 다시 물을 때 앞에서 막힌 종목을 건너뛰고 나머지를 받게 더 길다
RETRY_SECONDS = 600.0
MAX_FAILURES = 3  # 잇달아 이만큼 실패하면 제공처 장애로 보고 나머지는 부르지 않는다


class ScheduledEarnings(BaseModel):
    code: str
    next: NextEarnings | None = Field(description="발표일이 없거나 받지 못했으면 null")
    failed: bool = Field(description="받지 못했다. 발표일이 없는 종목과 구별한다")


class EarningsSchedule(BaseModel):
    source: str
    items: list[ScheduledEarnings]


class EarningsScheduleService:
    """곁들이는 값이라 제공처가 실패해도 오류로 알리지 않고 그 종목만 표시한다"""

    def __init__(self, earnings: EarningsService, failed: TtlCache[str, bool], *, concurrency: int):
        self._earnings = earnings
        self._failed = failed
        # 제공처의 스레드 풀에서 기다리는 시간은 시한에 든다. 차례가 온 것만 넘긴다
        self._slots = asyncio.Semaphore(concurrency)

    async def schedule(self, codes: Sequence[str]) -> EarningsSchedule:
        """codes 는 중복 없는 대문자 코드. 응답은 요청한 순서다"""
        failures = 0  # 제공처를 불러 잇달아 실패한 수

        async def load(code: str) -> ScheduledEarnings:
            nonlocal failures
            if known := self._earnings.known(code):
                return ScheduledEarnings(code=code, next=known.next, failed=False)
            async with self._slots:
                if known := self._earnings.known(code):  # 기다리는 동안 다른 요청이 받았다
                    return ScheduledEarnings(code=code, next=known.next, failed=False)
                if failures >= MAX_FAILURES or self._failed.get(code):
                    return ScheduledEarnings(code=code, next=None, failed=True)
                try:
                    found = await self._earnings.earnings(code)
                except ProviderError as error:
                    log.warning("다음 실적 발표일을 받지 못했다: %s", error)
                    failures += 1
                    self._failed.set(code, True)
                    return ScheduledEarnings(code=code, next=None, failed=True)
                failures = 0
                return ScheduledEarnings(code=code, next=found.next, failed=False)

        items = await asyncio.gather(*map(load, codes))
        return EarningsSchedule(source=self._earnings.source, items=items)
