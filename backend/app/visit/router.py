"""방문 신호를 받고(누구나), 통계와 접속 기록을 준다(관리자만). ADR 0045"""

from datetime import date, datetime
from enum import StrEnum
from ipaddress import ip_address
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, IPvAnyAddress

from app.core.db import DbError
from app.services.params import CODE_PATTERN
from app.user.auth_router import current_user, same_origin, unavailable
from app.user.sessions import SignedInUser
from app.visit.store import DAILY_LIMIT, OTHER, Kind, Visit
from app.visit.user_agent import browser_of, device_of, is_bot
from app.visit.visits import Visits

BODY_BYTES = 1024
LOGS_PER_PAGE = 50
UNKNOWN_COUNTRY = "ZZ"  # 로드 밸런서가 모르면 빈 값을 보낸다. CLDR 의 "알 수 없는 지역"

router = APIRouter(tags=["visits"])


class Page(StrEnum):
    """세는 화면. 화면을 더하고 여기에 빠뜨리면 frontend/src/app/admin/names.test.ts 가 실패한다"""

    HOME = "/"
    CHART = "/chart"
    COMPARE = "/compare"
    SECTORS = "/sectors"
    RANKING = "/ranking"
    CALENDAR = "/calendar"
    RISK = "/risk"
    ABOUT = "/about"
    PRIVACY = "/privacy"
    OTHER = OTHER


def _page(path: object) -> Page:
    return next((page for page in Page if page == path), Page.OTHER)


class NewVisit(BaseModel):
    """화면(frontend/src/lib/visits.ts)이 보낸다. 유입은 호스트나 utm_source 만 받는다"""

    model_config = ConfigDict(strict=True, extra="forbid")

    path: Annotated[Page, BeforeValidator(_page)]
    symbol: str | None = Field(None, pattern=CODE_PATTERN)
    source: str | None = Field(None, pattern=r"^[a-z0-9._-]{1,100}$")


class VisitDayCount(BaseModel):
    day: date
    visitors: int
    views: int


class VisitCount(BaseModel):
    key: str
    count: int


class VisitStats(BaseModel):
    visitors: int  # 하루마다 센 방문자의 합
    views: int
    daily_limit: int  # 화면 수가 여기에 닿은 날은 그 뒤를 세지 않았다
    days: list[VisitDayCount]
    top: dict[Kind, list[VisitCount]]  # 나라·기기·브라우저는 방문자, 나머지는 화면을 연 수


class VisitLogEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    at: datetime
    ip: IPvAnyAddress
    path: str
    source: str | None
    country: str
    device: str
    browser: str


class VisitLogPage(BaseModel):
    items: list[VisitLogEntry]
    next_before: int | None  # 다음 쪽을 부를 때의 before. 끝이면 null


def find_visits(request: Request) -> Visits | None:
    visits: Visits | None = getattr(request.app.state, "visits", None)
    return visits


FoundVisits = Annotated[Visits | None, Depends(find_visits)]
CurrentUser = Annotated[SignedInUser | None, Depends(current_user)]


def require_admin(visits: FoundVisits, user: CurrentUser, response: Response) -> Visits:
    """관리자가 아니면 없는 주소로 답한다"""
    no_store = {"Cache-Control": "no-store"}
    if visits is None or not visits.is_admin(user):
        raise HTTPException(404, headers=no_store)
    response.headers.update(no_store)
    return visits


Admin = Annotated[Visits, Depends(require_admin)]


def visitor_ip(request: Request) -> str | None:
    """로드 밸런서가 덮어쓴 X-Forwarded-For 를 uvicorn 이 client 에 넣는다(Dockerfile). 헤더를 직접 읽지 않는다"""
    try:
        return str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        return None


@router.post(
    "/api/visits",
    status_code=204,
    dependencies=[Depends(same_origin)],
    max_body_size=BODY_BYTES,
    responses={403: {"description": "다른 사이트에서 보낸 요청"}, 413: {"description": "너무 큼"}},
)
async def post_visit(
    visit: NewVisit,
    visits: FoundVisits,
    user: CurrentUser,
    ip: Annotated[str | None, Depends(visitor_ip)],
    user_agent: Annotated[str, Header(include_in_schema=False)] = "",
    x_client_region: Annotated[str, Header(include_in_schema=False)] = "",
) -> None:
    """화면을 열었다. 봇과 관리자는 세지 않는다"""
    if visits is None or ip is None or is_bot(user_agent) or visits.is_admin(user):
        return
    known = len(x_client_region) == 2 and x_client_region.isascii() and x_client_region.isalpha()
    try:
        await visits.store.record(
            Visit(
                ip=ip,
                user_agent=user_agent,
                path=visit.path,
                symbol=visit.symbol.upper() if visit.symbol else None,
                source=visit.source,
                country=x_client_region.upper() if known else UNKNOWN_COUNTRY,
                device=device_of(user_agent),
                browser=browser_of(user_agent),
            )
        )
    except DbError as error:
        raise unavailable(error) from None


@router.get("/api/admin/visits", response_model=VisitStats)
async def get_visit_stats(
    visits: Admin, days: Annotated[int, Query(ge=1, le=90)] = 7
) -> VisitStats:
    """오늘까지 days 일의 방문. 하루는 한국 시간으로 나눈다"""
    try:
        stats = await visits.store.stats(days)
    except DbError as error:
        raise unavailable(error) from None
    return VisitStats(
        visitors=sum(visitors for _, visitors, _ in stats.days),
        views=sum(views for *_, views in stats.days),
        daily_limit=DAILY_LIMIT,
        days=[VisitDayCount(day=day, visitors=v, views=w) for day, v, w in stats.days],
        top={
            kind: [VisitCount(key=key, count=count) for key, count in counts]
            for kind, counts in stats.top.items()
        },
    )


@router.get("/api/admin/visit-logs", response_model=VisitLogPage)
async def get_visit_logs(
    visits: Admin, before: Annotated[int | None, Query(ge=1, lt=2**63)] = None
) -> VisitLogPage:
    """접속 기록을 최근 것부터"""
    try:
        rows = list(await visits.store.logs(LOGS_PER_PAGE + 1, before))
    except DbError as error:
        raise unavailable(error) from None
    items = [VisitLogEntry.model_validate(row) for row in rows[:LOGS_PER_PAGE]]
    return VisitLogPage(
        items=items, next_before=items[-1].id if len(rows) > LOGS_PER_PAGE else None
    )
