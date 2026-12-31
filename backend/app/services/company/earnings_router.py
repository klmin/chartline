from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app.market.http import ProviderError
from app.services.chart.chart_router import CODE_PATTERN
from app.services.company.earnings import Earnings, EarningsService

router = APIRouter(prefix="/api", tags=["market"])


@router.get(
    "/symbols/{code}/earnings",
    response_model=Earnings,
    responses={502: {"description": "시세 제공처 장애"}},
)
async def get_earnings(
    request: Request,
    code: Annotated[str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL)")],
) -> Earnings:
    """최근 약 5년 반의 실적 발표일과 다음 발표일. 국내 종목의 잠정 실적은 들어 있지 않다"""
    service: EarningsService = request.app.state.earnings_service
    try:
        return await service.earnings(code.upper())
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
