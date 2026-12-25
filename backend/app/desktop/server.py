"""FastAPI 를 다른 스레드에서 돌린다. 창은 메인 스레드를 쓴다."""

import socket
import threading
import time

import httpx2
import uvicorn
from starlette.types import ASGIApp

from app.desktop import DesktopError

BIND_TIMEOUT_SECONDS = 3.0  # 방금 끈 앱의 포트가 풀리기를 기다린다
START_TIMEOUT_SECONDS = 30.0
STOP_TIMEOUT_SECONDS = 3.0


def bind(host: str, port: int) -> socket.socket:
    """포트를 먼저 잡는다. 못 잡으면 다른 프로그램의 화면을 열지 않게 이유를 알린다."""
    deadline = time.monotonic() + BIND_TIMEOUT_SECONDS
    while True:
        try:
            return _listen(host, port)
        except OSError as error:
            if is_chartline(host, port):
                raise DesktopError("chartline 이 이미 실행 중입니다.") from error
            if time.monotonic() > deadline:
                raise DesktopError(
                    f"{port} 포트를 쓸 수 없습니다. 이 포트를 쓰는 다른 프로그램을 끄고 다시 켜 주세요."
                ) from error
        time.sleep(0.2)


def _listen(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        # 윈도우에서는 이 옵션이 있어야 다른 프로그램이 같은 포트를 함께 잡지 못한다
        if (exclusive := getattr(socket, "SO_EXCLUSIVEADDRUSE", None)) is not None:
            sock.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen()
    except OSError:
        sock.close()
        raise
    return sock


def is_chartline(host: str, port: int) -> bool:
    try:
        with httpx2.Client(trust_env=False, timeout=2) as client:
            body = client.get(f"http://{host}:{port}/health").json()
    except (httpx2.HTTPError, ValueError):
        return False
    return isinstance(body, dict) and body.get("app") == "chartline"


class BackgroundServer:
    def __init__(self, app: ASGIApp, sock: socket.socket) -> None:
        self._server = uvicorn.Server(
            uvicorn.Config(
                app,
                log_config=None,  # 기본 설정은 표준 출력이 없으면(콘솔 없는 실행) 실패한다
                access_log=False,
                timeout_graceful_shutdown=1,  # 진행 중인 시세 조회를 끝까지 기다리지 않는다
            )
        )
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [sock]}, name="server", daemon=True
        )

    def start(self) -> None:
        """요청을 받을 수 있을 때까지 기다린다."""
        self._thread.start()
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while not self._server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                raise DesktopError("서버를 시작하지 못했습니다.")
            time.sleep(0.02)

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(STOP_TIMEOUT_SECONDS)
