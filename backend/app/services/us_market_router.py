from fastapi import APIRouter, HTTPException, Request

from app.market.http import ProviderError
from app.services.breadth import BreadthReport, BreadthService
from app.services.sectors import MarketSectors, SectorService

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get(
    "/sectors",
    response_model=MarketSectors,
    responses={502: {"description": "시세 제공처 장애"}},
)
async def get_sectors(request: Request) -> MarketSectors:
    """미국 업종 ETF 11개의 오늘 등락과 최근 흐름(ADR 0039)"""
    service: SectorService = request.app.state.sector_service
    try:
        return await service.current()
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None


@router.get("/breadth", response_model=BreadthReport)
async def get_breadth(request: Request) -> BreadthReport:
    """S&P 500 의 시장 폭(ADR 0039). 기다리지 않고 지금 있는 값을 준다"""
    service: BreadthService = request.app.state.breadth_service
    return service.report()
