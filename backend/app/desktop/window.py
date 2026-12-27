"""윈도우의 WebView2 로 창을 연다(pywebview)."""

import sys
from pathlib import Path

from app.desktop import DesktopError

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"


def open_window(url: str, storage: Path) -> None:
    """창을 닫을 때까지 돌아오지 않는다. 메인 스레드에서 불러야 한다."""
    try:
        import webview
    except ImportError as error:
        raise DesktopError("pywebview 가 없습니다. --group desktop 으로 켜 주세요.") from error

    engines: list[str] = []

    def supported(renderer: str) -> bool:
        engines.append(renderer)
        return (
            renderer != "mshtml"
        )  # WebView2 가 없으면 옛 IE 엔진으로 넘어간다. 화면이 돌지 않는다

    webview.settings["ALLOW_FILE_URLS"] = False  # 화면은 서버에서만 받는다
    webview.settings["ALLOW_DOWNLOADS"] = True  # 차트 이미지 저장. 기본값은 조용히 취소한다
    window = webview.create_window(
        "chartline", url, width=1280, height=900, min_size=(800, 600), text_select=True
    )
    if window is None:
        raise DesktopError("창을 만들지 못했습니다.")
    window.events.initialized += supported
    # 기본값(private_mode=True)은 창을 닫을 때 관심종목과 설정을 버린다
    webview.start(private_mode=False, storage_path=str(storage))
    if engines == ["mshtml"]:
        raise DesktopError(
            f"Microsoft Edge WebView2 가 필요합니다. 설치한 뒤 다시 켜 주세요.\n{WEBVIEW2_URL}"
        )


def show_error(message: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "chartline", 0x10)  # 오류 아이콘
    else:
        print(message, file=sys.stderr)
