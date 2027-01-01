from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from app.market.http import ProviderError
from app.services.company.earnings_schedule import EarningsSchedule, EarningsScheduleService
from app.services.company.trailing_dividends import TrailingDividends, TrailingDividendService
from app.services.market.quotes import MAX_CODES, QuoteService, SymbolQuotes
from app.services.market.standings import Standings, StandingService
from app.services.market.trends import Trends, TrendService
from app.services.params import parse_codes

router = APIRouter(prefix="/api/market", tags=["market"])


Codes = Annotated[str, Query(max_length=2000, description=f"시세 코드를 쉼표로. {MAX_CODES}개까지")]


@router.get(
    "/quotes",
    response_model=SymbolQuotes,
    responses={502: {"description": "시세 제공처 장애"}},
)
async def get_quotes(request: Request, codes: Codes) -> SymbolQuotes:
    """고른 종목들의 현재값과 전 거래일 대비 등락(관심종목, ADR 0018). 응답은 요청한 순서다"""
    service: QuoteService = request.app.state.quote_service
    try:
        return await service.quotes(parse_codes(codes, MAX_CODES))
    except ProviderError:
        raise HTTPException(502, "시세 제공처에서 받지 못했다. 잠시 뒤 다시 시도한다") from None


@router.get("/trends", response_model=Trends)
async def get_trends(request: Request, codes: Codes) -> Trends:
    """고른 종목들의 최근 한 달 종가(작은 추세선). 받지 못한 종목은 비어 있다. 응답은 요청한 순서다"""
    service: TrendService = request.app.state.trend_service
    return await service.trends(parse_codes(codes, MAX_CODES))


@router.get("/standings", response_model=Standings)
async def get_standings(request: Request, codes: Codes) -> Standings:
    """고른 종목들의 RSI 와 이동평균·52주 최고가까지의 거리. 받지 못한 종목은 null 이다. 응답은 요청한 순서다"""
    service: StandingService = request.app.state.standing_service
    return await service.standings(parse_codes(codes, MAX_CODES))


@router.get("/dividends", response_model=TrailingDividends)
async def get_trailing_dividends(request: Request, codes: Codes) -> TrailingDividends:
    """고른 종목들이 최근 1년에 준 한 주 배당금. 받지 못한 종목은 null 이다. 응답은 요청한 순서다"""
    service: TrailingDividendService = request.app.state.trailing_dividend_service
    return await service.trailing(parse_codes(codes, MAX_CODES))


@router.get("/earnings", response_model=EarningsSchedule)
async def get_earnings_schedule(request: Request, codes: Codes) -> EarningsSchedule:
    """고른 종목들의 다음 실적 발표일. 받지 못한 종목은 failed 다. 응답은 요청한 순서다"""
    service: EarningsScheduleService = request.app.state.earnings_schedule_service
    return await service.schedule(parse_codes(codes, MAX_CODES))
