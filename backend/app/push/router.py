"""이 브라우저로 알림을 받고 끊는다(ADR 0053, 0061)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.db import DbError
from app.push.push import Push
from app.push.store import Topics
from app.push.webpush import Target, decode, is_push_endpoint, read_public_key
from app.user.auth_router import same_origin, unavailable
from app.user.data_router import OTHER_SITE, RequiredUser, same_user
from app.user.private_route import PrivateRoute


def find_push(request: Request) -> Push:
    push: Push | None = request.app.state.push
    if push is None:
        raise HTTPException(404)
    return push


RequiredPush = Annotated[Push, Depends(find_push)]


def _endpoint(url: str) -> str:
    if not is_push_endpoint(url):
        raise ValueError("모르는 푸시 서버")
    return url


def _public_key(text: str) -> str:
    read_public_key(text)
    return text


def _secret(text: str) -> str:
    if len(decode(text)) != 16:
        raise ValueError("16바이트가 아니다")
    return text


Endpoint = Annotated[str, Field(max_length=1000), AfterValidator(_endpoint)]


class PushInfo(BaseModel):
    public_key: str = Field(description="브라우저가 등록할 때 쓰는 서버의 공개키")


class Keys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p256dh: Annotated[str, Field(max_length=100), AfterValidator(_public_key)]
    auth: Annotated[str, Field(max_length=30), AfterValidator(_secret)]


class Chosen(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prices: bool
    schedule: bool


class Subscribe(BaseModel):
    """PushSubscription.toJSON() 의 endpoint 와 keys"""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(description="화면이 아는 사람")
    endpoint: Endpoint
    keys: Keys
    topics: Chosen | None = Field(
        None, description="이 기기로 받을 것. 없으면 전에 고른 것을 두고, 처음이면 가격만"
    )


class Unsubscribe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(max_length=1000)


BODY_BYTES = 4096

router = APIRouter(
    prefix="/api/me/push",
    tags=["me"],
    route_class=PrivateRoute,
    responses={
        401: {"description": "로그인하지 않음"},
        404: {"description": "이 서버는 알림을 보내지 않는다"},
        503: {"description": "DB 장애"},
    },
)


@router.get("", response_model=PushInfo)
async def get_push(push: RequiredPush, _: RequiredUser) -> PushInfo:
    return PushInfo(public_key=push.public_key)


@router.put(
    "",
    status_code=204,
    dependencies=[Depends(same_origin)],
    max_body_size=BODY_BYTES,
    responses=OTHER_SITE,
)
async def put_push(push: RequiredPush, user: RequiredUser, body: Subscribe) -> None:
    """켜거나, 켜 둔 브라우저가 다녀간 것을 알린다"""
    same_user(body.user_id, user)
    try:
        added = await push.store.add(
            user.id,
            user.sid,
            Target(body.endpoint, body.keys.p256dh, body.keys.auth),
            Topics(**body.topics.model_dump()) if body.topics else None,
        )
    except DbError as error:
        raise unavailable(error) from None
    if not added:
        raise HTTPException(401, "로그인이 끝났다")


@router.post(
    "/off",
    status_code=204,
    dependencies=[Depends(same_origin)],
    max_body_size=BODY_BYTES,
    responses=OTHER_SITE,
)
async def turn_off(push: RequiredPush, user: RequiredUser, body: Unsubscribe) -> None:
    """주소가 길고 그 브라우저를 가리키므로 URL 이 아니라 본문으로 받는다"""
    try:
        await push.store.remove(body.endpoint, user.id)
    except DbError as error:
        raise unavailable(error) from None
