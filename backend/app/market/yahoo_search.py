"""해외 종목 검색: Yahoo Finance 검색(영문 이름·티커). 비공식 엔드포인트라 실패하면 빈 결과(ADR 0003, 0007)."""

import logging
from typing import Any

from app.core.cache import TtlCache
from app.market.http import ProviderError, ResilientHttp
from app.market.matching import normalize
from app.market.schemas import Symbol, SymbolKind

log = logging.getLogger(__name__)

URL = "https://query2.finance.yahoo.com/v1/finance/search"
KINDS: dict[str, SymbolKind] = {
    "EQUITY": "stock",
    "ETF": "etf",
    "INDEX": "index",
    "FUTURE": "future",
}


def to_symbols(payload: Any) -> list[Symbol]:
    quotes = payload.get("quotes") if isinstance(payload, dict) else None
    symbols: list[Symbol] = []
    for q in quotes or []:
        kind = KINDS.get(str(q.get("quoteType", "")))
        code = q.get("symbol")
        name = q.get("longname") or q.get("shortname")
        if kind and code and name:
            market = str(q.get("exchDisp") or q.get("exchange") or "")
            symbols.append(Symbol(code=str(code), name=str(name), market=market, kind=kind))
    return symbols


class YahooSearchSource:
    def __init__(self, http: ResilientHttp, cache: TtlCache[str, list[Symbol]]) -> None:
        self._http = http
        self._cache = cache

    async def search(self, query: str, limit: int) -> list[Symbol]:
        key = normalize(query)
        cached = self._cache.get(key)
        if cached is None:
            try:
                payload = await self._http.get_json(
                    URL, params={"q": query, "quotesCount": 20, "newsCount": 0, "listsCount": 0}
                )
                cached = to_symbols(payload)
            except ProviderError as error:
                log.warning("해외 종목 검색 실패: %s", error)
                return []  # 실패는 캐시하지 않는다
            self._cache.set(key, cached)
        return cached[:limit]
