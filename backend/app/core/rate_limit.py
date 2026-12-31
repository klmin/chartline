"""IP 마다 API 요청 수를 제한한다. 공개 서버에서 한 사람이 시세 제공처를 많이 부르지 못하게 한다(ADR 0035)."""

import time
from collections import Counter
from collections.abc import Callable, Mapping

from starlette.responses import JSONResponse
from starlette.routing import compile_path
from starlette.types import ASGIApp, Receive, Scope, Send

API = "/api/"


class RateLimit:
    """정해진 시간마다 센 수를 비운다. 프로세스가 하나라 메모리에서 센다."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        limit: int,
        path_limits: Mapping[str, int] | None = None,
        window_seconds: float = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.app = app
        self._limit = limit
        # 시세를 많이 부르는 경로는 따로 더 적게. "/api/symbols/{code}/profile" 처럼 적으면 종목을 바꿔도 함께 센다
        self._path_limits = [
            (path, compile_path(path)[0], limit) for path, limit in (path_limits or {}).items()
        ]
        self._window = window_seconds
        self._clock = clock
        self._counts: Counter[tuple[str, str]] = Counter()
        self._resets_at = 0.0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith(API) and self._exceeded(scope):
            response = JSONResponse(
                {"detail": "요청이 너무 많다. 잠시 뒤 다시 시도한다"},
                429,
                headers={"Retry-After": str(int(self._resets_at - self._clock()) + 1)},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _exceeded(self, scope: Scope) -> bool:
        now = self._clock()
        if now >= self._resets_at:
            self._counts.clear()
            self._resets_at = now + self._window
        client = scope["client"]
        ip = client[0] if client else ""
        return self._count(ip, API) > self._limit or any(
            pattern.match(scope["path"]) and self._count(ip, path) > limit
            for path, pattern, limit in self._path_limits
        )

    def _count(self, ip: str, path: str) -> int:
        self._counts[ip, path] += 1
        return self._counts[ip, path]
