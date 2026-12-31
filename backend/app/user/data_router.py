"""로그인한 사람이 적어 둔 것(ADR 0038). 받은 값은 로그와 오류 응답에 남기지 않는다."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.core.db import DbError
from app.user.auth_router import (
    SESSION_COOKIE,
    RequiredAuth,
    current_user,
    delete_cookie,
    same_origin,
    unavailable,
)
from app.user.private_route import PrivateRoute
from app.user.schemas import BODY_BYTES, Change, Entry, Kind, UserDataEntries, clean
from app.user.sessions import SignedInUser


def require_user(user: Annotated[SignedInUser | None, Depends(current_user)]) -> SignedInUser:
    if user is None:
        raise HTTPException(401, "로그인하지 않았다")
    return user


def same_user(shown: UUID, user: SignedInUser) -> None:
    """화면이 아는 사람과 쿠키의 사람이 같아야 한다. 다른 탭에서 계정을 바꾸면 달라진다"""
    if shown != user.id:
        raise HTTPException(401, "다른 사람으로 로그인했다")


RequiredUser = Annotated[SignedInUser, Depends(require_user)]

router = APIRouter(
    prefix="/api/me",
    tags=["me"],
    route_class=PrivateRoute,
    responses={401: {"description": "로그인하지 않음"}, 503: {"description": "DB 장애"}},
)
OTHER_SITE: dict[int | str, dict[str, Any]] = {403: {"description": "다른 사이트에서 보낸 요청"}}


@router.get("/data", response_model=UserDataEntries)
async def get_data(user: RequiredUser, auth: RequiredAuth) -> JSONResponse:
    """적어 둔 것 모두"""
    try:
        entries = await auth.data.read(user.id)
    except DbError as error:
        raise unavailable(error) from None
    # 저장할 때 검사했다. 상한을 줄여도 예전에 저장한 것을 읽을 수 있게 다시 보지 않는다
    return JSONResponse({kind: entry.model_dump() for kind, entry in entries.items()})


@router.put(
    "/data/{kind}",
    response_model=Entry[Any],
    dependencies=[Depends(same_origin)],
    max_body_size=BODY_BYTES,
    responses={
        **OTHER_SITE,
        409: {"model": Entry[Any], "description": "다른 기기가 먼저 바꿨다. 지금 서버의 값"},
        413: {"description": "너무 큼"},
        422: {"description": "모양이 틀림"},
    },
)
async def put_data(
    kind: Kind, change: Change, user: RequiredUser, auth: RequiredAuth
) -> JSONResponse:
    """읽었던 version 이 그대로일 때만 바꾼다"""
    same_user(change.user_id, user)
    try:
        value = clean(kind, change.value)
    except ValidationError:
        raise HTTPException(422, "모양이 틀렸다") from None
    try:
        saved, entry = await auth.data.save(user.id, kind, value, change.version)
    except DbError as error:
        raise unavailable(error) from None
    return JSONResponse(entry.model_dump(), 200 if saved else 409)


@router.delete("", status_code=204, dependencies=[Depends(same_origin)], responses=OTHER_SITE)
async def delete_me(
    user_id: UUID, user: RequiredUser, auth: RequiredAuth, response: Response
) -> None:
    """chartline 에 둔 것을 모두 지운다. 인증 서버의 계정은 그대로다"""
    same_user(user_id, user)
    try:
        await auth.data.delete_user(user.id)
    except DbError as error:
        raise unavailable(error) from None
    delete_cookie(response, SESSION_COOKIE)
