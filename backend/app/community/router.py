"""글과 댓글(ADR 0049). 읽기는 누구나, 쓰기는 로그인한 사람만 한다."""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Row

from app.community.community import Community
from app.community.rules import (
    Act,
    Body,
    CommentBody,
    MissingError,
    Refusal,
    RefusedError,
    Title,
    shown_name,
)
from app.community.store import Sort, Target
from app.core.client_ip import ClientIp
from app.core.db import DbError
from app.services.params import CODE_PATTERN
from app.user.auth_router import current_user, same_origin, unavailable
from app.user.data_router import RequiredUser, same_user
from app.user.private_route import PrivateRoute
from app.user.sessions import SignedInUser

BODY_BYTES = 64 * 1024  # 5,000자를 모두 \\uXXXX 로 적어도 들어간다
POSTS_PER_PAGE = 20
COMMENTS_PER_PAGE = 100
MAX_ID = 2**63 - 1


class RefusalAnswer(BaseModel):
    detail: Refusal


router = APIRouter(
    prefix="/api/community",
    tags=["community"],
    route_class=PrivateRoute,
    responses={404: {"description": "없음"}, 503: {"description": "DB 장애"}},
)
WRITE: dict[str, Any] = {
    "dependencies": [Depends(same_origin)],
    "max_body_size": BODY_BYTES,
    "responses": {
        401: {"description": "로그인하지 않음"},
        403: {"model": RefusalAnswer, "description": "쓸 수 없음"},
        429: {"model": RefusalAnswer, "description": "너무 자주 씀"},
    },
}


class State(StrEnum):
    VISIBLE = "visible"
    HIDDEN = "hidden"  # 신고로 가렸다
    DELETED = "deleted"


class CommunityInfo(BaseModel):
    enabled: bool
    writable: bool


class Author(BaseModel):
    nickname: str
    hues: tuple[int, int]  # 닉네임이 같은 사람을 가리는 두 색(0~359). 회원번호는 내보내지 않는다


class PostSummary(BaseModel):
    id: int
    title: str
    symbol: str | None
    author: Author
    created_at: datetime
    likes: int
    dislikes: int
    comments: int
    views: int


class PostPage(BaseModel):
    items: list[PostSummary]
    next_cursor: str | None  # 다음 쪽을 부를 때의 cursor. 끝이면 null


class PostDetail(BaseModel):
    id: int
    state: State
    post: PostSummary | None  # 지우거나 가렸으면 null
    body: str
    my_vote: int  # 좋아요 1, 싫어요 -1, 누르지 않았으면 0
    mine: bool
    can_delete: bool


class CommentItem(BaseModel):
    id: int
    author: Author | None  # 가렸으면 null
    body: str | None
    created_at: datetime
    mine: bool
    can_delete: bool


class CommentPage(BaseModel):
    items: list[CommentItem]
    next_after: int | None


class Created(BaseModel):
    id: int


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Signed(Strict):
    user_id: UUID  # 화면에 보이던 사람. 다른 탭에서 계정을 바꿨으면 그 이름으로 하지 않는다


class NewPost(Signed):
    title: Title
    body: Body
    symbol: str | None = Field(None, pattern=CODE_PATTERN)


class NewComment(Signed):
    body: CommentBody


class NewVote(Signed):
    value: Literal[-1, 0, 1]


class Votes(BaseModel):
    likes: int
    dislikes: int
    my_vote: int


class Reason(StrEnum):
    SPAM = "spam"
    ABUSE = "abuse"
    MANIPULATION = "manipulation"  # 매수 권유, 수익 보장, 시세 조종
    PRIVACY = "privacy"
    OTHER = "other"


class NewReport(Signed):
    reason: Reason


def find_community(request: Request) -> Community | None:
    community: Community | None = getattr(request.app.state, "community", None)
    return community


FoundCommunity = Annotated[Community | None, Depends(find_community)]


def require_community(community: FoundCommunity) -> Community:
    if community is None:
        raise HTTPException(404)
    return community


Open = Annotated[Community, Depends(require_community)]


def require_writable(community: Open) -> Community:
    if not community.writable:
        raise HTTPException(403, Refusal.READ_ONLY)
    return community


Writable = Annotated[Community, Depends(require_writable)]
CurrentUser = Annotated[SignedInUser | None, Depends(current_user)]
Id = Annotated[int, Path(ge=1, le=MAX_ID)]


@contextmanager
def answering() -> Iterator[None]:
    """저장소의 오류를 HTTP 답으로 바꾼다"""
    try:
        yield
    except MissingError:
        raise HTTPException(404) from None
    except RefusedError as refused:
        status = 429 if refused.reason is Refusal.TOO_FAST else 403
        raise HTTPException(status, refused.reason) from None
    except DbError as error:
        raise unavailable(error) from None


def _author(row: Row[Any]) -> Author:
    digest = hashlib.sha256(b"community" + row.author_id.bytes).digest()
    hues = int.from_bytes(digest[:4]) % 360, int.from_bytes(digest[4:8]) % 360
    return Author(nickname=shown_name(row.nickname), hues=hues)


def _summary(row: Row[Any]) -> PostSummary:
    return PostSummary(
        id=row.id,
        title=row.title,
        symbol=row.symbol,
        author=_author(row),
        created_at=row.created_at,
        likes=row.likes,
        dislikes=row.dislikes,
        comments=row.comments,
        views=row.views,
    )


