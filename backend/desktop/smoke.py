"""묶은 chartline.exe 를 윈도우에서 켜 ADR 0020 의 통과 조건을 확인한다. 하나라도 어긋나면 실패한다.

uv run --group desktop-build python -m desktop.smoke dist/chartline/chartline.exe <화면을 저장할 폴더>

화면이 부르는 API 는 이 스크립트가 가짜 시세로 답한다(외부 시세에 결과가 흔들리지 않게).
"""

import ctypes
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx2
from fastapi.testclient import TestClient
from playwright.sync_api import Page, Route, sync_playwright

from app.core.cache import TtlCache
from app.core.config import Settings
from app.desktop.site import ORIGIN
from app.main import create_app
from app.market.search import SymbolSearch
from app.services.chart import ChartService
from tests.market.fakes import FakeSource, stock
from tests.services.test_chart_lines import WaveCandles

DEBUG_PORT = 9222  # desktop.yml 이 이 포트로 창을 조작할 수 있게 켜 둔다
CODE = "005930.KS"
NAME = "삼성전자"
WM_CLOSE = 0x0010
CLOSE_LIMIT_SECONDS = 8  # 서버를 기다리는 최대 3초 + 창과 프로세스를 정리하는 여유


def wait_until[T](what: str, check: Callable[[], T | None], timeout: float = 40) -> T:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (value := check()) is not None:
            return value
        time.sleep(0.1)
    raise AssertionError(f"{timeout:.0f}초 안에 되지 않음: {what}")


def mark_downloaded(folder: Path) -> None:
    """브라우저로 받은 파일처럼 '인터넷에서 받음' 표시를 붙인다."""
    for file in folder.rglob("*"):
        if file.is_file():
            Path(f"{file}:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")


class App:
    def __init__(self, exe: Path, data: Path, **extra: str) -> None:
        env = {
            **os.environ,
            "LOCALAPPDATA": str(data),
            **extra,
        }
        self.started = time.monotonic()
        self.process = subprocess.Popen([exe], env=env)

    def healthy(self) -> bool | None:
        if (code := self.process.poll()) is not None:
            raise AssertionError(f"앱이 바로 끝남(종료 코드 {code})")
        try:
            return get("/health").status_code == 200 or None
        except httpx2.HTTPError:
            return None

    def window(self) -> int | None:
        """이 프로세스의 보이는 창"""
        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def visit(handle: int, _: int) -> bool:
            owner = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(ctypes.c_void_p(handle), ctypes.byref(owner))
            if owner.value == self.process.pid and user32.IsWindowVisible(ctypes.c_void_p(handle)):
                found.append(handle)
            return True

        user32.EnumWindows(visit, None)
        return found[0] if found else None

    def close(self) -> int:
        """창을 닫고 프로세스가 끝나기를 기다린다."""
        handle = wait_until("창", self.window)
        started = time.monotonic()
        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), WM_CLOSE, None, None)
        code = self.process.wait(CLOSE_LIMIT_SECONDS)
        print(f"  닫기: {time.monotonic() - started:.1f}초, 종료 코드 {code}")
        return code


def get(path: str, timeout: float = 5) -> httpx2.Response:
    with httpx2.Client(trust_env=False, timeout=timeout) as client:
        return client.get(ORIGIN + path)


@contextmanager
def fake_api() -> Iterator[Callable[[Route], None]]:
    app = create_app(Settings(_env_file=None))
    app.state.symbol_search = SymbolSearch([FakeSource([stock(CODE, NAME)])])
    app.state.chart_service = ChartService(
        WaveCandles(), app.state.symbol_search, TtlCache(ttl_seconds=60)
    )
    with TestClient(app) as client:

        def answer(route: Route) -> None:
            path = route.request.url.removeprefix(ORIGIN)
            if "/chart" not in path and "/formulas" not in path:
                route.fulfill(status=502)  # 시황과 관심종목 시세는 외부를 부르므로 답하지 않는다
                return
            response = client.get(path)
            route.fulfill(
                status=response.status_code, body=response.content, content_type="application/json"
            )

        yield answer


@contextmanager
def page_of(app: App, answer: Callable[[Route], None]) -> Iterator[Page]:
    """켜진 앱의 창 안을 조작한다."""
    wait_until("서버 응답", app.healthy)
    print(f"  서버: {time.monotonic() - app.started:.1f}초")
    wait_until("창", app.window)

    def debugger() -> bool | None:
        try:
            with httpx2.Client(trust_env=False, timeout=2) as client:
                pages = client.get(f"http://127.0.0.1:{DEBUG_PORT}/json").json()
        except httpx2.HTTPError:
            return None
        return any(p["url"].startswith(ORIGIN) for p in pages) or None

    wait_until("창에 열린 화면", debugger)
    print(f"  화면: {time.monotonic() - app.started:.1f}초")
    with sync_playwright() as playwright:
        browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
        page = browser.contexts[0].pages[0]
        page.set_default_timeout(20_000)
        page.route(f"{ORIGIN}/api/**", answer)
        yield page


