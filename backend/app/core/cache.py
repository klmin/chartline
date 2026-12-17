import time
from collections import OrderedDict
from collections.abc import Callable


class TtlCache[K, V]:
    """프로세스 메모리 캐시. 크기 상한을 넘으면 오래 안 쓴 것부터 버린다."""

    def __init__(
        self,
        ttl_seconds: float,
        max_entries: int = 1024,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._max = max_entries
        self._clock = clock
        self._data: OrderedDict[K, tuple[float, V]] = OrderedDict()

    def get(self, key: K) -> V | None:
        hit = self._data.get(key)
        if hit is None:
            return None
        expires, value = hit
        if self._clock() >= expires:
            del self._data[key]
            return None
        self._data.move_to_end(key)
        return value

    def set(self, key: K, value: V, ttl_seconds: float | None = None) -> None:
        """ttl_seconds 를 주면 이 항목만 그 시간 동안 둔다"""
        self._data[key] = (
            self._clock() + (self._ttl if ttl_seconds is None else ttl_seconds),
            value,
        )
        self._data.move_to_end(key)
        while len(self._data) > self._max:
            self._data.popitem(last=False)
