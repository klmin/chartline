"""제공처의 마지막 값을 메모리에 두고 여러 요청이 나눠 쓴다. 새로 받지 못하면 마지막 값을 준다."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from app.market.http import ProviderError

log = logging.getLogger(__name__)


class Latest[T]:
    """보는 사람이 있을 때만 받고, 동시에 온 요청은 한 번 받은 것을 나눠 쓴다. 받지 못하면 retry_seconds 동안 다시 부르지 않는다"""

    def __init__(
        self,
        name: str,
        load: Callable[[], Awaitable[T]],
        *,
        ttl_seconds: float,
        retry_seconds: float = 60.0,
        wait_seconds: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._name = name
        self._load = load
        self._ttl = ttl_seconds
        self._retry = retry_seconds
        self._wait = wait_seconds
        self._clock = clock
        self._loaded: tuple[float, T] | None = None
        self._failure: tuple[float, ProviderError] | None = None  # 다시 받아도 되는 때, 까닭
        self._task: asyncio.Task[None] | None = None

    async def get(self, max_age: float | None = None) -> tuple[T, bool]:
        """값과, 그 값이 낡았는지. max_age 를 주면 ttl 대신 쓴다. 한 번도 받지 못했으면 ProviderError"""
        ttl = self._ttl if max_age is None else max_age
        if not self._fresh(ttl) and self._may_load():
            self._task = self._task or asyncio.create_task(self._refresh(), name=self._name)
            # 오래 걸리면 기다림만 끊는다. 작업은 이어져 다음 요청이 그 결과를 쓴다
            await asyncio.wait({self._task}, timeout=self._wait)
        if self._loaded is None:
            raise self._failure[1] if self._failure else ProviderError(f"{self._name}: timeout")
        return self._loaded[1], not self._fresh(ttl)

    def _fresh(self, ttl: float) -> bool:
        return self._loaded is not None and self._clock() < self._loaded[0] + ttl

    def _may_load(self) -> bool:
        return self._failure is None or self._clock() >= self._failure[0]

    async def _refresh(self) -> None:
        try:
            value = await self._load()
            self._loaded, self._failure = (self._clock(), value), None
        except Exception as error:  # 뒤에서 이어질 수 있는 작업이라 여기서 남긴다
            failure = (
                error if isinstance(error, ProviderError) else ProviderError(type(error).__name__)
            )
            log.warning("%s 를 받지 못했다: %s", self._name, failure)
            self._failure = self._clock() + self._retry, failure
        finally:
            self._task = None
