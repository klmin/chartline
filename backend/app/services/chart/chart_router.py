from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request

from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Symbol
from app.market.search import SymbolSearch
from app.services.chart.bars import Interval
from app.services.chart.chart import ChartService
from app.services.chart.indicator_params import (
    MAX_LINE_PARAMS_TEXT,
    InvalidIndicatorParam,
    parse_line_option,
)
from app.services.chart.indicator_query import RequestedIndicators
from app.services.chart.schemas import Chart
from app.services.params import CODE_PATTERN, DEFAULT_SPAN_DAYS, date_range

router = APIRouter(prefix="/api", tags=["market"])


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
    indicators: RequestedIndicators,
    start: Annotated[
        date | None, Query(alias="from", description="시작일(포함). 기본: 끝 1년 전")
    ] = None,
    end: Annotated[date | None, Query(alias="to", description="끝일(포함). 기본: 오늘")] = None,
    interval: Annotated[
        Interval,
        Query(
            description="봉: 1d 일, 1w 주(월요일부터), 1mo 월, 1y 년. 주·월·연봉의 날짜는 마지막 거래일"
        ),
    ] = "1d",
    sr: Annotated[bool, Query(description="지지선·저항선(계산식 support_resistance) 켜기")] = False,
    sr_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="지지·저항 파라미터 '이름:값' 쉼표 목록(left:5,right:5,tol:0.5). 이름·범위는 /api/formulas",
        ),
    ] = None,
    buy: Annotated[bool, Query(description="분할매수 가격(계산식 split_buy) 켜기")] = False,
    buy_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="분할매수 파라미터 '이름:값' 쉼표 목록(steps:3,gap:1,ramp:0). 이름·범위는 /api/formulas",
        ),
    ] = None,
    fib: Annotated[bool, Query(description="피보나치 되돌림(계산식 fibonacci) 켜기")] = False,
    fib_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="되돌림 파라미터 '이름:값' 쉼표 목록(lookback:120). 이름·범위는 /api/formulas",
        ),
    ] = None,
    pivot_week: Annotated[
        bool, Query(description="지난주 피벗 포인트(계산식 pivot_week, 파라미터 없음) 켜기")
    ] = False,
    pivot_month: Annotated[
        bool, Query(description="지난달 피벗 포인트(계산식 pivot_month, 파라미터 없음) 켜기")
    ] = False,
    vp: Annotated[bool, Query(description="매물대(계산식 volume_profile) 켜기")] = False,
    vp_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="매물대 파라미터 '이름:값' 쉼표 목록(lookback:120). 이름·범위는 /api/formulas",
        ),
    ] = None,
    pullback: Annotated[bool, Query(description="눌림목 매수(계산식 pullback) 켜기")] = False,
    pullback_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="눌림목 파라미터 '이름:값' 쉼표 목록(fast:20,stop:1.5). 이름·범위는 /api/formulas",
        ),
    ] = None,
    breakout: Annotated[bool, Query(description="돌파 매수(계산식 breakout) 켜기")] = False,
    breakout_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="돌파 파라미터 '이름:값' 쉼표 목록(lookback:20,stop:1.5). 이름·범위는 /api/formulas",
        ),
    ] = None,
    oversold: Annotated[bool, Query(description="과매도 반등 매수(계산식 oversold) 켜기")] = False,
    oversold_params: Annotated[
        str | None,
        Query(
            max_length=MAX_LINE_PARAMS_TEXT,
            description="과매도 반등 파라미터 '이름:값' 쉼표 목록(period:14,level:30). 이름·범위는 /api/formulas",
        ),
    ] = None,
) -> Chart:
    """일봉(또는 일봉을 묶은 주봉·월봉·연봉, 수정주가)과 요청한 지표·금액선. 지표 배열은 candles 와 같은 길이·인덱스이고 앞부분(워밍업 전)은 null.
    지표는 고른 봉으로, 금액선은 늘 일봉으로 계산한다.
    금액선(sr·buy·fib·pivot_week·pivot_month·vp·pullback·breakout·oversold)은 끝일 기준, 장중인 오늘 봉을 뺀 확정된 마지막 봉 시점이다(ADR 0009·0011·0015·0016·0017·0021~0023)"""
    try:
        lines = [
            line
            for option, formula, on, params in (
                ("sr", "support_resistance", sr, sr_params),
                ("buy", "split_buy", buy, buy_params),
                ("fib", "fibonacci", fib, fib_params),
                ("pivot_week", "pivot_week", pivot_week, None),
                ("pivot_month", "pivot_month", pivot_month, None),
                ("vp", "volume_profile", vp, vp_params),
                ("pullback", "pullback", pullback, pullback_params),
                ("breakout", "breakout", breakout, breakout_params),
                ("oversold", "oversold", oversold, oversold_params),
            )
            if (line := parse_line_option(option, formula, on, params))
        ]
    except InvalidIndicatorParam as error:
        raise HTTPException(422, str(error)) from None
    start, end = date_range(start, end or date.today(), DEFAULT_SPAN_DAYS)
    try:
        return await chart_service(request).daily(
            code.upper(), start, end, indicators, lines, interval
        )
    except CandlesNotFoundError:
        raise HTTPException(404, "종목을 찾지 못했다") from None
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None
