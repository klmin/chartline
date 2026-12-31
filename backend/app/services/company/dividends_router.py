from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.services.chart.chart_router import CODE_PATTERN
from app.services.company.dividends import Dividends, DividendService

router = APIRouter(prefix="/api", tags=["market"])


@router.get(
    "/symbols/{code}/dividends",
    response_model=Dividends,
    responses={404: {"description": "종목이 없다"}, 502: {"description": "시세 제공처 장애"}},
)
async def get_dividends(
    request: Request,
    code: Annotated[str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL)")],
    end: Annotated[date | None, Query(alias="to", description="기본은 오늘")] = None,
) -> Dividends:
    """한 주에 준 배당금을 배당락일 기준으로 모은다. 받을 수 있는 전체 기간이다"""
    service: DividendService = request.app.state.dividend_service
    try:
        return await service.dividends(code.upper(), end or date.today())
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
