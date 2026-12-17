from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

SymbolKind = Literal["stock", "etf", "index", "future"]


class Symbol(BaseModel):
    """검색·차트에서 쓰는 종목. code 는 시세 제공처(yfinance) 형식이다: 005930.KS, AAPL, CL=F"""

    model_config = ConfigDict(frozen=True)

    code: str
    name: str
    market: str
    kind: SymbolKind


class Candle(BaseModel):
    """일봉 하나. t 는 거래소 현지 날짜, 가격은 수정주가(분할·배당 반영). 거래량이 없으면 null"""

    model_config = ConfigDict(frozen=True)

    t: date
    o: float
    h: float
    l: float  # noqa: E741 — API 필드 이름(OHLCV 약자)
    c: float
    v: float | None


class Chart(BaseModel):
    symbol: Symbol
    interval: Literal["1d"]
    adjusted: bool
    source: str
    candles: list[Candle]
