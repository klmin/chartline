"""여러 종목을 묶어 받고 종목마다 캐시한다. 곁들이는 값에 쓴다: 제공처가 실패해도 오류로 알리지 않고 비운다."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from itertools import batched

from app.core.cache import TtlCache
from app.market.http import ProviderError

log = logging.getLogger(__name__)

RETRY_SECONDS = 300.0  # 받지 못한 종목은 이만큼 다시 부르지 않는다. 없는 종목과 구별하지 못한다


class Batches[T]:
    def __init__(
        self,
        name: str,
        load: Callable[[Sequence[str]], Awaitable[Mapping[str, T]]],
        *,
        max_codes: int,  # 한 번에 받을 수 있는 수
        cache: TtlCache[str, tuple[T | None]],
    ) -> None:
        self._name = name
        self._load = load
        self._max_codes = max_codes
        self._cache = cache
        self._refreshing = asyncio.Lock()

    async def get(self, codes: Sequence[str]) -> dict[str, T | None]:
        """codes 는 중복 없는 대문자 코드. 그 순서로 주고, 받지 못한 종목은 None"""
        items = self._cached(codes)
        if len(items) < len(codes):
            async with self._refreshing:  # 기다린 요청은 앞 요청이 받은 것을 쓴다
                items |= self._cached([c for c in codes if c not in items])
                missing = [c for c in codes if c not in items]
                batches = batched(missing, self._max_codes, strict=False)
                for loaded in await asyncio.gather(*map(self._fetch, batches)):
                    items |= loaded
        return {code: items[code] for code in codes}

    def _cached(self, codes: Sequence[str]) -> dict[str, T | None]:
        return {code: hit[0] for code in codes if (hit := self._cache.get(code))}

    async def _fetch(self, codes: tuple[str, ...]) -> dict[str, T | None]:
        found: Mapping[str, T] = {}
        try:
            found = await self._load(codes)
        except ProviderError as error:
            log.warning("%s 을(를) 받지 못했다: %s", self._name, error)
        items = {code: found.get(code) for code in codes}
        for code, item in items.items():
            self._cache.set(code, (item,), ttl_seconds=RETRY_SECONDS if item is None else None)
        return items
