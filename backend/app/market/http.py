"""외부 제공처 호출 공통: 타임아웃·재시도(지수 백오프)·동시 호출 제한(ADR 0003). market/ 어댑터만 쓴다."""

import asyncio
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import httpx2

log = logging.getLogger(__name__)

RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
ERROR_CODE = re.compile(r"[A-Za-z0-9_-]{1,20}")


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    base_delay: float = 0.5
    max_delay: float = 4.0

    def delay(self, attempt: int) -> float:
        return float(min(self.max_delay, self.base_delay * 2**attempt))


DEFAULT_RETRY = RetryPolicy()


class ProviderError(Exception):
    """제공처 호출이 재시도 후에도 실패했다. 메시지에 URL 쿼리·헤더·본문(인증키 포함 가능)을 넣지 않는다.

    status 는 마지막 HTTP 상태, code 는 제공처가 본문에 준 짧은 오류 코드다. 받지 못했으면 None"""

    def __init__(self, message: str, *, status: int | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class RateLimiter:
    """호출 시작을 1/per_second 초 이상 띄운다. 같은 한도를 쓰는 호출은 이 객체를 함께 쓴다"""

    def __init__(self, per_second: float) -> None:
        self._interval = 1 / per_second
        self._next = 0.0

    async def wait(self) -> None:
        now = asyncio.get_running_loop().time()
        slot = max(now, self._next)
        self._next = slot + self._interval
        await asyncio.sleep(slot - now)


def _json(response: httpx2.Response) -> Any:
    return response.json()


class ResilientHttp:
    def __init__(
        self,
        client: httpx2.AsyncClient,
        *,
        name: str,
        max_concurrency: int = 4,
        retry: RetryPolicy = DEFAULT_RETRY,
        limiter: RateLimiter | None = None,
        error_code_fields: Sequence[str] = (),
    ) -> None:
        self._client = client
        self._name = name
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._retry = retry
        self._limiter = limiter
        self._error_code_fields = error_code_fields

    async def get_json(
        self,
        url: str,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._send("GET", url, _json, params=params, headers=headers)

    async def get_text(self, url: str, params: Mapping[str, str | int] | None = None) -> str:
        return await self._send("GET", url, lambda response: response.text, params=params)

    async def get_bytes(self, url: str, params: Mapping[str, str | int] | None = None) -> bytes:
        return await self._send("GET", url, lambda response: response.content, params=params)

    async def post_json(self, url: str, body: Mapping[str, object]) -> Any:
        return await self._send("POST", url, _json, json=body)

    async def _send[T](
        self, method: str, url: str, read: Callable[[httpx2.Response], T], **request: Any
    ) -> T:
        failure = ProviderError(f"{self._name}: unknown")
        for attempt in range(self._retry.attempts):
            try:
                async with self._semaphore:
                    if self._limiter:
                        await self._limiter.wait()  # 재시도도 한도에 센다
                    response = await self._client.request(method, url, **request)
                if response.is_success:
                    return read(response)
                failure = self._failure(response)
                if response.status_code not in RETRY_STATUS:
                    raise failure
            except httpx2.TimeoutException:
                failure = ProviderError(f"{self._name}: timeout")
            except httpx2.TransportError as error:
                failure = ProviderError(f"{self._name}: {type(error).__name__}")
            except ValueError:
                raise ProviderError(f"{self._name}: JSON 이 아닌 응답") from None
            except (
                httpx2.HTTPError
            ) as error:  # 압축 깨짐(DecodingError)·리다이렉트 초과 등: 다시 해도 같다
                raise ProviderError(f"{self._name}: {type(error).__name__}") from None
            if attempt + 1 < self._retry.attempts:
                await asyncio.sleep(self._retry.delay(attempt))
        log.warning("호출 실패(%s, %d회 시도)", failure, self._retry.attempts)
        raise failure

    def _failure(self, response: httpx2.Response) -> ProviderError:
        code = self._error_code(response)
        detail = f"HTTP {response.status_code}" + (f" {code}" if code else "")
        return ProviderError(f"{self._name}: {detail}", status=response.status_code, code=code)

    def _error_code(self, response: httpx2.Response) -> str | None:
        """본문에서 정해 둔 필드의 짧은 코드만 꺼낸다. 코드 모양이 아니면 버린다(본문에 키가 섞일 수 있다)"""
        if not self._error_code_fields:
            return None
        try:
            body = response.json()
        except ValueError:
            return None
        if not isinstance(body, dict):
            return None
        values = (body.get(field) for field in self._error_code_fields)
        return next((v for v in values if isinstance(v, str) and ERROR_CODE.fullmatch(v)), None)
