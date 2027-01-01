"""신고를 보고 처리한다. 관리자만 부른다(ADR 0049)."""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Row, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.community.store import REPORTED, TABLE, Target, erase, lock
from app.community.tables import Comment, Post, Report, WriteBan
from app.core.db import transaction
from app.user.tables import User

SHOWN = 100  # 종류마다 한 번에 보이는 수. 처리하면 다음 것이 나온다


@dataclass(frozen=True)
class Reported:
    target: Target
    id: int
    post_id: int
    title: str
    body: str
    nickname: str
    created_at: datetime
    hidden: bool
    banned: bool
    reasons: dict[str, int]


class Moderation:
    def __init__(
        self, engine: AsyncEngine, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._engine = engine
        self._clock = clock

    async def reported(self) -> list[Reported]:
        """처리하지 않은 신고가 있거나 가려진 것. 신고한 사람이 데이터를 지우면 신고 없이 가려져 있을 수 있다"""
        return [item for target in Target for item in await self._reported(target)]

    async def _reported(self, target: Target) -> list[Reported]:
        table, reported = TABLE[target], REPORTED[target]
        open_ids = select(reported).where(reported.is_not(None), Report.handled_at.is_(None))
        query = (
            select(
                table.id,
                Post.id.label("post_id"),
                Post.title,
                table.body,
                table.created_at,
                table.hidden,
                User.nickname,
                WriteBan.user_id.is_not(None).label("banned"),
            )
            .select_from(table)
            .join(User, User.id == table.user_id)
            .outerjoin(WriteBan, WriteBan.user_id == table.user_id)
            .where(table.hidden | table.id.in_(open_ids))
            .order_by(table.id)
            .limit(SHOWN)
        )
        if table is Comment:
            query = query.join(Post, Post.id == Comment.post_id)
        async with transaction(self._engine) as connection:
            rows = (await connection.execute(query)).all()
            counts = await connection.execute(
                select(reported.label("id"), Report.reason, func.count().label("count"))
                .where(reported.in_([row.id for row in rows]), Report.handled_at.is_(None))
                .group_by(reported, Report.reason)
            )
            reasons: defaultdict[int | None, dict[str, int]] = defaultdict(dict)
            for id_, reason, count in counts:
                reasons[id_][reason] = count
        return [Reported(target, reasons=reasons[row.id], **row._mapping) for row in rows]

    async def resolve(self, target: Target, target_id: int, *, remove: bool, ban: bool) -> None:
        """지우거나 되돌린다. ban 이면 쓴 사람의 쓰기도 막는다"""
        table, reported = TABLE[target], REPORTED[target]
        now = self._clock()
        async with transaction(self._engine) as connection:
            author = await lock(connection, target, target_id)
            if ban:
                await connection.execute(
                    insert(WriteBan).values(user_id=author).on_conflict_do_nothing()
                )
            await connection.execute(
                update(Report)
                .where(reported == target_id, Report.handled_at.is_(None))
                .values(handled_at=now)
            )
            if remove:
                await erase(connection, target, target_id, now)
            else:
                await connection.execute(
                    update(table).where(table.id == target_id).values(hidden=False)
                )

    async def bans(self) -> Sequence[Row[UUID, datetime, str]]:
        query = (
            select(
                WriteBan.user_id,
                WriteBan.created_at,
                func.coalesce(User.nickname, literal("")).label("nickname"),
            )
            .outerjoin(User, User.id == WriteBan.user_id)
            .order_by(WriteBan.created_at.desc())
        )
        async with transaction(self._engine) as connection:
            return (await connection.execute(query)).all()

    async def unban(self, user_id: UUID) -> None:
        async with transaction(self._engine) as connection:
            await connection.execute(delete(WriteBan).where(WriteBan.user_id == user_id))
