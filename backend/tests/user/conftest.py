"""TEST_DATABASE_URL 의 DB 는 비운다. CI 는 늘 돌린다."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import get_settings


@pytest.fixture
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("TEST_DATABASE_URL 이 없다")
    return url


@pytest.fixture
def alembic(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Config]:
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()
    config = Config(toml_file=Path(__file__).parents[2] / "pyproject.toml")
    command.downgrade(config, "base")
    yield config
    command.downgrade(config, "base")
    get_settings.cache_clear()
