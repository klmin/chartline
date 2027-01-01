from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.services.chart.minutes import MinuteChart, MinuteService, Span
from app.services.params import CODE_PATTERN

router = APIRouter(prefix="/api", tags=["chart"])


@router.get(
    "/symbols/{code}/minutes",
    response_model=MinuteChart,
    responses={404: {"description": "없는 종목"}, 502: {"description": "시세 제공처 장애"}},
)
async def get_minutes(
    request: Request,
    code: Annotated[str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL)")],
    span: Span = Span.DAY,
) -> MinuteChart:
    """최근 하루는 5분봉, 5일은 15분봉, 한 달은 60분봉(ADR 0051)"""
    service: MinuteService = request.app.state.minute_service
    try:
        return await service.chart(code.upper(), span)
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
