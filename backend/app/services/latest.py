"""제공처 하나의 마지막 값(ADR 0040, 0043)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.core.cache import TtlCache
from app.market.http import ProviderError

log = logging.getLogger(__name__)


class Latest[T]:
    """실패하면 마지막 값을 두고 한동안 다시 부르지 않는다. ttl 은 받을 때마다 묻는다"""

    def __init__(
        self,
        name: str,
        load: Callable[[], Awaitable[T]],
        fresh: TtlCache[str, bool],
        ttl: Callable[[], float],
        *,
        retry_seconds: float,
        timeout_seconds: float,
    ) -> None:
        self._name = name
        self._load = load
        self._fresh = fresh
        self._ttl = ttl
        self._retry = retry_seconds
        self._timeout = timeout_seconds
        self._refreshing = asyncio.Lock()
        self.value: T | None = None
        self.failed = False

    async def get(self) -> T | None:
        async with self._refreshing:  # 함께 온 요청은 한 번 받은 것을 나눠 쓴다
            if self._fresh.get(self._name) is None:
                try:
                    async with asyncio.timeout(self._timeout):
                        self.value = await self._load()
                    self.failed = False
                except (ProviderError, TimeoutError) as error:
                    log.warning("%s 에서 받지 못했다: %s", self._name, error or "timeout")
                    self.failed = True
                ttl = min(self._ttl(), self._retry) if self.failed else self._ttl()
                self._fresh.set(self._name, True, ttl_seconds=ttl)
            return self.value
