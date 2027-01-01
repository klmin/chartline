"""로그인 세션. 쿠키에는 무작위 값을, DB 에는 그 해시만 둔다(ADR 0038)."""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import transaction
from app.user.oidc import Identity, LogoutNotice
from app.user.tables import PushSubscription, Session, User

SESSION_LIFETIME = timedelta(days=7)


@dataclass(frozen=True)
class SignedInUser:
    id: UUID
    issuer: str
    subject: str
    nickname: str
    sid: str | None = None  # 인증 서버의 세션


class SessionStore:
    def __init__(
        self, engine: AsyncEngine, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._engine = engine
        self._clock = clock

    async def sign_in(self, identity: Identity, replaces: str | None = None) -> str:
        """쿠키에 넣을 값을 준다. 처음 온 사람이면 만들고, 이 브라우저의 옛 세션(replaces)은 끝낸다"""
        token = secrets.token_urlsafe(32)
        now = self._clock()
        user = insert(User).values(
            # 데이터를 지우고 다시 로그인해도 같은 사람이다. 브라우저에 남은 사본의 주인을 알아본다
            id=uuid5(NAMESPACE_URL, f"{identity.issuer}#{identity.subject}"),
            issuer=identity.issuer,
            subject=identity.subject,
            nickname=identity.nickname,
        )
        async with transaction(self._engine) as connection:
            user_id = await connection.scalar(
                user.on_conflict_do_update(
                    index_elements=[User.issuer, User.subject],
                    set_={"nickname": user.excluded.nickname},
                ).returning(User.id)
            )
            stale = Session.expires_at <= now
            if replaces is not None:
                stale |= Session.token_hash == _hash(replaces)
            await connection.execute(delete(Session).where(stale))
            await connection.execute(
                insert(Session).values(
                    token_hash=_hash(token),
                    user_id=user_id,
                    sid=identity.sid,
                    id_token=identity.id_token,
                    expires_at=now + SESSION_LIFETIME,
                )
            )
        return token

    async def find(self, token: str) -> SignedInUser | None:
        query = (
            select(User.id, User.issuer, User.subject, User.nickname, Session.sid)
            .join(Session, Session.user_id == User.id)
            .where(Session.token_hash == _hash(token), Session.expires_at > self._clock())
        )
        async with transaction(self._engine) as connection:
            row = (await connection.execute(query)).one_or_none()
        return SignedInUser(**row._mapping) if row else None

    async def sign_out(self, token: str) -> str | None:
        """인증 서버에서도 로그아웃할 때 쓸 ID 토큰을 준다"""
        query = (
            delete(Session).where(Session.token_hash == _hash(token)).returning(Session.id_token)
        )
        async with transaction(self._engine) as connection:
            id_token: str | None = await connection.scalar(query)
        return id_token

    async def revoke(self, notice: LogoutNotice) -> None:
        """인증 서버가 끊은 로그인을 끝낸다. 그 로그인으로 켠 알림도 멈춘다"""
        users = select(User.id).where(User.issuer == notice.issuer)
        if notice.subject is not None:
            users = users.where(User.subject == notice.subject)
        async with transaction(self._engine) as connection:
            for table in (Session, PushSubscription):
                query = delete(table).where(table.user_id.in_(users))
                if notice.sid is not None:
                    query = query.where(table.sid == notice.sid)
                await connection.execute(query)


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()
