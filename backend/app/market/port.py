from typing import Protocol

from app.market.schemas import Symbol


class SymbolSource(Protocol):
    """종목 검색 소스 하나(국내 종목 마스터, 해외 검색, 고정 목록). 실패하면 예외 대신 빈 목록을 돌려준다(ADR 0007)."""

    async def search(self, query: str, limit: int) -> list[Symbol]: ...
