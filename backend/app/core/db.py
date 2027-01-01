import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg.errors import DeadlockDetected
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

STATEMENT_SECONDS = 5
TRANSACTION_SECONDS = 8


class DbError(Exception):
    """DB 를 쓰지 못했다. 원래 오류에는 저장하려던 값이 있을 수 있어 이름만 남긴다."""


class DeadlockError(DbError):
    """다른 트랜잭션과 서로 기다려 DB 가 이쪽을 되돌렸다. 다시 하면 된다."""


def create_db_engine(url: str, max_overflow: int = 10) -> AsyncEngine:
    """처음 쓸 때 접속한다. DB 가 멈춰 있어도 앱은 켜진다. 접속은 5개를 두고 몰리면 max_overflow 개를 더 연다"""
    return create_async_engine(
        url,
        pool_pre_ping=True,
        max_overflow=max_overflow,
        pool_timeout=STATEMENT_SECONDS,
        connect_args={
            "connect_timeout": STATEMENT_SECONDS,
            "options": f"-c statement_timeout={STATEMENT_SECONDS}s",
        },
        hide_parameters=True,
    )


@asynccontextmanager
async def transaction(
    engine: AsyncEngine, seconds: float = TRANSACTION_SECONDS
) -> AsyncIterator[AsyncConnection]:
    try:
        # DB 가 답 없이 멈추면 statement_timeout 이 듣지 않아 여기서도 끊는다
        async with asyncio.timeout(seconds), engine.begin() as connection:
            yield connection
    except (SQLAlchemyError, TimeoutError) as error:
        if isinstance(getattr(error, "orig", None), DeadlockDetected):
            raise DeadlockError(type(error).__name__) from None
        raise DbError(type(error).__name__) from None
