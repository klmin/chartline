"""차트 API 응답 DTO. 지표 배열은 candles 와 같은 길이·같은 인덱스이고, 값이 없으면 null(NaN 을 넣지 않는다)."""

from dataclasses import dataclass, field
from datetime import date
from math import ceil
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.formulas import BuySource, EntryBasis, Formula, Kind, PivotLevel, ProfileLevel
from app.analysis.indicators import SEED_DECAY
from app.market.schemas import Candle, Dividend, Symbol
from app.services.chart.bars import Interval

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
    stoch: tuple[int, int, int] | None = None
    ichimoku: tuple[int, int, int] | None = None
    atr: int | None = None

    @property
    def stoch_window(self) -> int:
        """%K 창 → 평활 → %D 로 창을 이어 쓴다: 첫 값에 필요한 봉 수"""
        return sum(self.stoch) - 2 if self.stoch else 0

    @property
    def ichimoku_window(self) -> int:
        """가장 긴 선행스팬 창을 기준선 기간 - 1 봉 앞에 그린다: 첫 값에 필요한 봉 수"""
        if self.ichimoku is None:
            return 0
        _, base, span = self.ichimoku
        return span + base - 1

    @property
    def lookback(self) -> int:
        """값이 처음 나오는 데 필요한 봉 수(가장 긴 창)"""
        periods = [
            *self.ma,
            *self.ema,
            self.rsi or 0,
            self.volume_ma or 0,
            self.stoch_window,
            self.ichimoku_window,
            self.atr + 1 if self.atr else 0,  # 첫 봉은 전일 종가가 없다
        ]
        if self.bb:
            periods.append(self.bb[0])
        if self.macd:
            periods.append(self.macd[1] + self.macd[2])
        return max(periods, default=0)

    @property
    def warmup_bars(self) -> int:
        """기준 도구(전체 이력)와 값이 같아지려면 앞에 더 받아야 하는 봉 수.
        SMA·BB·거래량 MA·스토캐스틱·일목균형표는 창만 채우면 정확하다. 지수 평활은 시작점 영향이 (1-a)^k 로만 줄어,
        영향이 e^-SEED_DECAY(≈1e-6) 아래가 되는 k = SEED_DECAY/a 를 받는다. EMA 는 a=2/(n+1), Wilder(RSI·ATR)는 a=1/n"""
        windows = [
            *self.ma,
            self.volume_ma or 0,
            self.bb[0] if self.bb else 0,
            self.stoch_window,
            self.ichimoku_window,
        ]
        emas = [*self.ema, *(self.macd[1:] if self.macd else ())]
        decays = [ceil(SEED_DECAY * (n + 1) / 2) for n in emas]
        decays += [SEED_DECAY * n for n in (self.rsi, self.atr) if n]
        return max([*windows, *decays], default=0)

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


class Atr(BaseModel):
    """하루(봉) 변동폭의 Wilder 평균. 단위는 가격이다"""

    period: int
    values: Values


class MacdLines(BaseModel):
    fast: int
    slow: int
    signal: int
    macd: Values
    signal_line: Values
    histogram: Values


class StochasticLines(BaseModel):
    """Slow 스토캐스틱. period 는 %K 창, smooth 는 %K 평활, signal 은 %D 기간"""

    period: int
    smooth: int
    signal: int
    k: Values
    d: Values


class IchimokuLines(BaseModel):
    """일목균형표(ADR 0030). periods 는 전환선·기준선·선행스팬 2 의 기간이다.

    span_a·span_b 는 displacement 봉 전에 계산한 값을 옮긴 자리에 맞춘 것이고, ahead_a·ahead_b 는 마지막 봉 뒤로
    이어지는 displacement 개다. 후행스팬은 종가를 displacement 봉 앞 자리에 그리면 된다"""

    periods: tuple[int, int, int]
    displacement: int
    conversion: Values
    base: Values
    span_a: Values
    span_b: Values
    ahead_a: Values
    ahead_b: Values


