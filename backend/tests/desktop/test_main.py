import logging
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.desktop import DesktopError
from app.desktop import __main__ as desktop
from app.desktop.window import open_window

SECRET = "real-secret-key"


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    for handler in set(root.handlers) - set(handlers):
        handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture
def errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    shown: list[str] = []
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(desktop, "show_error", shown.append)
    return shown


def test_only_user_folder_env_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATA_GO_KR_SERVICE_KEY", raising=False)
    env_file = tmp_path / ".env"
    assert desktop.load_settings(env_file).data_go_kr_service_key is None

    env_file.write_text(f"DATA_GO_KR_SERVICE_KEY={SECRET}\n", "utf-8-sig")  # 메모장의 BOM
    key = desktop.load_settings(env_file).data_go_kr_service_key
    assert key is not None
    assert key.get_secret_value() == SECRET


@pytest.mark.parametrize(
    ("line", "name"), [(f"KIS_ENV={SECRET}", "KIS_ENV"), (f"CORS_ALLOW_ORIGINS={SECRET}", "형식")]
)
def test_wrong_setting_does_not_leak_value(
    tmp_path: Path, errors: list[str], line: str, name: str
) -> None:
    (tmp_path / "chartline").mkdir()
    (tmp_path / "chartline" / ".env").write_text(line, "utf-8")

    assert desktop.main(tmp_path) == 1
    assert name in errors[0]
    assert SECRET not in errors[0] + (tmp_path / "chartline" / "chartline.log").read_text("utf-8")


def test_reason_is_shown_and_logged(tmp_path: Path, errors: list[str]) -> None:
    assert desktop.main(tmp_path / "none") == 1
    assert errors == [f"화면 파일이 없습니다: {tmp_path / 'none'}"]
    assert errors[0] in (tmp_path / "chartline" / "chartline.log").read_text("utf-8")


def test_unexpected_error_points_to_log(
    tmp_path: Path, errors: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("뜻밖의 오류")

    monkeypatch.setattr(desktop, "run", broken)

    assert desktop.main(tmp_path) == 1
    log = tmp_path / "chartline" / "chartline.log"
    assert str(log) in errors[0]
    assert "뜻밖의 오류" in log.read_text("utf-8")


def test_check_runs_without_window(
    tmp_path: Path, errors: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "chartline" / "chartline.log"
    assert desktop.main(tmp_path, check=True) == 0
    assert "자가 점검 통과" in log.read_text("utf-8")

    monkeypatch.setattr("app.desktop.check.compute_lines", lambda *_: [])
    assert desktop.main(tmp_path, check=True) == 1
    assert "volume_profile" in log.read_text("utf-8")
    assert len(errors) == 1


def test_window_opens_after_server_and_server_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps: list[str] = []

    class Server:
        def __init__(self, *_: object) -> None: ...

        def start(self) -> None:
            steps.append("start")

        def stop(self) -> None:
            steps.append("stop")

    def window(url: str, storage: Path) -> None:
        steps.append(f"{url} {storage.relative_to(tmp_path)}")
        raise DesktopError("창 오류")

    monkeypatch.setattr(desktop, "create_desktop_app", lambda *_: None)
    monkeypatch.setattr(desktop, "bind", lambda *_: None)
    monkeypatch.setattr(desktop, "BackgroundServer", Server)
    monkeypatch.setattr(desktop, "open_window", window)

    with pytest.raises(DesktopError, match="창 오류"):
        desktop.run(tmp_path, tmp_path)
    assert steps == ["start", "http://127.0.0.1:18765 webview", "stop"]


class FakeWebview:
    """pywebview 처럼 initialized 가 False 를 돌려주면 창을 띄우지 않는다."""

    def __init__(self, renderer: str) -> None:
        self.renderer = renderer
        self.settings = {"ALLOW_FILE_URLS": True}
        self.options: dict[str, Any] | None = None
        self._handler: Callable[[str], bool] = lambda _: True

    def create_window(self, *_: object, **__: object) -> SimpleNamespace:
        fake = self

        class Event:
            def __iadd__(self, handler: Callable[[str], bool]) -> "Event":
                fake._handler = handler
                return self

        return SimpleNamespace(events=SimpleNamespace(initialized=Event()))

    def start(self, **options: Any) -> None:
        if self._handler(self.renderer):
            self.options = options


def test_window_keeps_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeWebview("edgechromium")
    monkeypatch.setitem(sys.modules, "webview", fake)

    open_window("http://127.0.0.1:18765", tmp_path)

    assert fake.options == {"private_mode": False, "storage_path": str(tmp_path)}
    assert fake.settings == {"ALLOW_FILE_URLS": False, "ALLOW_DOWNLOADS": True}


def test_window_needs_webview2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeWebview("mshtml")
    monkeypatch.setitem(sys.modules, "webview", fake)

    with pytest.raises(DesktopError, match="WebView2"):
        open_window("http://127.0.0.1:18765", tmp_path)
    assert fake.options is None
