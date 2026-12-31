from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.analysis.backtest import Rules, can_backtest
from app.analysis.formulas import all_formulas
from app.analysis.formulas.split_buy import SPLIT_BUY
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.services.chart.backtest import Backtest, BacktestService
from app.services.chart.chart_router import CODE_PATTERN, MAX_SPAN_DAYS, date_range
from app.services.chart.indicator_params import (
    MAX_LINE_PARAMS_TEXT,
    InvalidIndicatorParam,
    parse_line_params,
)

router = APIRouter(prefix="/api", tags=["backtest"])

DEFAULT_SPAN_DAYS = 5 * 365
DEFAULTS = Rules()
FORMULAS = [f.name for f in all_formulas() if can_backtest(f)]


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
    formula: Annotated[
        str,
        Query(
            description="split_buy 분할매수, 그 밖은 매매 방식 계산식",
            json_schema_extra={"enum": list(FORMULAS)},
        ),
    ] = SPLIT_BUY.name,
    params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="formula 의 파라미터(이름:값 을 쉼표로 잇는다. 차트 API 와 같다)",
        ),
    ] = None,
    take: Annotated[
        float | None,
        Query(
            ge=0.5,
            le=10,
            description=f"분할매수의 익절: 평균단가 위 ATR14 배수(기본 {DEFAULTS.take}). "
            "매매 방식 계산식은 params 의 reward 로 정하므로 함께 쓸 수 없다",
        ),
    ] = None,
    max_hold: Annotated[
        int, Query(ge=5, le=250, description="최대 보유 봉. 이 봉의 종가에 판다")
    ] = DEFAULTS.max_hold,
    cost: Annotated[
        float, Query(ge=0, le=0.02, description="살 때와 팔 때 각각의 비용 비율(0.0015 = 0.15%)")
    ] = DEFAULTS.cost,
) -> Backtest:
    """계산식의 가격대로 사고팔았을 때의 과거 결과와 단순 보유 비교(ADR 0013, 0024).
    전날 확정된 가격으로 다음 날 사고, 하루 안의 순서를 모르면 불리한 쪽으로 본다.
    매매 방식 계산식은 아무 날이나 샀을 때(any_day)와도 견준다"""
    if formula not in FORMULAS:
        raise HTTPException(422, f"formula: {', '.join(FORMULAS)} 가운데 하나")
    splits = formula == SPLIT_BUY.name
    if take is not None and not splits:
        raise HTTPException(422, "take 는 분할매수(split_buy)에만 쓴다")
    if take is None and splits:
        take = DEFAULTS.take
    try:
        line = parse_line_params(formula, params)
    except InvalidIndicatorParam as error:
        raise HTTPException(422, str(error)) from None
    today = date.today()
    start, end = date_range(start, min(end or today, today), DEFAULT_SPAN_DAYS, MAX_SPAN_DAYS)
    service: BacktestService = request.app.state.backtest_service
    try:
        return await service.run(code.upper(), start, end, line, Rules(take, max_hold, cost))
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
