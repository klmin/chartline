import http.server
import socket
import sys
import threading
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

import httpx2
import pytest
from fastapi import FastAPI

from app.core.config import Settings
from app.desktop import DesktopError
from app.desktop.server import STOP_TIMEOUT_SECONDS, BackgroundServer, bind
from app.main import create_app

HOST = "127.0.0.1"


@pytest.fixture
def free_port() -> int:
    with socket.create_server((HOST, 0)) as sock:
        port: int = sock.getsockname()[1]
    return port


@pytest.fixture
def other_program() -> Iterator[int]:
    server = http.server.HTTPServer((HOST, 0), http.server.BaseHTTPRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()
    server.server_close()


def get(port: int, path: str = "/health") -> httpx2.Response:
    with httpx2.Client(trust_env=False, timeout=20) as client:
        return client.get(f"http://{HOST}:{port}{path}")


def quiet_app() -> FastAPI:
    app = create_app(Settings(_env_file=None))
    app.router.lifespan_context = _no_lifespan  # 시세 제공처를 만들지 않는다
    return app


@asynccontextmanager
async def _no_lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield


def test_starts_without_console(free_port: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    server = BackgroundServer(quiet_app(), bind(HOST, free_port))

    server.start()
    assert get(free_port).status_code == 200
    with pytest.raises(DesktopError, match="이미 실행 중"):
        bind(HOST, free_port)

    server.stop()
    bind(HOST, free_port).close()  # 끈 뒤에는 바로 다시 켤 수 있다


def test_waits_for_port_of_closing_app(free_port: int) -> None:
    closing = bind(HOST, free_port)
    threading.Timer(0.5, closing.close).start()

    bind(HOST, free_port).close()


def test_port_used_by_other_program(other_program: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.desktop.server.BIND_TIMEOUT_SECONDS", 0.3)
    with pytest.raises(DesktopError, match=f"{other_program} 포트를 쓸 수 없습니다"):
        bind(HOST, other_program)


def test_stops_during_request(free_port: int) -> None:
    app = quiet_app()
    entered, release = threading.Event(), threading.Event()

    @app.get("/slow")
    def slow() -> None:
        entered.set()
        release.wait(20)

    server = BackgroundServer(app, bind(HOST, free_port))
    server.start()

    def request() -> None:
        with pytest.raises(httpx2.HTTPError):
            get(free_port, "/slow").raise_for_status()

    caller = threading.Thread(target=request, daemon=True)
    caller.start()
    assert entered.wait(5)

    started = time.monotonic()
    server.stop()
    elapsed = time.monotonic() - started
    release.set()
    caller.join(5)

    assert elapsed < STOP_TIMEOUT_SECONDS + 0.5


@pytest.mark.filterwarnings(
    "ignore::pytest.PytestUnhandledThreadExceptionWarning"
)  # uvicorn 의 sys.exit
def test_failed_startup(free_port: int) -> None:
    @asynccontextmanager
    async def broken(_: FastAPI) -> AsyncIterator[None]:
        raise RuntimeError("시작 실패")
        yield

    with pytest.raises(DesktopError, match="시작하지 못했습니다"):
        BackgroundServer(FastAPI(lifespan=broken), bind(HOST, free_port)).start()
