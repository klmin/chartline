"""TEST_DATABASE_URL 의 DB 는 비운다. CI 는 늘 돌린다."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import get_settings
from app.core.db import create_db_engine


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


@pytest.fixture
async def engine(alembic: Config, database_url: str) -> AsyncIterator[AsyncEngine]:
    # env.py 는 동기로 돈다. 도는 이벤트 루프를 쓰지 않아 여기서 불러도 된다
    command.upgrade(alembic, "head")
    engine = create_db_engine(database_url)
    yield engine
    await engine.dispose()
