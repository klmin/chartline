"""S&P 500 업종지수와 레버리지·인버스 ETF 의 오늘 등락(ADR 0039). 현재값 묶음만 쓴다."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.services.market.quotes import QuoteService

# 야후는 부동산 말고는 업종지수의 지난 봉을 주지 않는다. 오늘 등락만 쓴다
SECTOR_INDEXES = {
    "^SP500-45": "기술",
    "^SP500-50": "커뮤니케이션",
    "^SP500-25": "경기소비재",
    "^SP500-30": "필수소비재",
    "^GSPE": "에너지",
    "^SP500-40": "금융",
    "^SP500-35": "헬스케어",
    "^SP500-20": "산업재",
    "^SP500-15": "소재",
    "^SP500-60": "부동산",
    "^SP500-55": "유틸리티",
}

# 한 줄이 업종·지수 하나다: 이름 | 1배 2배 3배 인버스 인버스2배 인버스3배 | 추종 대상이 다르면 그 설명.
# 배수와 추종 대상을 운용사 자료로 확인한 것만 넣고, 없으면 -
_LEVERAGE = """
    나스닥 100 | QQQ QLD TQQQ PSQ QID SQQQ |
    S&P 500 | SPY SSO UPRO SH SDS SPXU |
    다우존스 30 | DIA DDM UDOW DOG DXD SDOW |
    러셀 2000 | IWM UWM TNA RWM TWM TZA |
    반도체 | SOXX USD SOXL - SSG SOXS | 2배(USD, SSG)는 다우존스 미국 반도체 지수, 나머지는 NYSE 반도체 지수
    기술 | XLK ROM TECL - REW TECS |
    금융 | XLF UYG FAS SEF SKF FAZ |
    바이오 | XBI BIB LABU - BIS LABD | 2배(BIB, BIS)는 나스닥 바이오 지수, 나머지는 S&P 바이오 지수
    에너지 | XLE ERX - - ERY - |
    헬스케어 | XLV RXL CURE - RXD - |
    산업재 | XLI UXI DUSL - SIJ - |
    유틸리티 | XLU UPW UTSL - SDP - |
    소재 | XLB UYM - - SMN - |
    경기소비재 | XLY UCC - - SCC - |
    부동산 | XLRE URE DRN REK SRS DRV |
    금 | GLD UGL - - GLL - | GLD 는 금 현물, 나머지는 금 선물 지수
    은 | SLV AGQ - - ZSL - | SLV 는 은 현물, 나머지는 은 선물 지수
    코스피 200 | 069500.KS 122630.KS - 114800.KS 252670.KS - | 인버스는 코스피 200 선물 지수
    코스닥 150 | 229200.KS 233740.KS - 251340.KS - - | 인버스는 코스닥 150 선물 지수
"""


def _leverage_rows(table: str) -> list[tuple[str, list[str | None], str | None]]:
    rows = []
    for line in table.strip().splitlines():
        name, codes, note = (part.strip() for part in line.split("|"))
        rows.append((name, [None if c == "-" else c for c in codes.split()], note or None))
    return rows


LEVERAGE = _leverage_rows(_LEVERAGE)


class SectorIndex(BaseModel):
    name: str
    change_rate: float | None = Field(description="전 거래일 종가 대비(0.01 = 1%). 모르면 null")


class SectorIndexes(BaseModel):
    """S&P 500 의 11개 업종지수. 많이 오른 순"""

    source: str
    quoted_at: datetime | None = Field(description="change_rate 가운데 가장 최근 시각")
    items: list[SectorIndex]


class LeverageEtf(BaseModel):
    code: str
    change_rate: float | None


class LeverageRow(BaseModel):
    """etfs 는 1배, 2배, 3배, 인버스, 인버스 2배, 인버스 3배 순서다. 상품이 없으면 null"""

    name: str
    note: str | None
    etfs: list[LeverageEtf | None] = Field(min_length=6, max_length=6)


class Leverage(BaseModel):
    source: str
    quoted_at: datetime | None
    rows: list[LeverageRow]


async def sector_indexes(quotes: QuoteService) -> SectorIndexes:
    source, quoted_at, rates = await _changes(quotes, list(SECTOR_INDEXES))
    items = [
        SectorIndex(name=name, change_rate=rates.get(code)) for code, name in SECTOR_INDEXES.items()
    ]
    items.sort(key=lambda i: -2.0 if i.change_rate is None else i.change_rate, reverse=True)
    return SectorIndexes(source=source, quoted_at=quoted_at, items=items)


async def leverage(quotes: QuoteService) -> Leverage:
    codes = [code for _, row, _ in LEVERAGE for code in row if code]
    source, quoted_at, rates = await _changes(quotes, codes)
    rows = [
        LeverageRow(
            name=name,
            note=note,
            etfs=[LeverageEtf(code=c, change_rate=rates.get(c)) if c else None for c in row],
        )
        for name, row, note in LEVERAGE
    ]
    return Leverage(source=source, quoted_at=quoted_at, rows=rows)


async def _changes(
    quotes: QuoteService, codes: list[str]
) -> tuple[str, datetime | None, dict[str, float | None]]:
    result = await quotes.quotes(codes)
    found = {item.code: item.quote for item in result.items if item.quote}
    times = [quote.at for quote in found.values() if isinstance(quote.at, datetime)]
    rates = {code: quote.change_rate for code, quote in found.items()}
    return result.source, max(times, default=None), rates
