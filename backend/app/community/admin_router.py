"""신고 처리. 관리자가 아니면 없는 주소로 답한다(ADR 0045, 0049)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.community.moderation import Moderation
from app.community.router import WRITE, CurrentUser, FoundCommunity, Id, Reason, Strict, answering
from app.community.store import Target
from app.user.private_route import PrivateRoute


def require_moderation(community: FoundCommunity, user: CurrentUser) -> Moderation:
    if community is None or not community.admins.include(user):
        raise HTTPException(404)
    return community.moderation


Admin = Annotated[Moderation, Depends(require_moderation)]
router = APIRouter(
    prefix="/api/admin/community", tags=["community-admin"], route_class=PrivateRoute
)


class ReportedItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    target: Target
    id: int
    post_id: int
    title: str  # 댓글이면 달린 글의 제목
    body: str
    nickname: str
    created_at: datetime
    hidden: bool
    banned: bool
    reasons: dict[Reason, int]


class Resolution(Strict):
    remove: bool  # 아니면 되돌린다
    ban: bool = False  # 쓴 사람의 쓰기를 막는다


class Ban(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    nickname: str  # 데이터를 지우고 나갔으면 빈 값
    created_at: datetime


@router.get("/reports", response_model=list[ReportedItem])
async def get_reports(moderation: Admin) -> list[ReportedItem]:
    with answering():
        return [ReportedItem.model_validate(item) for item in await moderation.reported()]


@router.post("/{target}s/{target_id}", status_code=204, **WRITE)
async def resolve(target: Target, target_id: Id, new: Resolution, moderation: Admin) -> None:
    with answering():
        await moderation.resolve(target, target_id, remove=new.remove, ban=new.ban)


@router.get("/bans", response_model=list[Ban])
async def get_bans(moderation: Admin) -> list[Ban]:
    with answering():
        return [Ban.model_validate(row) for row in await moderation.bans()]


@router.delete("/bans/{user_id}", status_code=204, **WRITE)
async def unban(user_id: UUID, moderation: Admin) -> None:
    with answering():
        await moderation.unban(user_id)
