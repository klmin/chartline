"""동기 라이브러리(yfinance) 호출 공통: 전용 스레드 풀(동시 수 제한)·시한·재시도(ADR 0003). market/ 어댑터만 쓴다."""

import asyncio
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy

log = logging.getLogger(__name__)


def always_retry(_: Exception) -> bool:
    return True


class ThreadedCaller:
    def __init__(
        self,
        *,
        name: str,
        timeout_seconds: float,
        max_concurrency: int,
        retry: RetryPolicy = DEFAULT_RETRY,
        retryable: Callable[[Exception], bool] = always_retry,
    ) -> None:
        self._name = name
        self._timeout = timeout_seconds
        self._retry = retry
        self._retryable = retryable
        # 기다림을 끊어도 스레드는 끝까지 돈다. 전용 풀로 실제로 도는 호출 수를 묶는다(세마포어만으로는 타임아웃 뒤 스레드가 쌓인다)
        self._pool = ThreadPoolExecutor(max_workers=max_concurrency, thread_name_prefix=name)

    async def run[*Args, T](self, call: Callable[[*Args], T], *args: *Args) -> T:
        """재시도해도 실패하면 ProviderError. 다시 해도 같은 예외(retryable 이 거짓)는 그대로 던진다"""
        last = "unknown"
        for attempt in range(self._retry.attempts):
            try:
                # 스레드는 취소되지 않으므로 기다림만 끊는다. 풀이 차 있으면 기다리는 시간도 시한에 든다
                loop = asyncio.get_running_loop()
                return await asyncio.wait_for(
                    loop.run_in_executor(self._pool, call, *args), self._timeout
                )
            except TimeoutError:
                last = "timeout"
            except Exception as error:  # yfinance 는 제공처 오류를 여러 예외 타입으로 던진다
                if not self._retryable(error):
                    raise
                last = type(error).__name__
            if attempt + 1 < self._retry.attempts:
                await asyncio.sleep(self._retry.delay(attempt))
        log.warning("%s 호출 실패(%s, %d회 시도)", self._name, last, self._retry.attempts)
        raise ProviderError(f"{self._name}: {last}")

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
