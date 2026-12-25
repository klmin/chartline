# 윈도우 PC 앱 묶기(ADR 0020). backend/ 에서: uv run --group desktop-build pyinstaller --noconfirm desktop/chartline.spec
# 먼저 frontend 에서 pnpm build:desktop 을 돌린다. 결과는 backend/dist/chartline/
# .env 와 키는 넣지 않는다. 앱은 사용자 폴더의 .env 만 읽는다
import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = collect_all("curl_cffi")

analysis = Analysis(
    ["../app/desktop/__main__.py"],
    pathex=[".."],
    datas=[("../../frontend/out-desktop", "site"), *datas],
    binaries=binaries,
    hiddenimports=[*hiddenimports, *collect_submodules("talib")],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="chartline",
    icon="../../frontend/src/app/favicon.ico",
    console=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name="chartline")
# .NET 은 실행 파일 바로 옆의 설정만 읽는다(datas 는 _internal 에 들어간다)
shutil.copy(Path(SPECPATH) / "chartline.exe.config", Path(DISTPATH) / "chartline")
