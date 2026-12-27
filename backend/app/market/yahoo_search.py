"""해외 종목 검색: Yahoo Finance 검색(영문 이름·티커). 비공식 엔드포인트라 실패하면 빈 결과(ADR 0003, 0007)."""

import logging
import re
from collections.abc import Callable
from typing import Any

from app.core.cache import TtlCache
from app.market.calendar import is_crypto
from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.matching import normalize
from app.market.schemas import Symbol, SymbolKind
from app.market.threaded import ThreadedCaller
from app.market.yahoo_session import get, read_json, retryable

log = logging.getLogger(__name__)

URL = "https://query2.finance.yahoo.com/v1/finance/search"
KINDS: dict[str, SymbolKind] = {
    "EQUITY": "stock",
    "ETF": "etf",
    "INDEX": "index",
    "FUTURE": "future",
    "CRYPTOCURRENCY": "crypto",
}
SEARCHABLE = re.compile(
    r"[0-9A-Za-z]"
)  # 한글처럼 다른 문자로만 된 검색어는 늘 거절해 보내지 않는다
INVALID_QUERY = "Invalid Search Query"

Fetch = Callable[[str, float], Any]


def fetch_search(query: str, timeout: float) -> Any:
    params = {"q": query, "quotesCount": 20, "newsCount": 0, "listsCount": 0}
    response = get(URL, params, timeout)
    if response.status_code == 400 and INVALID_QUERY in response.text:
        return {"quotes": []}  # 검색할 수 없는 말이다. 장애가 아니다
    return read_json(response)


def to_symbols(payload: Any) -> list[Symbol]:
    quotes = payload.get("quotes") if isinstance(payload, dict) else None
    symbols: list[Symbol] = []
    for q in quotes or []:
        kind = KINDS.get(str(q.get("quoteType", "")))
        code = q.get("symbol")
        name = q.get("longname") or q.get("shortname")
        if kind == "crypto" and not is_crypto(str(code)):
            continue  # 하루의 기준(UTC)과 통화를 아는 것만 받는다
        if kind and code and name:
            market = str(q.get("exchDisp") or q.get("exchange") or "")
            symbols.append(Symbol(code=str(code), name=str(name), market=market, kind=kind))
    return symbols


class YahooSearchSource:
    def __init__(
        self,
        cache: TtlCache[str, list[Symbol]],
        *,
        timeout_seconds: float,
        max_concurrency: int = 4,
        retry: RetryPolicy = DEFAULT_RETRY,
        fetch: Fetch = fetch_search,
    ) -> None:
        self._cache = cache
        self._timeout = timeout_seconds
        self._caller = ThreadedCaller(
            name="yahoo-search",
            timeout_seconds=timeout_seconds,
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=retryable,
        )
        self._fetch = fetch

    async def search(self, query: str, limit: int) -> list[Symbol]:
        if not SEARCHABLE.search(query):
            return []
        key = normalize(query)
        cached = self._cache.get(key)
        if cached is None:
            try:
                cached = await self._caller.run(
                    lambda: to_symbols(self._fetch(query, self._timeout))
                )
            except ProviderError as error:
                log.warning("해외 종목 검색 실패: %s", error)
                return []  # 실패는 캐시하지 않는다
            self._cache.set(key, cached)
        return cached[:limit]

    def close(self) -> None:
        self._caller.close()
