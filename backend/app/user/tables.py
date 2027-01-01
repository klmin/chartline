"""로그인한 사람과 그가 적어 둔 것(ADR 0038). 스키마를 바꾸면 app/migrations 에 마이그레이션을 더한다."""

from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, MetaData, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    # 제약의 이름을 정해 두어야 나중에 마이그레이션에서 가리킬 수 있다
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        }
    )
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        datetime: DateTime(timezone=True),
        dict[str, Any] | list[Any]: JSONB,
        list[Any]: JSONB,
    }


class User(Base):
    """로그인은 인증 서버가 맡는다. 비밀번호와 이메일을 두지 않는다."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("issuer", "subject"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    issuer: Mapped[str]
    subject: Mapped[str]
    nickname: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Session(Base):
    __tablename__ = "sessions"

    token_hash: Mapped[bytes] = mapped_column(
        primary_key=True
    )  # 쿠키 값의 SHA-256. 원문은 두지 않는다
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), index=True)
    sid: Mapped[str | None] = mapped_column(
        index=True
    )  # 인증 서버의 세션. 로그아웃 알림이 가리킨다
    id_token: Mapped[str]  # 로그아웃할 때 인증 서버에 보낸다
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(index=True)


class UserData(Base):
    """종류(관심종목, 보유 종목 등)마다 JSON 한 건. 모양은 저장하기 전에 검사한다."""

    __tablename__ = "user_data"

    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict[str, Any] | list[Any]]
    version: Mapped[int]  # 다른 기기가 먼저 바꿨는지 본다
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class PushSubscription(Base):
    """알림을 받을 브라우저 하나(ADR 0053). 주소와 키는 그 브라우저의 푸시 서버가 준 것이다."""

    __tablename__ = "push_subscriptions"

    endpoint: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), index=True)
    sid: Mapped[str | None]  # 켠 로그인. 인증 서버가 그 로그인을 끊으면 함께 지운다
    p256dh: Mapped[str]
    auth: Mapped[str]
    waiting: Mapped[list[Any]]  # 아직 닿지 않은 가격의 이름표. 여기 있던 것이 닿으면 보낸다
    # 이 기기로 받을 것(ADR 0061). 배포하는 동안 옛 앱이 적어도 되게 DB 가 기본값을 준다
    prices: Mapped[bool] = mapped_column(server_default=text("true"))
    schedule: Mapped[bool] = mapped_column(server_default=text("false"))
    told: Mapped[list[Any]] = mapped_column(server_default=text("'[]'"))  # 이미 알린 일정의 이름표
    seen_at: Mapped[datetime] = mapped_column(server_default=func.now())  # 마지막으로 연 때