def main(exe: Path, shots: Path) -> None:
    shots.mkdir(parents=True, exist_ok=True)
    mark_downloaded(exe.parent)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary, fake_api() as answer:
        data = Path(temporary)
        log = data / "chartline" / "chartline.log"
        app: App | None = None
        try:
            print("0. 묶은 계산과 시세 라이브러리가 돈다")
            subprocess.run(
                [exe, "--check"],
                env={**os.environ, "LOCALAPPDATA": str(data)},
                check=True,
                timeout=60,
            )

            print("1. 받은 표시가 붙은 채 켜서 차트를 열고 관심종목에 넣는다")
            app = App(exe, data)
            with page_of(app, answer) as page:
                page.goto(f"{ORIGIN}/chart?code={CODE}")
                page.get_by_role("img", name="가격 차트").wait_for()
                page.get_by_role("button", name="관심종목 추가").click()
                page.get_by_role("button", name="관심종목 빼기").wait_for()
                page.wait_for_timeout(1000)
                page.screenshot(path=shots / "chart.png")

            print("2. 켜진 채로 또 켜면 이유를 알리고 끝난다")
            second = App(exe, data)
            assert second.close() == 1
            assert "이미 실행 중" in log.read_text("utf-8")

            print("3. 껐다 바로 켜도 관심종목이 남는다")
            assert app.close() == 0
            app = App(exe, data)
            with page_of(app, answer) as page:
                page.reload()
                page.get_by_role("region", name="관심종목").get_by_text(NAME).wait_for()
                page.screenshot(path=shots / "home.png")

            print("4. 실제 시세(참고): 제공처가 막아도 실패로 보지 않는다")
            real_quotes()
            missing = [
                x
                for x in log.read_text("utf-8").splitlines()
                if "ImportError" in x or "ModuleNotFound" in x
            ]
            assert not missing, missing
            assert app.close() == 0

            print("5. 조회 중에 닫아도 끝난다")
            with silent_proxy() as proxy:
                app = App(exe, data, HTTPS_PROXY=proxy, HTTP_PROXY=proxy)
                wait_until("서버 응답", app.healthy)
                results: list[str] = []
                threads = [
                    threading.Thread(target=fetch, args=[code, results])
                    for code in ("MSFT", "NVDA", "TSLA", "GOOG")
                ]
                for thread in threads:
                    thread.start()
                time.sleep(1)
                assert not results, f"조회가 이미 끝남: {results}"
                assert app.close() == 0
                for thread in threads:
                    thread.join(5)
                print(f"  {results}")
                assert len(results) == len(threads)
                assert "200" not in results
        except BaseException:
            describe_screen(shots)
            raise
        finally:
            if app and app.process.poll() is None:
                app.process.kill()
            print("--- 앱 로그 ---")
            print(log.read_text("utf-8") if log.exists() else "(없음)")


def describe_screen(shots: Path) -> None:
    """실패했을 때의 바탕 화면과 WebView2 프로세스를 남긴다."""
    script = f"""
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$area = [System.Windows.Forms.SystemInformation]::VirtualScreen
$image = New-Object System.Drawing.Bitmap $area.Width, $area.Height
[System.Drawing.Graphics]::FromImage($image).CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
$image.Save('{(shots / "failure.png").resolve()}')
Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" | Select-Object -First 2 -ExpandProperty CommandLine
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=False, timeout=60)


def real_quotes() -> None:
    try:
        response = get("/api/symbols/AAPL/chart?vp=true&rsi=14", timeout=90)
    except httpx2.TimeoutException:
        print("::warning::실제 시세를 확인하지 못함(시간 초과)")
        return
    # 제공처가 막으면 yfinance 가 "종목 없음"이나 "봉 없음"으로 알리기도 한다
    if (
        response.status_code in (404, 502)
        or not (chart := response.raise_for_status().json())["candles"]
    ):
        print(f"::warning::실제 시세를 확인하지 못함(HTTP {response.status_code})")
        return
    assert len(chart["lines"]) == 3
    assert chart["indicators"]["rsi"]
    print(f"  봉 {len(chart['candles'])}개")


def fetch(code: str, results: list[str]) -> None:
    try:
        results.append(str(get(f"/api/symbols/{code}/chart", timeout=30).status_code))
    except httpx2.HTTPError as error:
        results.append(type(error).__name__)


@contextmanager
def silent_proxy() -> Iterator[str]:
    """연결만 받고 답하지 않는 프록시. 시세 조회가 끝나지 않게 한다."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield f"http://127.0.0.1:{server.getsockname()[1]}"


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
