from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import httpx2
import pytest
from starlette.datastructures import State

from app.core.assembly import Assembly
from app.core.config import Settings


class Thread:
    def __init__(self, name: str, closed: list[str], error: Exception | None = None) -> None:
        self.name, self.closed, self.error = name, closed, error

    def close(self) -> None:
        self.closed.append(self.name)
        if self.error:
            raise self.error


class Task(Thread):
    async def aclose(self) -> None:
        self.closed.append(f"{self.name}(async)")

    def close(self) -> None:
        raise AssertionError("aclose 가 있으면 그것을 쓴다")


@asynccontextmanager
async def assembly() -> AsyncIterator[Assembly]:
    async with httpx2.AsyncClient() as client, AsyncExitStack() as stack:
        yield Assembly(Settings(_env_file=None), client, State(), stack)


async def test_closes_the_latest_first() -> None:
    closed: list[str] = []
    async with assembly() as app:
        source = app.closing(Thread("source", closed))
        app.closing(Task("service", closed))
        app.closing(Thread("last", closed))
        assert source.name == "source"
        assert closed == []
    assert closed == ["last", "service(async)", "source"]


async def test_closes_the_rest_when_one_fails() -> None:
    closed: list[str] = []

    async def run() -> None:
        async with assembly() as app:
            app.closing(Thread("first", closed))
            app.closing(Thread("broken", closed, RuntimeError("닫지 못했다")))
            app.closing(Task("last", closed))

    with pytest.raises(RuntimeError, match="닫지 못했다"):
        await run()
    assert closed == ["last(async)", "broken", "first"]


async def test_closes_what_was_made_when_the_start_fails() -> None:
    closed: list[str] = []

    def fail() -> object:
        raise RuntimeError("만들지 못했다")

    async def run() -> None:
        async with assembly() as app:
            app.closing(Thread("first", closed))
            app.provide("service", fail)

    with pytest.raises(RuntimeError, match="만들지 못했다"):
        await run()
    assert closed == ["first"]


async def test_keeps_what_was_put_before() -> None:
    async with assembly() as app:
        app.state.fake = None
        assert app.provide("fake", lambda: "real") is None
        assert app.provide("service", lambda: "real") == "real"
        assert app.state.service == "real"
