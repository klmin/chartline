from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.services.chart.indicator_query import RequestedIndicators
from app.services.chart.minutes import MinuteChart, Minutes, MinuteService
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
    indicators: RequestedIndicators,
    minutes: Annotated[Minutes, Query(description="봉 하나의 길이(분)")] = Minutes.M5,
) -> MinuteChart:
    """최근 분봉 1,000개 남짓과 요청한 지표(ADR 0055). 지표 배열은 bars 와 같은 길이이고 앞부분은 null 일 수 있다"""
    service: MinuteService = request.app.state.minute_service
    try:
        return await service.chart(code.upper(), minutes, indicators)
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
