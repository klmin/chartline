import asyncio

import pytest

from app.market.http import ProviderError
from app.services.latest import Latest


class Source:
    def __init__(self) -> None:
        self.now = 0.0
        self.calls = 0
        self.error: Exception | None = None
        self.gate: asyncio.Event | None = None

    async def load(self) -> int:
        self.calls += 1
        if self.gate:
            await self.gate.wait()
        if self.error:
            raise self.error
        return self.calls

    def latest(self, wait: float = 5) -> Latest[int]:
        return Latest(
            "test",
            self.load,
            ttl_seconds=100,
            retry_seconds=10,
            wait_seconds=wait,
            clock=lambda: self.now,
        )


async def test_many_viewers_share_one_call() -> None:
    source = Source()
    latest = source.latest()
    assert await asyncio.gather(*(latest.get() for _ in range(20))) == [(1, False)] * 20
    source.now = 99
    assert await latest.get() == (1, False)
    source.now = 100
    assert await latest.get() == (2, False)
    source.now = 150
    assert await latest.get(max_age=20) == (3, False)


async def test_failure_keeps_last_value_and_backs_off() -> None:
    source = Source()
    latest = source.latest()
    await latest.get()
    source.now, source.error = 100, RuntimeError("뜻밖의 오류")
    assert await latest.get() == (1, True)
    source.now = 109
    assert await latest.get() == (1, True)
    assert source.calls == 2
    source.now, source.error = 110, None
    assert await latest.get() == (3, False)


async def test_first_failure_is_raised_without_calling_again() -> None:
    source = Source()
    source.error = ProviderError("down")
    latest = source.latest()
    for _ in range(3):
        with pytest.raises(ProviderError, match="down"):
            await latest.get()
    assert source.calls == 1


async def test_slow_load_goes_on_after_the_wait() -> None:
    source = Source()
    source.gate = asyncio.Event()
    latest = source.latest(wait=0.01)
    with pytest.raises(ProviderError, match="timeout"):
        await latest.get()
    source.gate.set()
    assert await latest.get() == (1, False)
    assert source.calls == 1