@router.get("", response_model=CommunityInfo)
async def get_community(community: FoundCommunity) -> CommunityInfo:
    return CommunityInfo(
        enabled=community is not None, writable=community is not None and community.writable
    )


@router.get("/posts", response_model=PostPage)
async def get_posts(
    community: Open,
    sort: Sort = Sort.LATEST,
    symbol: Annotated[str | None, Query(pattern=CODE_PATTERN)] = None,
    cursor: Annotated[str | None, Query(pattern=r"^\d{1,18}\.\d{1,18}$")] = None,
) -> PostPage:
    """좋아요와 조회수는 최근 7일의 글만 견준다"""
    rank, _, post_id = (cursor or "").partition(".")
    after = (int(rank), int(post_id)) if cursor else None
    with answering():
        rows = await community.store.posts(
            sort, POSTS_PER_PAGE + 1, symbol.upper() if symbol else None, after
        )
    shown = rows[:POSTS_PER_PAGE]
    last = shown[-1] if len(rows) > POSTS_PER_PAGE else None
    return PostPage(
        items=[_summary(row) for row in shown],
        next_cursor=f"{last.rank}.{last.id}" if last else None,
    )


@router.get("/posts/{post_id}", response_model=PostDetail)
async def get_post(post_id: Id, community: Open, user: CurrentUser) -> PostDetail:
    with answering():
        row = await community.store.post(post_id, user.id if user else None)
    state = State.DELETED if row.deleted_at else State.HIDDEN if row.hidden else State.VISIBLE
    visible = state is State.VISIBLE
    mine = user is not None and user.id == row.author_id
    return PostDetail(
        id=row.id,
        state=state,
        post=_summary(row) if visible else None,
        body=row.body if visible else "",
        my_vote=row.my_vote,
        mine=mine,
        can_delete=state is not State.DELETED and (mine or community.admins.include(user)),
    )


@router.get("/posts/{post_id}/comments", response_model=CommentPage)
async def get_comments(
    post_id: Id,
    community: Open,
    user: CurrentUser,
    after: Annotated[int, Query(ge=0, le=MAX_ID)] = 0,
) -> CommentPage:
    with answering():
        rows = await community.store.comments(post_id, COMMENTS_PER_PAGE + 1, after)
    admin = community.admins.include(user)
    items = [
        CommentItem(
            id=row.id,
            author=None if row.hidden else _author(row),
            body=None if row.hidden else row.body,
            created_at=row.created_at,
            mine=(mine := user is not None and user.id == row.author_id),
            can_delete=mine or admin,
        )
        for row in rows[:COMMENTS_PER_PAGE]
    ]
    return CommentPage(
        items=items, next_after=items[-1].id if len(rows) > COMMENTS_PER_PAGE else None
    )


@router.post("/posts", status_code=201, response_model=Created, **WRITE)
async def write_post(new: NewPost, community: Writable, user: RequiredUser) -> Created:
    same_user(new.user_id, user)
    symbol = new.symbol.upper() if new.symbol else None
    with answering(), community.quota.spend(Act.POST, user.id):
        return Created(id=await community.store.write_post(user.id, new.title, new.body, symbol))


@router.post("/posts/{post_id}/comments", status_code=201, response_model=Created, **WRITE)
async def write_comment(
    post_id: Id, new: NewComment, community: Writable, user: RequiredUser
) -> Created:
    same_user(new.user_id, user)
    with answering(), community.quota.spend(Act.COMMENT, user.id):
        return Created(id=await community.store.write_comment(user.id, post_id, new.body))


@router.put("/posts/{post_id}/vote", response_model=Votes, **WRITE)
async def vote(post_id: Id, new: NewVote, community: Writable, user: RequiredUser) -> Votes:
    same_user(new.user_id, user)
    with answering(), community.quota.spend(Act.VOTE, user.id):
        likes, dislikes = await community.store.vote(user.id, post_id, new.value)
    return Votes(likes=likes, dislikes=dislikes, my_vote=new.value)


@router.post("/posts/{post_id}/view", status_code=204, dependencies=[Depends(same_origin)])
async def view_post(post_id: Id, community: Open, ip: ClientIp) -> None:
    """글을 열었다. 같은 IP 는 하루 한 번만 센다"""
    if ip is None or not community.views.is_new(ip, post_id):
        return
    counted = False
    try:
        with answering():
            counted = await community.store.add_view(post_id)
    finally:
        if not counted:
            community.views.forget(ip, post_id)


@router.post("/{target}s/{target_id}/reports", status_code=204, **WRITE)
async def report(
    target: Target, target_id: Id, new: NewReport, community: Open, user: RequiredUser
) -> None:
    """읽기만 될 때도 신고는 받는다"""
    same_user(new.user_id, user)
    with answering(), community.quota.spend(Act.REPORT, user.id):
        await community.store.report(user.id, target, target_id, new.reason)


@router.delete("/{target}s/{target_id}", status_code=204, **WRITE)
async def remove(
    target: Target, target_id: Id, user_id: UUID, community: Open, user: RequiredUser
) -> None:
    """쓴 사람과 관리자만 지운다. user_id 는 화면에 보이던 사람"""
    same_user(user_id, user)
    author = None if community.admins.include(user) else user.id
    with answering():
        await community.store.remove(target, target_id, author)
