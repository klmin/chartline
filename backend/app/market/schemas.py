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
