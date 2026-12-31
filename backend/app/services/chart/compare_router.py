from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from app.market.http import ProviderError
from app.services.chart.chart_router import DEFAULT_SPAN_DAYS, date_range
from app.services.chart.compare import MAX_COMPARED, CompareService, Comparison
from app.services.market.quote_router import parse_codes

router = APIRouter(prefix="/api", tags=["market"])


@router.get(
    "/compare",
    response_model=Comparison,
    responses={502: {"description": "시세 제공처 장애"}},
)
async def get_comparison(
    request: Request,
    codes: Annotated[
        str, Query(max_length=200, description=f"시세 코드를 쉼표로. {MAX_COMPARED}개까지")
    ],
    start: Annotated[
        date | None, Query(alias="from", description="시작일(포함). 기본: 끝 1년 전")
    ] = None,
    end: Annotated[date | None, Query(alias="to", description="끝일(포함). 기본: 오늘")] = None,
) -> Comparison:
    """종목마다 기준일(base_date) 종가 대비 수익률. 기준일은 모든 종목에 봉이 생긴 첫날이다.
    수정주가라 배당을 다시 투자한 것과 같고, 환율은 반영하지 않는다"""
    service: CompareService = request.app.state.compare_service
    start, end = date_range(start, end or date.today(), DEFAULT_SPAN_DAYS)
    try:
        return await service.compare(parse_codes(codes, MAX_COMPARED), start, end)
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
