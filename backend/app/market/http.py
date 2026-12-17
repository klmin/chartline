"""외부 제공처 호출 공통: 타임아웃·재시도(지수 백오프)·동시 호출 제한(ADR 0003). market/ 어댑터만 쓴다."""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx2

log = logging.getLogger(__name__)

RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    base_delay: float = 0.5
    max_delay: float = 4.0

    def delay(self, attempt: int) -> float:
        return float(min(self.max_delay, self.base_delay * 2**attempt))


DEFAULT_RETRY = RetryPolicy()


class ProviderError(Exception):
    """제공처 호출이 재시도 후에도 실패했다. 메시지에 URL 쿼리(인증키 포함 가능)를 넣지 않는다."""


class ResilientHttp:
    def __init__(
        self,
        client: httpx2.AsyncClient,
        *,
        name: str,
        max_concurrency: int = 4,
        retry: RetryPolicy = DEFAULT_RETRY,
    ) -> None:
        self._client = client
        self._name = name
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._retry = retry

    async def get_json(self, url: str, params: Mapping[str, str | int] | None = None) -> Any:
        last: str = "unknown"
        for attempt in range(self._retry.attempts):
            try:
                async with self._semaphore:
                    response = await self._client.get(url, params=params)
                if response.status_code not in RETRY_STATUS:
                    response.raise_for_status()
                    return response.json()
                last = f"HTTP {response.status_code}"
            except httpx2.TimeoutException:
                last = "timeout"
            except httpx2.TransportError as error:
                last = type(error).__name__
            except httpx2.HTTPStatusError as error:
                raise ProviderError(f"{self._name}: HTTP {error.response.status_code}") from None
            except ValueError:
                raise ProviderError(f"{self._name}: JSON 이 아닌 응답") from None
            except (
                httpx2.HTTPError
            ) as error:  # 압축 깨짐(DecodingError)·리다이렉트 초과 등: 다시 해도 같다
                raise ProviderError(f"{self._name}: {type(error).__name__}") from None
            if attempt + 1 < self._retry.attempts:
                await asyncio.sleep(self._retry.delay(attempt))
        log.warning("%s 호출 실패(%s, %d회 시도)", self._name, last, self._retry.attempts)
        raise ProviderError(f"{self._name}: {last}")