class Indicators(BaseModel):
    """키는 기간(문자열): ma["20"] 은 20일 이동평균. 끈 지표는 빈 객체·null"""

    # 응답 스키마에서 기본값 있는 필드도 늘 오는 값(required)으로 적는다 — 프론트 생성 타입이 optional 이 되지 않게
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    ma: dict[str, Values] = Field(default_factory=dict)
    ema: dict[str, Values] = Field(default_factory=dict)
    bb: BollingerBands | None = None
    volume_ma: dict[str, Values] = Field(default_factory=dict)
    rsi: Rsi | None = None
    macd: MacdLines | None = None
    stoch: StochasticLines | None = None
    ichimoku: IchimokuLines | None = None
    atr: Atr | None = None


@dataclass(frozen=True)
class LineRequest:
    """켤 금액선 계산식과 범위 검사를 마친 파라미터(Formula.resolve 결과)"""

    formula: Formula
    params: dict[str, float] = field(default_factory=dict)


class FormulaRef(BaseModel):
    """금액선의 계산 근거: 계산식 이름·버전·파라미터"""

    name: str
    version: int
    params: dict[str, float]


class BuyStepOut(BaseModel):
    """분할매수 한 차수(ADR 0011). 비중은 금액 기준이고 모든 차수의 합이 1 이다.

    average_price 는 1차부터 이 차수까지 모두 샀을 때의 평균단가(수수료·세금·호가 단위 미반영),
    source 는 가격의 출처(support 지지선, atr ATR 간격으로 채움)다"""

    step: int
    weight: float
    average_price: float
    source: BuySource


class EntryOut(BaseModel):
    """매매 방식 계산식의 매수가 근거(ADR 0021~0023). basis 가 ma 면 period 봉 이동평균, high 면 최근 period 봉의 최고가,
    rsi 면 RSI(period)가 과매도 기준(formula.params 의 level)을 다시 넘는 가격이다"""

    basis: EntryBasis
    period: int


class SwingOut(BaseModel):
    """되돌림 선이 나누는 구간(ADR 0015). 시작점이 도착점보다 앞선 날이고, ratio 0 이 도착점, 1 이 시작점이다.

    truncated 면 시작점이 계산 창의 첫 봉이다. 실제 시작은 더 과거일 수 있고 선이 날마다 움직일 수 있다"""

    ratio: float
    start_date: date
    start_price: float
    end_date: date
    end_price: float
    truncated: bool


class PivotPeriodOut(BaseModel):
    """피벗 포인트를 계산한 끝난 주·달(ADR 0016)과 그 기간의 고가·저가·종가.

    bars 는 계산에 쓴 봉 수다. 휴장이 있거나 제공처가 빠뜨린 날이 있으면 적다"""

    level: PivotLevel
    start_date: date
    end_date: date
    bars: int
    high: float
    low: float
    close: float


class VolumeProfileOut(BaseModel):
    """매물대(ADR 0017). start_date 부터 as_of 까지의 하루 거래량을 그날의 저가~고가에 고르게 나눠 어림한 값이다.

    POC 는 거래가 가장 많았던 가격, VAH·VAL 은 거래의 70% 가 모인 구간의 위·아래 끝,
    value_area_share 는 그 구간에 실제로 든 비율이다.
    shares 는 구간의 최저가 low 부터 최고가 high 까지를 같은 폭으로 나눈 칸마다의 거래량 비율이다(낮은 가격부터, ADR 0019).
    계산이 같은 선 3개에는 level 말고 모두 같은 값이 온다"""

    level: ProfileLevel
    start_date: date
    value_area_share: float
    low: float
    high: float
    shares: list[float]


