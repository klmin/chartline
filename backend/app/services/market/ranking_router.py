from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app.market.http import ProviderError
from app.services.market.korea_breadth import KoreaBreadth
from app.services.market.ranking import (
    MarketKey,
    MarketUnavailableError,
    RankBy,
    Ranking,
    RankingService,
    SymbolProfile,
)
from app.services.params import CODE_PATTERN

router = APIRouter(prefix="/api", tags=["market"])

_FAILED: dict[int | str, dict[str, object]] = {
    502: {"description": "시세 제공처 장애"},
    503: {"description": "국내 자료를 받을 인증키가 없다"},
}


def _service(request: Request) -> RankingService:
    service: RankingService = request.app.state.ranking_service
    return service


def _failure(error: Exception) -> HTTPException:
    if isinstance(error, MarketUnavailableError):
        return HTTPException(503, "국내 자료를 받을 인증키가 없다")
    return HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다")


@router.get("/market/ranking", response_model=Ranking, responses=_FAILED)
async def get_ranking(request: Request, market: MarketKey, by: RankBy) -> Ranking:
    """거래량·거래대금·시가총액 상위 100개(ADR 0042). 미국은 지연 시세이고 거래대금은 어림이다"""
    try:
        return await _service(request).ranking(market, by)
    except (ProviderError, MarketUnavailableError) as error:
        raise _failure(error) from None


@router.get("/market/korea-breadth", response_model=KoreaBreadth, responses=_FAILED)
async def get_korea_breadth(request: Request) -> KoreaBreadth:
    """국내에서 하루에 오른 종목과 내린 종목의 수. 하루 한 번, 다음 영업일 오후에 바뀐다"""
    try:
        return await _service(request).korea_breadth()
    except (ProviderError, MarketUnavailableError) as error:
        raise _failure(error) from None


@router.get(
    "/symbols/{code}/profile",
    response_model=SymbolProfile,
    responses={404: {"description": "국내와 미국의 주식이 아니거나 없는 종목"}, **_FAILED},
)
async def get_profile(
    request: Request,
    code: Annotated[str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL)")],
) -> SymbolProfile:
    """시가총액과 순위, PER, PBR, 상장주식수(ADR 0042). 국내는 PER 과 PBR 이 없다"""
    try:
        profile = await _service(request).profile(code.upper())
    except (ProviderError, MarketUnavailableError) as error:
        raise _failure(error) from None
    if profile is None:
        raise HTTPException(404, "종목을 찾지 못했다")
    return profile
