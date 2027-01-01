"""알림을 받을 기기(ADR 0053)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.user.tables import Base, User


class PushSubscription(Base):
    """브라우저 하나. 주소와 키는 그 브라우저의 푸시 서버가 준 것이다."""

    __tablename__ = "push_subscriptions"

    endpoint: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), index=True)
    p256dh: Mapped[str]
    auth: Mapped[str]
    waiting: Mapped[list[Any]]  # 아직 닿지 않은 가격의 이름표. 여기 있던 것이 닿으면 보낸다
    seen_at: Mapped[datetime] = mapped_column(server_default=func.now())  # 마지막으로 연 때
