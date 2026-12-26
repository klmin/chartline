"""여러 검색 소스를 합친다: 고정 항목 → 국내 종목 마스터 → 자주 찾는 종목 → 해외 검색 순으로, 코드가 같으면 앞의 것을 쓴다."""

import asyncio
import logging

from app.market.matching import normalize
from app.market.port import SymbolSource
from app.market.schemas import Symbol

log = logging.getLogger(__name__)


SOURCE_TIMEOUT_SECONDS = 3.0  # 자동완성이라 늦은 소스는 기다리지 않고 빼고 답한다


class SymbolSearch:
    def __init__(
        self, sources: list[SymbolSource], *, source_timeout_seconds: float = SOURCE_TIMEOUT_SECONDS
    ) -> None:
        self._sources = sources
        self._timeout = source_timeout_seconds

    async def search(self, query: str, limit: int) -> list[Symbol]:
        results = await asyncio.gather(
            *(
                asyncio.wait_for(source.search(query, limit), self._timeout)
                for source in self._sources
            ),
            return_exceptions=True,
        )
        merged: dict[str, Symbol] = {}
        for source, result in zip(self._sources, results, strict=True):
            if isinstance(result, BaseException):
                # 소스는 실패를 빈 목록으로 돌려주기로 했지만(port), 하나가 깨져도 나머지 결과는 보여 준다
                log.warning("검색 소스 %s 실패: %r", type(source).__name__, result)
                continue
            for symbol in result:
                merged.setdefault(symbol.code, symbol)
        return _rank(normalize(query), list(merged.values()), limit)


def _rank(query: str, symbols: list[Symbol], limit: int) -> list[Symbol]:
    """소스 순서를 지키되 이름이 똑같은 종목을 앞에 둔다("메타"에 메타바이오메드보다 메타). 코드가 똑같은 종목은
    앞으로 옮기지 않고(WTI 는 원유보다 앞선 미국 회사의 코드이기도 하다) 잘릴 때만 끝자리에 남긴다 — 차트가 코드로 이름을 찾는다"""
    ranked = sorted(symbols, key=lambda symbol: normalize(symbol.name) != query)
    kept, cut = ranked[:limit], ranked[limit:]
    exact = next((symbol for symbol in cut if normalize(symbol.code) == query), None)
    return [*kept[:-1], exact] if exact else kept
