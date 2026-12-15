from pathlib import Path

import pytest

from app.core.config import ROOT_ENV_FILE, Settings


def test_root_env_file_points_to_repository_root() -> None:
    assert ROOT_ENV_FILE.parent == Path(__file__).resolve().parents[3]


def test_environment_variable_overrides_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", '["https://chartline.example"]')

    settings = Settings(_env_file=None)

    assert settings.cors_allow_origins == ["https://chartline.example"]


def test_env_file_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MARKET_DATA_PROVIDER", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("MARKET_DATA_PROVIDER=kis\n")

    settings = Settings(_env_file=env_file)

    assert settings.market_data_provider == "kis"
