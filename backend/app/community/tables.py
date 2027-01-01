"""글과 댓글(ADR 0049). posts 의 likes·dislikes·comments 는 DB 의 트리거(0003)가 센다.

"내 데이터 지우기"로 댓글과 누른 것이 한꺼번에 지워질 때도 맞아야 해서다."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.user.tables import Base, User


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (Index(None, "symbol", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), index=True)
    title: Mapped[str]
    body: Mapped[str]
    symbol: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    deleted_at: Mapped[datetime | None]  # 댓글이 있어 자리만 남긴 글. 내용은 비운다
    hidden: Mapped[bool] = mapped_column(server_default=false())  # 신고로 가렸다
    likes: Mapped[int] = mapped_column(server_default="0")
    dislikes: Mapped[int] = mapped_column(server_default="0")
    comments: Mapped[int] = mapped_column(server_default="0")
    views: Mapped[int] = mapped_column(server_default="0")


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (Index(None, "post_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey(Post.id, ondelete="CASCADE"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"), index=True)
    body: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    hidden: Mapped[bool] = mapped_column(server_default=false())


class PostVote(Base):
    __tablename__ = "post_votes"
    __table_args__ = (CheckConstraint("value in (1, -1)", name="ck_post_votes_value"),)

    post_id: Mapped[int] = mapped_column(ForeignKey(Post.id, ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(User.id, ondelete="CASCADE"), primary_key=True, index=True
    )
    value: Mapped[int] = mapped_column(SmallInteger)  # 좋아요 1, 싫어요 -1


class Report(Base):
    """글이나 댓글 하나를 가리킨다. 처리한 신고도 남겨 같은 사람이 다시 신고하지 못하게 한다."""

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("user_id", "post_id"),
        UniqueConstraint("user_id", "comment_id"),
        CheckConstraint("num_nonnulls(post_id, comment_id) = 1", name="ck_reports_target"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(User.id, ondelete="CASCADE"))
    post_id: Mapped[int | None] = mapped_column(ForeignKey(Post.id, ondelete="CASCADE"), index=True)
    comment_id: Mapped[int | None] = mapped_column(
        ForeignKey(Comment.id, ondelete="CASCADE"), index=True
    )
    reason: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    handled_at: Mapped[datetime | None]


class WriteBan(Base):
    """쓰기를 막은 사람. 데이터를 지우고 다시 로그인해도 번호가 같으므로(SessionStore.sign_in) users 와 잇지 않아 남는다."""

    __tablename__ = "write_bans"

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
