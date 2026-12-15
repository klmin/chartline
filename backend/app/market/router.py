from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Chart, Symbol
from app.market.search import SymbolSearch
from app.services.chart import ChartService

router = APIRouter(prefix="/api", tags=["market"])

MAX_SPAN_DAYS = 3660  # 10년(phase1-chart.md 파라미터 상한)
DEFAULT_SPAN_DAYS = 365
# yfinance 코드 표기: 005930.KS, AAPL, BRK-B, CL=F, ^GSPC. 이 밖의 문자는 제공처 URL 로 보내지 않는다
CODE_PATTERN = r"^[A-Za-z0-9.\-=^]{1,20}$"


def symbol_search(request: Request) -> SymbolSearch:
    search: SymbolSearch = request.app.state.symbol_search
    return search


def chart_service(request: Request) -> ChartService:
    service: ChartService = request.app.state.chart_service
    return service


@router.get("/symbols", response_model=list[Symbol])
async def search_symbols(
    request: Request,
    q: Annotated[str, Query(min_length=1, max_length=50, description="종목 이름 또는 코드")],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[Symbol]:
    query = q.strip()
    if not query:
        return []
    return await symbol_search(request).search(query, limit)


@router.get(
    "/symbols/{code}/chart",
    response_model=Chart,
    responses={404: {"description": "종목이 없다"}, 502: {"description": "시세 제공처 장애"}},
)
async def get_chart(
    request: Request,
    code: Annotated[
        str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL, CL=F)")
    ],
    start: Annotated[
        date | None, Query(alias="from", description="시작일(포함). 기본: 끝 1년 전")
    ] = None,
    end: Annotated[date | None, Query(alias="to", description="끝일(포함). 기본: 오늘")] = None,
) -> Chart:
    end = end or date.today()
    start = start or end - timedelta(days=DEFAULT_SPAN_DAYS)
    if start > end:
        raise HTTPException(422, "from 이 to 보다 늦다")
    if (end - start).days > MAX_SPAN_DAYS:
        raise HTTPException(422, "기간은 10년까지다")
    try:
        return await chart_service(request).daily(code.upper(), start, end)
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
