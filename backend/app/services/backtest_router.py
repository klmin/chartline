from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.analysis.backtest import Rules
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.router import CODE_PATTERN, date_range
from app.services.backtest import Backtest, BacktestService
from app.services.indicator_params import (
    MAX_LINE_PARAMS_TEXT,
    InvalidIndicatorParam,
    parse_line_params,
)

router = APIRouter(prefix="/api", tags=["backtest"])

DEFAULT_SPAN_DAYS = 5 * 365
DEFAULTS = Rules()


@router.get(
    "/symbols/{code}/backtest",
    response_model=Backtest,
    responses={404: {"description": "종목이 없다"}, 502: {"description": "시세 제공처 장애"}},
)
async def get_backtest(
    request: Request,
    code: Annotated[
        str, Path(pattern=CODE_PATTERN, description="시세 코드(005930.KS, AAPL, CL=F)")
    ],
    start: Annotated[
        date | None, Query(alias="from", description="시작일(포함). 기본: 끝 5년 전")
    ] = None,
    end: Annotated[date | None, Query(alias="to", description="끝일(포함). 기본: 오늘")] = None,
    buy_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="분할매수 파라미터(차트 API 의 buy_params 와 같다)",
        ),
    ] = None,
    take: Annotated[
        float, Query(ge=0.5, le=10, description="익절: 평균단가 위 ATR14 배수")
    ] = DEFAULTS.take,
    max_hold: Annotated[
        int, Query(ge=5, le=250, description="최대 보유 봉. 이 봉의 종가에 판다")
    ] = DEFAULTS.max_hold,
    cost: Annotated[
        float, Query(ge=0, le=0.02, description="살 때와 팔 때 각각의 비용 비율(0.0015 = 0.15%)")
    ] = DEFAULTS.cost,
) -> Backtest:
    """분할매수 가격(split_buy)대로 사고팔았을 때의 과거 결과와 단순 보유 비교(ADR 0013).
    전날 확정된 가격에 다음 날 지정가로 사고, 하루 안의 순서를 모르면 불리한 쪽으로 본다"""
    try:
        line = parse_line_params("split_buy", buy_params)
    except InvalidIndicatorParam as error:
        raise HTTPException(422, str(error)) from None
    today = date.today()
    start, end = date_range(start, min(end or today, today), DEFAULT_SPAN_DAYS)
    service: BacktestService = request.app.state.backtest_service
    try:
        return await service.run(code.upper(), start, end, line, Rules(take, max_hold, cost))
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
