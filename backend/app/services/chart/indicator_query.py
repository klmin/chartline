"""지표를 고르는 쿼리. 일봉과 분봉의 API 가 함께 쓴다."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query

from app.services.chart.indicator_params import InvalidIndicatorParam, parse_indicators
from app.services.chart.schemas import IndicatorRequest


def requested_indicators(
    ma: Annotated[
        str | None, Query(max_length=40, description="이동평균 기간들(5,20,60,120)")
    ] = None,
    ema: Annotated[
        str | None, Query(max_length=40, description="지수이동평균 기간들(12,26)")
    ] = None,
    bb: Annotated[
        str | None, Query(max_length=20, description="볼린저밴드 기간,배수(20,2)")
    ] = None,
    rsi: Annotated[int | None, Query(description="RSI 기간(14)")] = None,
    macd: Annotated[
        str | None, Query(max_length=20, description="MACD 빠른,느린,시그널(12,26,9)")
    ] = None,
    volume_ma: Annotated[int | None, Query(description="거래량 이동평균 기간(20)")] = None,
    stoch: Annotated[
        str | None,
        Query(max_length=20, description="Slow 스토캐스틱 %K 기간,%K 평활,%D 기간(14,3,3)"),
    ] = None,
    ichimoku: Annotated[
        str | None,
        Query(max_length=20, description="일목균형표 전환선,기준선,선행스팬 2 기간(9,26,52)"),
    ] = None,
    atr: Annotated[int | None, Query(description="ATR(평균 변동폭) 기간(14)")] = None,
) -> IndicatorRequest:
    try:
        return parse_indicators(
            ma=ma,
            ema=ema,
            bb=bb,
            rsi=rsi,
            macd=macd,
            volume_ma=volume_ma,
            stoch=stoch,
            ichimoku=ichimoku,
            atr=atr,
        )
    except InvalidIndicatorParam as error:
        raise HTTPException(422, str(error)) from None


RequestedIndicators = Annotated[IndicatorRequest, Depends(requested_indicators)]
