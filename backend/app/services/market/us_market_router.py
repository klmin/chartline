from fastapi import APIRouter, HTTPException, Request

from app.market.http import ProviderError
from app.services.market import sectors
from app.services.market.breadth import BreadthReport, BreadthService
from app.services.market.etfs import EtfGroup, EtfService, GroupKey
from app.services.market.sectors import Leverage, SectorIndexes

router = APIRouter(prefix="/api/market", tags=["market"])
_FAILED: dict[int | str, dict[str, object]] = {502: {"description": "시세 제공처 장애"}}


def _unavailable() -> HTTPException:
    return HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다")


@router.get("/sectors", response_model=SectorIndexes, responses=_FAILED)
async def get_sectors(request: Request) -> SectorIndexes:
    """S&P 500 업종지수 11개의 오늘 등락(ADR 0039)"""
    try:
        return await sectors.sector_indexes(request.app.state.quote_service)
    except ProviderError:
        raise _unavailable() from None


@router.get("/leverage", response_model=Leverage, responses=_FAILED)
async def get_leverage(request: Request) -> Leverage:
    """업종·지수마다 배수별 ETF 와 오늘 등락(ADR 0039)"""
    try:
        return await sectors.leverage(request.app.state.quote_service)
    except ProviderError:
        raise _unavailable() from None


@router.get("/etfs", response_model=EtfGroup)
async def get_etfs(request: Request, group: GroupKey) -> EtfGroup:
    """대표 ETF 한 묶음(ADR 0039). 일봉은 기다리지 않는다. 받지 못한 값은 null 이다"""
    service: EtfService = request.app.state.etf_service
    return await service.group(group)


@router.get("/breadth", response_model=BreadthReport)
async def get_breadth(request: Request) -> BreadthReport:
    """S&P 500 의 시장 폭(ADR 0039). 기다리지 않고 지금 있는 값을 준다"""
    service: BreadthService = request.app.state.breadth_service
    return service.report()
