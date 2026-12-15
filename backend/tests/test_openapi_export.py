from pathlib import Path

from app.openapi_export import main, render

GENERATED = Path(__file__).resolve().parents[2] / "frontend/src/lib/api/generated/openapi.json"


def test_committed_openapi_matches_app() -> None:
    """API 를 바꾸고 frontend 의 'pnpm api:generate' 를 안 돌리면 실패한다(프론트 타입이 낡는다)"""
    assert main(["--check", str(GENERATED)]) == 0


def test_check_fails_on_stale_file(tmp_path: Path) -> None:
    stale = tmp_path / "openapi.json"
    stale.write_text("{}\n", "utf-8")

    assert main(["--check", str(stale)]) == 1
    assert main(["--check", str(tmp_path / "missing.json")]) == 1


def test_symbols_schema_is_exported() -> None:
    assert '"/api/symbols"' in render()
