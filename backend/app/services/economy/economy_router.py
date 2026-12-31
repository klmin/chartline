from fastapi import APIRouter, Request

from app.services.economy.economy import EconomicCalendar, EconomyService

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/calendar", response_model=EconomicCalendar)
async def get_calendar(request: Request) -> EconomicCalendar:
    """미국 경제 지표의 발표 일정과 최근 값(ADR 0043). 시장 예상치는 없다"""
    service: EconomyService = request.app.state.economy_service
    return await service.current()