class PriceLineOut(BaseModel):
    """금액선 하나(수평선). 날짜는 거래소 현지 날짜다. 종류에 해당하지 않는 값은 null 이다.

    as_of 는 계산 기준 봉(장중인 오늘 봉은 빼고 확정된 마지막 봉), valid_from 은 반응이 min_touches 번 쌓인 것이 확정된 봉이다.
    가격은 as_of 까지 묶인 반응 전체의 평균이라 valid_from 날의 선 가격과 다를 수 있다(ADR 0009).
    매수(buy)·손절(stop)선 중 지지선에서 오지 않은 것은 반응 정보가 null 이고 valid_from 이 as_of 와 같다(ADR 0011).
    되돌림(fibonacci)선은 반응 정보가 null 이고 valid_from 이 구간의 도착점 날짜다. 새 고점·저점이 나오면 다시 그린다(ADR 0015).
    피벗 포인트(pivot_point)도 반응 정보가 null 이고, valid_from 은 그 주·달이 끝난 것을 알게 된 날이다(ADR 0016).
    매물대(volume_profile)도 반응 정보가 null 이고, 날마다 다시 계산해 valid_from 이 as_of 와 같다(ADR 0017).
    눌림목(pullback)·돌파(breakout)·과매도 반등(oversold)의 매수·손절·목표(target)선도 반응 정보가 null 이고 valid_from 이 as_of 와 같다(ADR 0021~0023).
    loss_rate 는 손절선의 산 가격(분할매수는 모두 산 평균단가) 대비 손실률(0.08 = 8%), gain_rate 는 목표선의 수익률이다"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    price: float
    kind: Kind
    touches: int | None = None
    first_touch: date | None = None
    last_touch: date | None = None
    valid_from: date
    as_of: date
    close: float = Field(description="as_of 봉의 종가")
    buy: BuyStepOut | None = None
    entry: EntryOut | None = None
    loss_rate: float | None = None
    gain_rate: float | None = None
    quantity_per_loss: float | None = Field(
        default=None,
        description="매수선의 수량. 이 계산식의 매수선을 모두 사서 손절가에 팔면 손실의 합이 1(그 종목의 통화)이다."
        " 손절선이 없거나 손절 폭이 0.0001 보다 좁으면 null",
    )
    swing: SwingOut | None = None
    pivot: PivotPeriodOut | None = None
    profile: VolumeProfileOut | None = None
    formula: FormulaRef


class Turnover(BaseModel):
    """봉마다 어림한 거래대금((고가+저가+종가)÷3 * 거래량, 배당 반영 전 가격). 순서가 candles 와 같다"""

    currency: Literal["KRW", "USD"]
    values: list[float | None]


class YearRange(BaseModel):
    """마지막 봉까지 52주의 최고가·최저가(장중 고가·저가, 수정주가). 같은 가격이면 최근 날짜다.
    from_high·from_low 는 마지막 종가가 그 가격보다 얼마나 떨어져 있는지다(-0.2 = 20% 아래). 가격이 0 이하면 null"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    high: float
    high_date: date
    from_high: float | None
    low: float
    low_date: date
    from_low: float | None


class Chart(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    symbol: Symbol
    interval: Interval
    adjusted: bool
    source: str
    candles: list[Candle]
    missing: list[date] = Field(
        default_factory=list,
        description="요청 기간의 지난 평일 중 제공처가 값 없이 보낸 날(휴장일일 수도 있다). 봉·지표·금액선 계산에서 빠졌다",
    )
    turnover: Turnover | None = Field(
        default=None,
        description="거래대금. 가격 * 거래량이 금액이 아닌 지수·선물·환율과 통화를 모르는 종목은 null",
    )
    dividends: list[Dividend] = Field(
        default_factory=list,
        description="배당락일이 든 봉의 날짜와 한 주 배당금(그 봉에 든 것의 합)",
    )
    year_range: YearRange | None = Field(
        default=None,
        description="52주 최고·최저. 봉 종류와 상관없이 일봉으로 구한다. 받은 봉이 52주를 덮지 못하면 null",
    )
    indicators: Indicators = Field(default_factory=Indicators)
    lines: list[PriceLineOut] = Field(default_factory=list, description="금액선. 끄면 빈 목록")


class FormulaParamOut(BaseModel):
    name: str
    default: float
    min: float
    max: float
    integer: bool
    description: str


class FormulaOut(BaseModel):
    name: str
    version: int
    title: str
    params: list[FormulaParamOut]
