"""실제 PostgreSQL 에 마이그레이션을 돌린다. TEST_DATABASE_URL 의 DB 는 비운다. CI 는 늘 돌린다."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.core.config import get_settings

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(URL is None, reason="TEST_DATABASE_URL 이 없다")


@pytest.fixture
def config(monkeypatch: pytest.MonkeyPatch) -> Iterator[Config]:
    assert URL is not None
    monkeypatch.setenv("DATABASE_URL", URL)
    get_settings.cache_clear()
    config = Config(toml_file=Path(__file__).parents[2] / "pyproject.toml")
    command.downgrade(config, "base")
    yield config
    command.downgrade(config, "base")
    get_settings.cache_clear()


def tables() -> set[str]:
    assert URL is not None
    engine = create_engine(URL)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_upgrades_to_the_models_and_back(config: Config) -> None:
    command.upgrade(config, "head")
    assert tables() == {"users", "sessions", "user_data"}
    command.check(config)  # 모델만 고치고 마이그레이션을 빠뜨리면 실패한다

    command.downgrade(config, "base")
    assert tables() == set()


def test_leaves_a_newer_database_alone(config: Config) -> None:
    """앱을 되돌려도 켜져야 한다."""
    assert URL is not None
    command.upgrade(config, "head")
    engine = create_engine(URL)
    with engine.begin() as connection:
        connection.execute(text("update alembic_version set version_num = 'later'"))

    command.upgrade(config, "head")

    assert tables() == {"users", "sessions", "user_data"}
    with engine.begin() as connection:
        assert connection.scalar(text("select version_num from alembic_version")) == "later"
        connection.execute(text("update alembic_version set version_num = '0001'"))
    engine.dispose()
