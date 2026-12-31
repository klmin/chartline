"""앱을 켤 때 서비스를 만들고 끌 때 닫는 도구. 스프링의 @Configuration 처럼 기능마다 assembly.py 에 만드는 법을 적는다."""

from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import httpx2
from starlette.datastructures import State

from app.core.config import Settings


class Closeable(Protocol):
    def close(self) -> None: ...


@runtime_checkable
class AsyncCloseable(Protocol):
    async def aclose(self) -> None: ...


@dataclass(frozen=True)
class Assembly:
    settings: Settings
    client: httpx2.AsyncClient
    state: State  # 라우터가 서비스를 찾는 곳
    stack: AsyncExitStack[Any]

    def provide[T](self, name: str, build: Callable[[], T]) -> T:
        """state 에 없을 때만 만든다. 테스트는 가짜를 미리 넣어 둔다"""
        if not hasattr(self.state, name):
            setattr(self.state, name, build())
        service: T = getattr(self.state, name)
        return service

    def closing[T: Closeable | AsyncCloseable](self, resource: T) -> T:
        """앱이 꺼질 때 닫는다. 나중에 만든 것부터 닫고, 하나가 실패해도 나머지를 닫는다"""
        if isinstance(resource, AsyncCloseable):
            self.stack.push_async_callback(resource.aclose)
        else:
            self.stack.callback(resource.close)
        return resource
