"""글, 댓글, 좋아요를 읽고 쓴다(ADR 0049)."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, Row, Select, cast, delete, func, select, true, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.community.rules import MEMBER_AGE, REPORTS_TO_HIDE, MissingError, Refusal, RefusedError
from app.community.tables import Comment, Post, PostVote, Report, WriteBan
from app.core.db import transaction
from app.user.tables import User

POPULAR_SPAN = timedelta(days=7)  # 좋아요와 조회수는 이 안의 글만 견준다
VISIBLE = Post.deleted_at.is_(None) & ~Post.hidden


class Sort(StrEnum):
    LATEST = "latest"
    LIKES = "likes"
    VIEWS = "views"


# 지어낸 cursor 의 큰 수와도 견줄 수 있게 번호와 같은 형으로 맞춘다
SORT_COLUMN = {
    Sort.LATEST: cast(Post.id, BigInteger),
    Sort.LIKES: cast(Post.likes, BigInteger),
    Sort.VIEWS: cast(Post.views, BigInteger),
}


class Target(StrEnum):
    POST = "post"
    COMMENT = "comment"


TABLE: dict[Target, type[Post] | type[Comment]] = {Target.POST: Post, Target.COMMENT: Comment}
REPORTED = {Target.POST: Report.post_id, Target.COMMENT: Report.comment_id}


class CommunityStore:
    def __init__(
        self, engine: AsyncEngine, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._engine = engine
        self._clock = clock

    async def posts(
        self, sort: Sort, limit: int, symbol: str | None, after: tuple[int, int] | None
    ) -> Sequence[Row[Any]]:
        """after 는 앞쪽 마지막 글의 (정렬 값, 번호)다. 행의 rank 가 정렬 값이다"""
        rank = SORT_COLUMN[sort]
        query = (
            _with_author(
                select(
                    Post.id,
                    Post.title,
                    Post.symbol,
                    Post.created_at,
                    Post.likes,
                    Post.dislikes,
                    Post.comments,
                    Post.views,
                    rank.label("rank"),
                ),
                Post,
            )
            .where(VISIBLE)
            .order_by(rank.desc(), Post.id.desc())
            .limit(limit)
        )
        if symbol is not None:
            query = query.where(Post.symbol == symbol)
        if sort is not Sort.LATEST:
            query = query.where(Post.created_at > self._clock() - POPULAR_SPAN)
        if after is not None:
            query = query.where(tuple_(rank, Post.id) < after)
        async with transaction(self._engine) as connection:
            return (await connection.execute(query)).all()

    async def post(self, post_id: int, viewer: UUID | None) -> Row[Any]:
        """지우거나 가린 글도 준다. 내용을 감추는 것은 부르는 쪽이 한다"""
        query = _with_author(
            select(Post.__table__, func.coalesce(PostVote.value, 0).label("my_vote")).outerjoin(
                PostVote, (PostVote.post_id == Post.id) & (PostVote.user_id == viewer)
            ),
            Post,
        ).where(Post.id == post_id)
        async with transaction(self._engine) as connection:
            row = (await connection.execute(query)).one_or_none()
        if row is None:
            raise MissingError
        return row

    async def comments(self, post_id: int, limit: int, after: int) -> Sequence[Row[Any]]:
        """오래된 것부터. 가린 글의 댓글은 주지 않는다"""
        query = (
            _with_author(select(Comment.__table__), Comment)
            .join(Post, Post.id == Comment.post_id)
            .where(Comment.post_id == post_id, Comment.id > after, ~Post.hidden)
            .order_by(Comment.id)
            .limit(limit)
        )
        async with transaction(self._engine) as connection:
            return (await connection.execute(query)).all()

    async def write_post(self, user_id: UUID, title: str, body: str, symbol: str | None) -> int:
        async with transaction(self._engine) as connection:
            await self._permit(connection, user_id)
            post_id: int = await _one(
                connection,
                insert(Post)
                .values(user_id=user_id, title=title, body=body, symbol=symbol)
                .returning(Post.id),
            )
        return post_id

    async def write_comment(self, user_id: UUID, post_id: int, body: str) -> int:
        async with transaction(self._engine) as connection:
            await self._permit(connection, user_id)
            await _lock_visible(connection, post_id)
            comment_id: int = await _one(
                connection,
                insert(Comment)
                .values(user_id=user_id, post_id=post_id, body=body)
                .returning(Comment.id),
            )
        return comment_id

    async def vote(self, user_id: UUID, post_id: int, value: int) -> tuple[int, int]:
        """좋아요 1, 싫어요 -1, 취소 0. 바뀐 뒤의 좋아요와 싫어요 수를 준다"""
        mine = (PostVote.post_id == post_id) & (PostVote.user_id == user_id)
        added = insert(PostVote).values(post_id=post_id, user_id=user_id, value=value)
        async with transaction(self._engine) as connection:
            await self._permit(connection, user_id)
            if await _lock_visible(connection, post_id) == user_id:
                raise RefusedError(Refusal.OWN)
            await connection.execute(
                added.on_conflict_do_update(
                    index_elements=[PostVote.post_id, PostVote.user_id], set_={"value": value}
                )
                if value
                else delete(PostVote).where(mine)
            )
            counts = select(Post.likes, Post.dislikes).where(Post.id == post_id)
            row = (await connection.execute(counts)).one()
        return row.likes, row.dislikes

    async def add_view(self, post_id: int) -> bool:
        """보이는 글이 없으면 False"""
        query = (
            update(Post)
            .where(Post.id == post_id, VISIBLE)
            .values(views=Post.views + 1)
            .returning(Post.id)
        )
        async with transaction(self._engine) as connection:
            return await connection.scalar(query) is not None

    async def report(self, user_id: UUID, target: Target, target_id: int, reason: str) -> None:
        """서로 다른 세 사람이 신고하면 가린다. 같은 사람의 두 번째 신고는 세지 않는다"""
        table, reported = TABLE[target], REPORTED[target]
        async with transaction(self._engine) as connection:
            await self._permit(connection, user_id)
            if await lock(connection, target, target_id) == user_id:
                raise RefusedError(Refusal.OWN)
            await connection.execute(
                insert(Report)
                .values({"user_id": user_id, reported.key: target_id, "reason": reason})
                .on_conflict_do_nothing()
            )
            waiting = select(func.count()).where(reported == target_id, Report.handled_at.is_(None))
            if await _one(connection, waiting) >= REPORTS_TO_HIDE:
                await connection.execute(
                    update(table).where(table.id == target_id).values(hidden=True)
                )

    async def remove(self, target: Target, target_id: int, user_id: UUID | None) -> None:
        """user_id 가 쓴 것만 지운다. 관리자는 None 을 주어 무엇이든 지운다"""
        async with transaction(self._engine) as connection:
            author = await lock(connection, target, target_id)
            if user_id not in (None, author):
                raise RefusedError(Refusal.NOT_YOURS)
            await erase(connection, target, target_id, self._clock())

    async def _permit(self, connection: AsyncConnection, user_id: UUID) -> None:
        query = (
            select(User.created_at, WriteBan.user_id.label("banned"))
            .outerjoin(WriteBan, WriteBan.user_id == User.id)
            .where(User.id == user_id)
        )
        user = (await connection.execute(query)).one_or_none()
        if user is not None and user.banned:
            raise RefusedError(Refusal.BANNED)
        if user is None or user.created_at > self._clock() - MEMBER_AGE:
            raise RefusedError(Refusal.TOO_NEW)


async def lock(connection: AsyncConnection, target: Target, target_id: int) -> UUID:
    """지우지 않은 글이나 댓글을 잠그고 쓴 사람을 준다"""
    table = TABLE[target]
    kept = Post.deleted_at.is_(None) if table is Post else true()
    return await _author(
        connection, select(table.user_id).where(table.id == target_id, kept).with_for_update()
    )


async def _lock_visible(connection: AsyncConnection, post_id: int) -> UUID:
    query = select(Post.user_id).where(Post.id == post_id, VISIBLE).with_for_update(key_share=True)
    return await _author(connection, query)


async def _author(connection: AsyncConnection, query: Select[UUID]) -> UUID:
    author = await connection.scalar(query)
    if author is None:
        raise MissingError
    return author


async def erase(connection: AsyncConnection, target: Target, target_id: int, now: datetime) -> None:
    """잠근 뒤에 부른다. 댓글이 달린 글은 내용만 비우고 자리를 남긴다"""
    table = TABLE[target]
    emptied = (
        update(Post)
        .where(Post.id == target_id, Post.comments > 0)
        .values(title="", body="", symbol=None, hidden=False, deleted_at=now)
        .returning(Post.id)
    )
    if target is Target.COMMENT or await connection.scalar(emptied) is None:
        await connection.execute(delete(table).where(table.id == target_id))
    await close_reports(connection, target, target_id, now)


async def close_reports(
    connection: AsyncConnection, target: Target, target_id: int, now: datetime
) -> None:
    """관리자가 보았거나, 쓴 사람이 먼저 지워 볼 것이 없다"""
    await connection.execute(
        update(Report)
        .where(REPORTED[target] == target_id, Report.handled_at.is_(None))
        .values(handled_at=now)
    )


def _with_author(
    query: Select[*tuple[Any, ...]], table: type[Post] | type[Comment]
) -> Select[*tuple[Any, ...]]:
    return query.add_columns(User.id.label("author_id"), User.nickname).join(
        User, User.id == table.user_id
    )


async def _one(connection: AsyncConnection, query: Any) -> Any:
    return (await connection.execute(query)).scalar_one()
