import asyncio
import threading
import time

import pytest

from app.market.http import ProviderError, RetryPolicy
from app.market.threaded import ThreadedCaller

from .fakes import NO_WAIT


def caller(timeout: float = 1, retry: RetryPolicy = NO_WAIT) -> ThreadedCaller:
    return ThreadedCaller(name="test", timeout_seconds=timeout, max_concurrency=1, retry=retry)


async def test_timeout_stops_waiting() -> None:
    release = threading.Event()
    target = caller(timeout=0.02, retry=RetryPolicy(attempts=1))
    started = time.monotonic()

    with pytest.raises(ProviderError, match="test: timeout"):
        await target.run(release.wait, 2)

    assert time.monotonic() - started < 1
    release.set()
    target.close()


async def test_waits_between_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    def fail() -> None:
        raise ConnectionError

    monkeypatch.setattr(asyncio, "sleep", sleep)
    target = caller(retry=RetryPolicy(attempts=3, base_delay=0.5, max_delay=4))

    with pytest.raises(ProviderError, match="test: ConnectionError"):
        await target.run(fail)
    assert waits == [0.5, 1.0]  # 마지막 시도 뒤에는 기다리지 않는다
    target.close()


async def test_close_rejects_new_calls() -> None:
    target = caller()
    target.close()

    with pytest.raises(ProviderError):
        await target.run(lambda: None)
