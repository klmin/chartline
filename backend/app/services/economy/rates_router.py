from fastapi import APIRouter, Request

from app.services.economy.rates import FedRates, FedRatesService

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/rates", response_model=FedRates)
async def get_rates(request: Request) -> FedRates:
    """미국 기준금리와 연준 일정(ADR 0040). 확률은 선물 가격으로 직접 계산한 참고값이고 매매 신호가 아니다"""
    service: FedRatesService = request.app.state.fed_rates_service
    return await service.current()
