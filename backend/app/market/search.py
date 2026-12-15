"""여러 검색 소스를 합친다: 고정 항목 → 국내 종목 마스터 → 해외 검색 순으로, 코드가 같으면 앞의 것을 쓴다."""

import asyncio
import logging

from app.market.port import SymbolSource
from app.market.schemas import Symbol

log = logging.getLogger(__name__)


class SymbolSearch:
    def __init__(self, sources: list[SymbolSource]) -> None:
        self._sources = sources

    async def search(self, query: str, limit: int) -> list[Symbol]:
        results = await asyncio.gather(
            *(source.search(query, limit) for source in self._sources), return_exceptions=True
        )
        merged: dict[str, Symbol] = {}
        for source, result in zip(self._sources, results, strict=True):
            if isinstance(result, BaseException):
                # 소스는 실패를 빈 목록으로 돌려주기로 했지만(port), 하나가 깨져도 나머지 결과는 보여 준다
                log.warning("검색 소스 %s 실패: %r", type(source).__name__, result)
                continue
            for symbol in result:
                merged.setdefault(symbol.code, symbol)
        return list(merged.values())[:limit]
