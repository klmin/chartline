"""PC 앱 진입점: uv run --group desktop python -m app.desktop

--check 는 창을 열지 않고 계산과 시세 라이브러리가 도는지만 보고 끝낸다(결과는 로그와 종료 코드)."""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from pydantic import ValidationError

from app.core.config import Settings
from app.desktop import DesktopError
from app.desktop.check import run_check
from app.desktop.server import BackgroundServer, bind
from app.desktop.site import HOST, ORIGIN, PORT, create_desktop_app
from app.desktop.window import open_window, show_error

# 묶은 실행 파일(desktop/chartline.spec)은 화면을 자기 폴더의 site 에 넣어 둔다
BUNDLE: str | None = getattr(sys, "_MEIPASS", None)
SITE = (
    Path(BUNDLE) / "site"
    if BUNDLE
    else Path(__file__).resolve().parents[3] / "frontend" / "out-desktop"
)

logger = logging.getLogger("app.desktop")


def data_dir() -> Path:
    """설정 파일, 로그, 창의 저장 데이터를 두는 곳. 앱 폴더를 새 버전으로 바꿔도 남는다."""
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "chartline"


def load_settings(env_file: Path) -> Settings:
    try:
        return Settings(_env_file=env_file)
    except ValueError as error:
        # 오류 문구에는 입력값(키)이 들어 있을 수 있어 이름만 알린다
        names = (
            ", ".join(str(e["loc"][0]).upper() for e in error.errors())
            if isinstance(error, ValidationError)
            else "형식"
        )
        raise DesktopError(f"설정 파일의 값이 잘못됐습니다({names}): {env_file}") from None


def configure_logging(directory: Path) -> None:
    handler = RotatingFileHandler(
        directory / "chartline.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def run(directory: Path, site: Path) -> None:
    app = create_desktop_app(load_settings(directory / ".env"), site)
    server = BackgroundServer(app, bind(HOST, PORT))
    try:
        server.start()
        open_window(ORIGIN, directory / "webview")
    finally:
        server.stop()


def main(site: Path = SITE, *, check: bool = False) -> int:
    directory = data_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        configure_logging(directory)
        if check:
            run_check()
        else:
            run(directory, site)
    except DesktopError as error:
        logger.error("%s", error)
        show_error(str(error))
        return 1
    except Exception:
        logger.exception("PC 앱이 오류로 끝났다")
        show_error(f"예상하지 못한 오류로 끝났습니다. 로그: {directory / 'chartline.log'}")
        return 1
    return 0


if __name__ == "__main__":
    code = main(check="--check" in sys.argv[1:])
    logging.shutdown()
    os._exit(code)  # 시세 조회 스레드가 남아 있어도 바로 끝낸다
