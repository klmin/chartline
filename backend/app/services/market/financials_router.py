from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app.core.client_ip import ClientIp
from app.market.http import ProviderError
from app.services.company.feeds import DailyLimitError
from app.services.company.feeds_router import FAILED, KOREAN_CODE
from app.services.market.financials import Financials, FinancialsService

router = APIRouter(prefix="/api", tags=["market"])


@router.get("/symbols/{code}/financials", response_model=Financials, responses=FAILED)
async def get_financials(
    request: Request,
    ip: ClientIp,
    code: Annotated[str, Path(pattern=KOREAN_CODE, description="국내 종목(005930.KS)")],
) -> Financials:
    """국내 회사의 매출·영업이익·순이익과 PER·PBR·ROE(ADR 0054)"""
    service: FinancialsService | None = request.app.state.financials_service
    if service is None:
        raise HTTPException(404)
    try:
        found = await service.financials(code, ip or "")
    except DailyLimitError:
        raise HTTPException(429, "오늘은 실적을 더 받을 수 없다") from None
    except ProviderError:
        raise HTTPException(502, "실적을 받지 못했다. 잠시 뒤 다시 시도한다") from None
    if found is None:
        raise HTTPException(404, "정기보고서를 내지 않는 종목이다")
    return found
