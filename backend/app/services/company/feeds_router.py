import re
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response

from app.core.client_ip import ClientIp
from app.market.http import ProviderError
from app.services.company.feeds import (
    DailyLimitError,
    FeedInfo,
    Filings,
    FilingService,
    News,
    NewsService,
    RecentFilings,
)
from app.services.params import CODE_PATTERN, parse_codes

router = APIRouter(prefix="/api", tags=["market"])

KOREAN_CODE = r"^[0-9][0-9A-Z]{5}\.K[SQ]$"
MAX_CODES = 40  # 관심종목의 상한

FAILED: dict[int | str, dict[str, Any]] = {
    404: {"description": "키가 없어 꺼져 있거나 없는 종목"},
    502: {"description": "제공처 장애"},
}


@router.get("/feeds", response_model=FeedInfo)
async def get_feeds(request: Request) -> FeedInfo:
    """켜져 있는 것(ADR 0050)"""
    state = request.app.state
    return FeedInfo(filings=state.filing_service is not None, news=state.news_service is not None)


@router.get("/symbols/{code}/filings", response_model=Filings, responses=FAILED)
async def get_filings(
    request: Request,
    ip: ClientIp,
    code: Annotated[str, Path(pattern=KOREAN_CODE, description="국내 종목(005930.KS)")],
) -> Filings:
    """국내 종목의 최근 공시"""
    service: FilingService | None = request.app.state.filing_service
    if service is None:
        raise HTTPException(404)
    try:
        return await service.filings(code, ip or "")
    except DailyLimitError:
        raise HTTPException(429, "오늘은 공시를 더 받을 수 없다") from None
    except ProviderError:
        raise HTTPException(502, "공시를 받지 못했다. 잠시 뒤 다시 시도한다") from None


@router.get("/market/filings", response_model=RecentFilings, responses={404: FAILED[404]})
async def get_recent_filings(
    request: Request,
    ip: ClientIp,
    codes: Annotated[str, Query(max_length=1000, description="쉼표로 이은 종목 코드")],
) -> RecentFilings:
    """여러 종목의 최근 7일 공시. 국내 종목만 본다"""
    service: FilingService | None = request.app.state.filing_service
    if service is None:
        raise HTTPException(404)
    parsed = parse_codes(codes, MAX_CODES)
    korean = [code for code in parsed if re.fullmatch(KOREAN_CODE, code)]
    return await service.recent(korean, ip or "")


@router.get("/symbols/{code}/news", response_model=News, responses=FAILED)
async def get_news(
    request: Request,
    response: Response,
    ip: ClientIp,
    code: Annotated[str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL)")],
) -> News:
    """종목 이름으로 찾은 뉴스. 서버에 두지 않고 부를 때마다 제공처에 묻는다"""
    service: NewsService | None = request.app.state.news_service
    if service is None:
        raise HTTPException(404)
    response.headers["Cache-Control"] = "no-store"
    try:
        news = await service.news(code.upper(), ip or "")
    except DailyLimitError:
        raise HTTPException(429, "오늘은 뉴스를 더 받을 수 없다") from None
    except ProviderError:
        raise HTTPException(502, "뉴스를 받지 못했다. 잠시 뒤 다시 시도한다") from None
    if news is None:
        raise HTTPException(404, "찾을 수 있는 주식이 아니다")
    return news
