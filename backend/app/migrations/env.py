"""Alembic 이 부른다: `uv run alembic upgrade head`. 주소는 설정의 DATABASE_URL 이다."""

from alembic import context
from alembic.runtime.migration import MigrationContext
from alembic.util import CommandError
from sqlalchemy import Connection, create_engine

import app.community.tables
import app.push.tables
import app.visit.tables  # noqa: F401
from app.core.config import get_settings
from app.user.tables import Base


def is_newer(connection: Connection) -> bool:
    """이 코드가 모르는 마이그레이션이 DB 에 있다. 앱을 옛 버전으로 되돌린 때다."""
    try:
        for revision in MigrationContext.configure(connection).get_current_heads():
            context.script.get_revision(revision)
    except CommandError:
        return True
    return False


url = get_settings().database_url
if url is None:
    raise SystemExit("DATABASE_URL 이 없다")

# 돌고 있는 앱이 잡은 잠금을 오래 기다리면 그 뒤의 요청까지 막힌다. 기다리지 않고 실패한다
engine = create_engine(url.get_secret_value(), connect_args={"options": "-c lock_timeout=5s"})
with engine.connect() as connection:
    if is_newer(connection):
        print("DB 가 이 앱보다 새것이다. 스키마를 그대로 둔다")
    else:
        connection.rollback()  # 위에서 읽느라 열린 트랜잭션을 닫아야 아래의 변경이 저장된다
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
engine.dispose()
