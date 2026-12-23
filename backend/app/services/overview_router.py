from fastapi import APIRouter, HTTPException, Request

from app.market.http import ProviderError
from app.services.overview import MarketOverview, OverviewService

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get(
    "/overview",
    response_model=MarketOverview,
    responses={502: {"description": "시세 제공처 장애"}},
)
async def get_overview(request: Request) -> MarketOverview:
    """글로벌 시황판. 등락은 제공처가 준 전 거래일 대비 등락률이다(ADR 0012)"""
    service: OverviewService = request.app.state.overview_service
    try:
        return await service.overview()
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
