"""제공처의 마지막 값을 메모리에 두고 여러 요청이 나눠 쓴다. 새로 받지 못하면 마지막 값을 준다(ADR 0040, 0042, 0043)."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.market.http import ProviderError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Loaded[T]:
    value: T
    at: float
    ttl: float


class Pause:
    """실패한 뒤 다시 부르지 않는 동안. 한 제공처의 값 여럿이 하나를 함께 쓰면 하나가 실패할 때 모두 쉰다"""

    def __init__(self) -> None:
        self.error: ProviderError | None = None
        self._until = 0.0

    def start(self, until: float, error: ProviderError) -> None:
        self._until, self.error = until, error

    def end(self) -> None:
        self.error = None

    def active(self, now: float) -> bool:
        return self.error is not None and now < self._until


class Latest[T]:
    """보는 사람이 있을 때만 받고, 동시에 온 요청은 한 번 받은 것을 나눠 쓴다. 받지 못하면 retry_seconds 동안 다시 부르지 않는다"""

    def __init__(
        self,
        name: str,
        load: Callable[[], Awaitable[T]],
        *,
        ttl_seconds: float | Callable[[], float],  # 함수면 받을 때마다 묻는다
        retry_seconds: float = 60.0,
        wait_seconds: float = 10.0,
        pause: Pause | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._name = name
        self._load = load
        self._ttl = ttl_seconds
        self._retry = retry_seconds
        self._wait = wait_seconds
        self._clock = clock
        self._loaded: _Loaded[T] | None = None
        self._pause = pause or Pause()
        self._task: asyncio.Task[None] | None = None
        self._started = 0.0

    @property
    def value(self) -> T | None:
        return self._loaded.value if self._loaded else None

    @property
    def stale(self) -> bool:
        """get 뒤에도 참이면 새로 받지 못한 것이다"""
        return not self._fresh()

    async def get(self, max_age: float | None = None) -> tuple[T, bool]:
        """값과, 그 값이 낡았는지. max_age 를 주면 ttl 대신 쓴다. 한 번도 받지 못했으면 ProviderError"""
        if not self._fresh(max_age) and not self._pause.active(self._clock()):
            if self._task is None:
                self._started = self._clock()
                self._task = asyncio.create_task(self._refresh(), name=self._name)
            # 오래 걸리면 기다림만 끊는다. 작업은 이어져 뒤의 요청이 그 결과를 쓰고, 그때까지는 기다리지 않는다
            left = self._started + self._wait - self._clock()
            await asyncio.wait({self._task}, timeout=max(left, 0))
        if self._loaded is None:
            raise self._pause.error or ProviderError(f"{self._name}: timeout")
        return self._loaded.value, not self._fresh(max_age)

    async def get_or_none(self) -> T | None:
        """한 번도 받지 못했으면 None"""
        try:
            return (await self.get())[0]
        except ProviderError:
            return None

    def _fresh(self, max_age: float | None = None) -> bool:
        if self._loaded is None:
            return False
        age = self._loaded.ttl if max_age is None else max_age
        return self._clock() < self._loaded.at + age

    def _next_ttl(self) -> float:
        return self._ttl() if callable(self._ttl) else self._ttl

    async def _refresh(self) -> None:
        try:
            value = await self._load()
            self._loaded = _Loaded(value, self._clock(), self._next_ttl())
            self._pause.end()
        except Exception as error:  # 뒤에서 이어질 수 있는 작업이라 여기서 남긴다
            failure = (
                error if isinstance(error, ProviderError) else ProviderError(type(error).__name__)
            )
            log.warning("%s 를 받지 못했다: %s", self._name, failure)
            self._pause.start(self._clock() + min(self._next_ttl(), self._retry), failure)
        finally:
            self._task = None
