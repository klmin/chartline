from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

SymbolKind = Literal["stock", "etf", "index", "future", "currency", "crypto"]
Session = Literal["pre", "regular", "post", "closed"]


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


class Dividend(BaseModel):
    """한 주에 준 배당금(분할 반영, 세전). t 는 배당락일이라 돈을 받는 날보다 앞선다"""

    model_config = ConfigDict(frozen=True)

    t: date
    amount: float


class DailyCandles(BaseModel):
    """일봉과, 제공처가 값 없이 준 평일(휴장일일 수도 있다. 둘 다 날짜 오름차순). missing 인 날은 candles 에 없다.
    amounts 는 봉마다 어림한 거래대금(배당 반영 전 평균 가격 * 거래량)이고 순서가 candles 와 같다. 모르면 비운다.
    dividends 는 배당락일 오름차순이고 candles 를 묶어 만든 주봉·월봉·연봉에는 없다.
    cut 이면 첫 봉 앞에도 시세가 있지만 수정주가를 알 수 없어 뺐다"""

    model_config = ConfigDict(frozen=True)

    candles: list[Candle] = []
    missing: list[date] = []
    amounts: list[float | None] = []
    dividends: list[Dividend] = []
    cut: bool = False


class ExtendedQuote(BaseModel):
    """프리마켓이나 애프터마켓의 마지막 가격. change_rate 는 바로 앞 정규장 종가 대비 비율, at 은 그 5분봉의 시각(UTC)"""

    model_config = ConfigDict(frozen=True)

    price: float
    change_rate: float
    at: datetime


class Quote(BaseModel):
    """현재값(장이 닫혔으면 마지막 값). change_rate 는 전 거래일 종가 대비 비율(0.01 = 1%), at 은 그 값의 시각(UTC).
    session 은 국내와 미국 주식·ETF 에만 있고, 모르면 null 이다. 시간외 가격은 price 에 섞지 않고 extended 에 따로 둔다.
    extended 는 session 이 pre 나 post 일 때만 있다"""

    model_config = ConfigDict(frozen=True)

    code: str
    price: float
    change_rate: float | None
    at: datetime
    session: Session | None = None
    extended: ExtendedQuote | None = None


class YieldCurve(BaseModel):
    """하루의 국채 금리. rates 는 만기(년, 3개월은 0.25) → 금리(%). 제공처가 비워 둔 만기는 없다"""

    model_config = ConfigDict(frozen=True)

    day: date
    rates: dict[float, float]


class MinuteBar(BaseModel):
    """분봉 하나(ADR 0055)"""

    t: datetime = Field(description="봉이 시작한 시각. 거래소의 시차가 붙어 있다")
    o: FiniteFloat
    h: FiniteFloat
    l: FiniteFloat  # noqa: E741
    c: FiniteFloat
    v: FiniteFloat | None = Field(description="모르면 null")


class NextEvents(BaseModel):
    """회사의 다음 일정(ADR 0032, 0058)"""

    model_config = ConfigDict(frozen=True)

    confirmed: list[date] = Field(
        default_factory=list, description="회사가 확정한 다음 실적 발표일. UTC 날짜다"
    )
    ex_dividend: date | None = Field(
        default=None, description="제공처가 아는 마지막 배당락일. 지난 날일 수도 있다"
    )


class Filing(BaseModel):
    """공시 하나(ADR 0050)"""

    day: date = Field(description="접수한 날")
    title: str
    filer: str = Field(description="낸 곳. 회사이거나 주주다")
    url: str = Field(description="원문")


ReportKind = Literal["q1", "half", "q3", "year"]


class Results(BaseModel):
    """한 기간에 번 것. 모르는 값은 None. 은행과 보험처럼 매출이 없는 회사도 있다"""

    model_config = ConfigDict(frozen=True, json_schema_serialization_defaults_required=True)

    revenue: FiniteFloat | None = None
    operating: FiniteFloat | None = None
    net: FiniteFloat | None = None  # 지배주주의 몫. 자회사의 다른 주주 몫을 뺀 것이다


class Statement(BaseModel):
    """정기보고서 하나의 재무제표(ADR 0054). 분기와 반기의 results 는 그해 첫날부터 더한 값이다"""

    model_config = ConfigDict(frozen=True)

    year: int
    kind: ReportKind
    consolidated: bool  # 거짓이면 자회사가 없는 회사의 별도 재무제표
    currency: str
    url: str
    results: Results
    year_ago: Results
    two_years_ago: Results  # 사업보고서에만 있다
    equity: FiniteFloat | None  # 지배주주의 몫
    total_equity: FiniteFloat | None
    liabilities: FiniteFloat | None


class NewsItem(BaseModel):
    """뉴스 검색 결과 하나(ADR 0050)"""

    title: str
    url: str
    at: datetime = Field(description="제공처에 올라온 시각")


class PolicyRate(BaseModel):
    """하루의 연방기금 목표 범위(low~high)와 실제로 거래된 실효금리. 모두 %(ADR 0040)"""

    model_config = ConfigDict(frozen=True)

    day: date
    low: FiniteFloat
    high: FiniteFloat
    effective: FiniteFloat


class PressRelease(BaseModel):
    """연준 보도자료. title 은 영어 원문이다"""

    model_config = ConfigDict(frozen=True)

    title: str
    url: str
    at: datetime


class Stock(BaseModel):
    """순위와 종목 정보에 쓰는 주식 하나. 모르는 값은 None"""

    model_config = ConfigDict(frozen=True)

    code: str
    name: str
    company: str | None = None  # 같으면 한 회사의 다른 종류 주식이다. 시총이 종류마다 따로면 비운다
    price: FiniteFloat
    change_rate: FiniteFloat | None  # 0.01 = 1%
    volume: FiniteFloat
    turnover: FiniteFloat
    market_cap: FiniteFloat | None
    shares: FiniteFloat | None
    per: FiniteFloat | None = None
    pbr: FiniteFloat | None = None
    at: datetime | date  # 날짜뿐이면 하루 한 번 나오는 값이다
