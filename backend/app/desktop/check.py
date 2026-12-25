"""묶은 실행 파일의 자가 점검. 네이티브 라이브러리가 빠졌으면 켜지더라도 계산이나 시세에서 실패하므로 직접 불러 본다."""

import logging
import math
from datetime import date, timedelta

from app.analysis import formulas
from app.market.calendar import exchange_zone
from app.market.schemas import Candle
from app.services.chart import compute_indicators, compute_lines
from app.services.schemas import IndicatorRequest, LineRequest

logger = logging.getLogger(__name__)

ALL_INDICATORS = IndicatorRequest(
    ma=(20,), ema=(12,), bb=(20, 2.0), rsi=14, macd=(12, 26, 9), volume_ma=20, stoch=(14, 3, 3)
)


def run_check() -> None:
    from curl_cffi.requests import Session  # 없으면 yfinance 가 조용히 다른 클라이언트를 쓴다

    Session().close()
    exchange_zone("AAPL")  # 윈도우에는 시간대 자료가 없어 tzdata 가 들어 있어야 한다
    first = date(2024, 1, 1)
    days = (first + timedelta(days=k) for k in range(800))
    candles = [_candle(k, day) for k, day in enumerate(days) if day.weekday() < 5]
    indicators = compute_indicators(candles, ALL_INDICATORS, 0).model_dump()
    empty = [name for name, value in indicators.items() if not value]
    for formula in formulas.all_formulas():
        if not compute_lines(candles, LineRequest(formula, formula.resolve())):
            empty.append(formula.name)
    if empty:
        raise RuntimeError(f"값이 나오지 않은 계산: {empty}")
    logger.info("자가 점검 통과")


def _candle(k: int, day: date) -> Candle:
    """오르내리며 상승하는 가짜 봉(눌림목은 상승 추세에서만 값이 나온다)"""
    price = 100 + k / 10 + 10 * math.sin(k / 8 + 3)
    return Candle(t=day, o=price, h=price + 1, l=price - 1, c=price, v=1000)
