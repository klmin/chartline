"""로그인한 사람이 적어 둔 것을 읽고 쓴다(ADR 0038)."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import DeadlockError, transaction
from app.user.schemas import Entry, Kind
from app.user.tables import User, UserData

NOTHING = Entry[Any](value=None, version=0)


class UserDataStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def read(self, user_id: UUID) -> dict[Kind, Entry[Any]]:
        query = select(UserData.kind, UserData.value, UserData.version).where(
            UserData.user_id == user_id
        )
        async with transaction(self._engine) as connection:
            rows = {row.kind: row for row in await connection.execute(query)}
        return {
            kind: Entry(value=rows[kind].value, version=rows[kind].version)
            if kind in rows
            else NOTHING
            for kind in Kind
        }

    async def save(
        self, user_id: UUID, kind: Kind, value: Any, version: int
    ) -> tuple[bool, Entry[Any]]:
        """version 이 그대로일 때만 바꾼다. 다른 기기가 먼저 바꿨으면 False 와 지금 것을 준다"""
        here = (UserData.user_id == user_id) & (UserData.kind == kind)
        # 읽고 비교한 뒤에 쓰면 그 사이에 바뀐 것을 덮는다. 비교와 쓰기를 한 문장으로 한다
        write = (
            insert(UserData)
            .values(user_id=user_id, kind=kind, value=value, version=1)
            .on_conflict_do_nothing()
            .returning(UserData.version)
            if version == 0
            else update(UserData)
            .where(here, UserData.version == version)
            .values(value=value, version=version + 1)
            .returning(UserData.version)
        )
        async with transaction(self._engine) as connection:
            saved = await connection.scalar(write)
            if saved is not None:
                return True, Entry(value=value, version=saved)
            query = select(UserData.value, UserData.version).where(here)
            row = (await connection.execute(query)).one_or_none()
        return False, Entry(value=row.value, version=row.version) if row else NOTHING

    async def delete_user(self, user_id: UUID) -> None:
        """세션과 적어 둔 것, 쓴 글도 함께 지워진다(ON DELETE CASCADE)"""
        try:
            await self._delete_user(user_id)
        except DeadlockError:  # 함께 누른 글이 많은 두 사람이 동시에 지웠다. 이제 상대가 끝났다
            await self._delete_user(user_id)

    async def _delete_user(self, user_id: UUID) -> None:
        async with transaction(self._engine) as connection:
            await connection.execute(delete(User).where(User.id == user_id))
