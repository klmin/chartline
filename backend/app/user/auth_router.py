"""로그인과 로그아웃(ADR 0038). 로그인을 끈 서버에서는 /me 만 답한다."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, Form, Header, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.core.db import DbError
from app.user.auth import CALLBACK_PATH, Auth
from app.user.oidc import LoginAttempt, OidcError
from app.user.sessions import SESSION_LIFETIME, SignedInUser

logger = logging.getLogger(__name__)

# __Host- 는 이 주소만 만들 수 있는 쿠키다. 다른 klmin.dev 사이트가 바꿔치기하지 못한다
SESSION_COOKIE = "__Host-session"
LOGIN_COOKIE = "__Host-login"
LOGIN_SECONDS = 600


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/auth", tags=["auth"], dependencies=[Depends(no_store)])


class Account(BaseModel):
    nickname: str


class Me(BaseModel):
    login_enabled: bool
    user: Account | None  # 로그인하지 않았으면 null


class LoggedOut(BaseModel):
    redirect_to: str  # 인증 서버에서도 로그아웃하는 주소. 화면이 이리로 옮겨 간다


def find_auth(request: Request) -> Auth | None:
    auth: Auth | None = getattr(request.app.state, "auth", None)
    return auth


def require_auth(auth: Annotated[Auth | None, Depends(find_auth)]) -> Auth:
    if auth is None:
        raise HTTPException(404, "로그인을 쓰지 않는 서버다")
    return auth


RequiredAuth = Annotated[Auth, Depends(require_auth)]
SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE, include_in_schema=False)]


def same_origin(auth: RequiredAuth, origin: Annotated[str | None, Header()] = None) -> None:
    """바꾸는 요청에 건다. 다른 사이트가 로그인한 사람의 브라우저로 보낸 것을 막는다"""
    if origin != auth.public_url:
        raise HTTPException(403, "다른 사이트에서 보낸 요청이다")


async def current_user(
    auth: Annotated[Auth | None, Depends(find_auth)], token: SessionToken = None
) -> SignedInUser | None:
    if auth is None or token is None:
        return None
    try:
        return await auth.sessions.find(token)
    except DbError as error:
        raise unavailable(error) from None


def unavailable(error: DbError) -> HTTPException:
    logger.warning("DB 를 쓰지 못했다: %s", error)
    return HTTPException(503, "잠시 뒤 다시 시도한다")


@router.get("/me", response_model=Me, responses={503: {"description": "DB 장애"}})
async def get_me(
    auth: Annotated[Auth | None, Depends(find_auth)],
    user: Annotated[SignedInUser | None, Depends(current_user)],
) -> Me:
    """로그인한 사람"""
    account = Account(nickname=user.nickname) if user else None
    return Me(login_enabled=auth is not None, user=account)


@router.get("/jwks")
async def get_jwks(auth: RequiredAuth) -> dict[str, Any]:
    """chartline 의 공개키. 인증 서버가 chartline 의 서명을 확인할 때 읽는다"""
    return auth.key.public_jwks()


@router.get("/login", status_code=303, response_class=RedirectResponse)
async def login(auth: RequiredAuth) -> RedirectResponse:
    """인증 서버의 로그인 화면으로 보낸다"""
    attempt = LoginAttempt.new()
    try:
        response = redirect(await auth.oidc.authorization_url(attempt))
    except OidcError as error:
        return failed(auth, error)
    set_cookie(response, LOGIN_COOKIE, attempt.to_cookie(), LOGIN_SECONDS)
    return response


@router.get(
    CALLBACK_PATH.removeprefix(router.prefix), status_code=303, response_class=RedirectResponse
)
async def callback(
    auth: RequiredAuth,
    code: str = "",
    state: str = "",
    pending: Annotated[str, Cookie(alias=LOGIN_COOKIE, include_in_schema=False)] = "",
    previous: SessionToken = None,
) -> RedirectResponse:
    """인증 서버가 로그인한 사람을 돌려보내는 곳"""
    attempt = LoginAttempt.from_cookie(pending)
    if attempt is None or not code or not attempt.matches(state):
        return failed(auth, OidcError("이 브라우저가 시작한 로그인이 아니거나 취소했다"))
    try:
        identity = await auth.oidc.exchange(code, attempt)
        token = await auth.sessions.sign_in(identity, replaces=previous)
    except (OidcError, DbError) as error:
        return failed(auth, error)
    response = redirect(auth.public_url + "/")
    set_cookie(response, SESSION_COOKIE, token, int(SESSION_LIFETIME.total_seconds()))
    delete_cookie(response, LOGIN_COOKIE)
    return response


@router.post("/logout", response_model=LoggedOut, dependencies=[Depends(same_origin)])
async def logout(auth: RequiredAuth, response: Response, token: SessionToken = None) -> LoggedOut:
    home = auth.public_url + "/"
    try:
        id_token = await auth.sessions.sign_out(token) if token else None
    except DbError as error:
        raise unavailable(error) from None
    delete_cookie(response, SESSION_COOKIE)
    if id_token is None:
        return LoggedOut(redirect_to=home)
    try:
        return LoggedOut(redirect_to=await auth.oidc.logout_url(id_token, home))
    except OidcError as error:  # 여기서는 이미 로그아웃했다
        logger.warning("인증 서버에서 로그아웃하지 못했다: %s", error)
        return LoggedOut(redirect_to=home)


@router.post("/backchannel-logout", responses={400: {"description": "믿을 수 없는 알림"}})
async def backchannel_logout(auth: RequiredAuth, logout_token: Annotated[str, Form()]) -> None:
    """인증 서버가 다른 곳에서 끝난 로그인을 알린다. 쿠키가 아니라 서명으로 확인한다"""
    try:
        await auth.sessions.revoke(await auth.oidc.logout_notice(logout_token))
    except OidcError as error:
        logger.warning("로그아웃 알림을 받지 않았다: %s", error)
        raise HTTPException(400, "믿을 수 없는 알림이다") from None
    except DbError as error:
        raise unavailable(error) from None  # 인증 서버가 다시 보낸다


def failed(auth: Auth, error: OidcError | DbError) -> RedirectResponse:
    logger.warning("로그인하지 못했다: %s", error)
    response = redirect(auth.public_url + "/?login=failed")
    delete_cookie(response, LOGIN_COOKIE)
    return response


def redirect(url: str) -> RedirectResponse:
    # 응답을 직접 만들면 no_store 의 헤더가 붙지 않는다
    return RedirectResponse(url, 303, headers={"Cache-Control": "no-store"})


def set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, secure=True, httponly=True, samesite="lax")


def delete_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, secure=True, httponly=True, samesite="lax")
