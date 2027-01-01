"""실제 PostgreSQL 에 마이그레이션을 돌린다."""

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

TABLES = (
    {"users", "sessions", "user_data"}
    | {"visit_days", "visit_counts", "visitor_hashes", "visit_logs"}
    | {"posts", "comments", "post_votes", "reports", "write_bans"}
    | {"push_subscriptions"}
)


def tables(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_upgrades_to_the_models_and_back(alembic: Config, database_url: str) -> None:
    command.upgrade(alembic, "head")
    assert tables(database_url) == TABLES
    command.check(alembic)  # 모델만 고치고 마이그레이션을 빠뜨리면 실패한다

    command.downgrade(alembic, "base")
    assert tables(database_url) == set()


def test_leaves_a_newer_database_alone(alembic: Config, database_url: str) -> None:
    """앱을 되돌려도 켜져야 한다."""
    command.upgrade(alembic, "head")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("update alembic_version set version_num = 'later'"))

    command.upgrade(alembic, "head")

    assert tables(database_url) == TABLES
    with engine.begin() as connection:
        assert connection.scalar(text("select version_num from alembic_version")) == "later"
        connection.execute(text("update alembic_version set version_num = '0004'"))
    engine.dispose()
