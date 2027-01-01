"""원자재·지수·환율처럼 코드에 고정해 두는 항목(시황판 항목은 모두 든다). 한글 이름·별칭으로도 찾는다."""

from dataclasses import dataclass

from app.market.matching import normalize, score
from app.market.schemas import Symbol, SymbolKind


@dataclass(frozen=True)
class FixedEntry:
    symbol: Symbol
    aliases: tuple[str, ...]


def _entry(code: str, name: str, market: str, kind: SymbolKind, *aliases: str) -> FixedEntry:
    return FixedEntry(Symbol(code=code, name=name, market=market, kind=kind), aliases)


FIXED_ENTRIES: tuple[FixedEntry, ...] = (
    _entry("CL=F", "WTI 원유", "NYMEX", "future", "WTI", "원유", "crude oil"),
    _entry("GC=F", "금", "COMEX", "future", "gold", "금 선물"),
    _entry("SI=F", "은", "COMEX", "future", "silver", "은 선물"),
    _entry("HG=F", "구리", "COMEX", "future", "copper", "구리 선물"),
    _entry("BZ=F", "브렌트유", "NYMEX", "future", "brent", "브렌트 원유", "북해산"),
    _entry("NG=F", "천연가스", "NYMEX", "future", "natural gas", "가스"),
    _entry("^GSPC", "S&P 500", "미국", "index", "SP500", "에스앤피"),
    _entry("^IXIC", "나스닥 종합", "미국", "index", "나스닥", "nasdaq"),
    _entry("^NDX", "나스닥 100", "미국", "index", "NDX", "nasdaq 100"),
    _entry(
        "^SOX", "필라델피아 반도체", "미국", "index", "SOX", "미국 반도체 지수", "semiconductor"
    ),
    _entry("^DJI", "다우", "미국", "index", "다우존스", "dow jones", "DJIA"),
    _entry("^RUT", "러셀 2000", "미국", "index", "russell 2000", "중소형주"),
    _entry("^VIX", "VIX", "미국", "index", "변동성 지수"),
    _entry(
        "NQ=F",
        "나스닥 100 선물",
        "CME",
        "future",
        "나스닥 선물",
        "나스닥100 선물",
        "nasdaq futures",
    ),
    _entry("ES=F", "S&P 500 선물", "CME", "future", "SP500 선물", "에스앤피 선물", "s&p futures"),
    _entry("^KS11", "코스피", "KRX", "index", "KOSPI"),
    _entry("^KQ11", "코스닥", "KRX", "index", "KOSDAQ"),
    _entry("^N225", "닛케이 225", "일본", "index", "nikkei", "니케이", "일본 지수"),
    _entry("^HSI", "항셍", "홍콩", "index", "hang seng", "홍콩 지수"),
    _entry("000001.SS", "상하이 종합", "중국", "index", "shanghai", "상해 종합", "중국 지수"),
    _entry("^STOXX50E", "유로스톡스 50", "유럽", "index", "euro stoxx 50", "유럽 지수"),
    _entry("KRW=X", "원/달러", "외환", "currency", "환율", "원달러", "달러 환율", "USD/KRW"),
    _entry(
        "JPYKRW=X", "원/엔 (100엔)", "외환", "currency", "엔화", "엔화 환율", "엔/원", "JPY/KRW"
    ),
    _entry(
        "EURKRW=X",
        "원/유로",
        "외환",
        "currency",
        "유로",
        "유로화",
        "유로 환율",
        "유로/원",
        "EUR/KRW",
    ),
    _entry("JPY=X", "엔/달러", "외환", "currency", "달러/엔", "엔달러", "USD/JPY"),
    _entry("EURUSD=X", "달러/유로", "외환", "currency", "유로/달러", "EUR/USD"),
    _entry("DX-Y.NYB", "달러인덱스", "ICE", "index", "DXY", "dollar index"),
    _entry("^TNX", "미 국채 10년", "미국", "index", "미국채 10년", "미국 국채", "10년물 금리"),
    _entry("^TYX", "미 국채 30년", "미국", "index", "미국채 30년", "30년물 금리"),
    _entry("BTC-USD", "비트코인", "코인", "crypto", "bitcoin", "BTC"),
    _entry("ETH-USD", "이더리움", "코인", "crypto", "ethereum", "ETH"),
    _entry("SOL-USD", "솔라나", "코인", "crypto", "solana", "SOL"),
    _entry("XRP-USD", "리플", "코인", "crypto", "ripple", "XRP", "엑스알피"),
)
FIXED_SYMBOLS = {entry.symbol.code: entry.symbol for entry in FIXED_ENTRIES}
# 이름에 적은 단위로 바꾸려고 제공처의 가격에 곱하는 수. 야후 어댑터가 현재값과 일봉에 똑같이 곱해, 나머지 코드는 몰라도 된다
PRICE_SCALE = {"JPYKRW=X": 100}


class FixedSymbolSource:
    def __init__(self, entries: tuple[FixedEntry, ...] = FIXED_ENTRIES) -> None:
        self._entries = entries

    async def search(self, query: str, limit: int) -> list[Symbol]:
        q = normalize(query)
        ranked = [
            (s, e.symbol)
            for e in self._entries
            if (s := score(q, e.symbol.code, (e.symbol.name, *e.aliases))) > 0
        ]
        ranked.sort(key=lambda item: -item[0])
        return [symbol for _, symbol in ranked[:limit]]
