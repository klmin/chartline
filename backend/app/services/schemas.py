"""차트 API 응답 DTO. 지표 배열은 candles 와 같은 길이·같은 인덱스이고, 값이 없으면 null(NaN 을 넣지 않는다)."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from app.market.schemas import Candle, Symbol

Values = list[float | None]


@dataclass(frozen=True)
class IndicatorRequest:
    """요청한 지표와 파라미터(비우면 계산하지 않는다). 범위 검사는 router 의 파서가 한다"""

    ma: tuple[int, ...] = ()
    ema: tuple[int, ...] = ()
    bb: tuple[int, float] | None = None
    rsi: int | None = None
    macd: tuple[int, int, int] | None = None
    volume_ma: int | None = None

    @property
    def lookback(self) -> int:
        """값이 처음 나오는 데 필요한 봉 수(가장 긴 창)"""
        periods = [*self.ma, *self.ema, self.rsi or 0, self.volume_ma or 0]
        if self.bb:
            periods.append(self.bb[0])
        if self.macd:
            periods.append(self.macd[1] + self.macd[2])
        return max(periods, default=0)

    @property
    def empty(self) -> bool:
        return self.lookback == 0


class BollingerBands(BaseModel):
    period: int
    k: float
    upper: Values
    middle: Values
    lower: Values


class Rsi(BaseModel):
    period: int
    values: Values


class MacdLines(BaseModel):
    fast: int
    slow: int
    signal: int
    macd: Values
    signal_line: Values
    histogram: Values


class Indicators(BaseModel):
    """키는 기간(문자열): ma["20"] 은 20일 이동평균"""

    ma: dict[str, Values] = Field(default_factory=dict)
    ema: dict[str, Values] = Field(default_factory=dict)
    bb: BollingerBands | None = None
    volume_ma: dict[str, Values] = Field(default_factory=dict)
    rsi: Rsi | None = None
    macd: MacdLines | None = None


class Chart(BaseModel):
    symbol: Symbol
    interval: Literal["1d"]
    adjusted: bool
    source: str
    candles: list[Candle]
    indicators: Indicators = Field(default_factory=Indicators)
