"""WTI·금·은처럼 코드에 고정해 두는 항목. 선물 연결 시세(ADR 0003), 한글 별칭으로도 찾는다."""

from dataclasses import dataclass

from app.market.matching import normalize, score
from app.market.schemas import Symbol


@dataclass(frozen=True)
class FixedEntry:
    symbol: Symbol
    aliases: tuple[str, ...]


FIXED_ENTRIES: tuple[FixedEntry, ...] = (
    FixedEntry(
        Symbol(code="CL=F", name="WTI 원유", market="NYMEX", kind="future"),
        ("WTI", "원유", "crude oil"),
    ),
    FixedEntry(Symbol(code="GC=F", name="금", market="COMEX", kind="future"), ("gold", "금 선물")),
    FixedEntry(
        Symbol(code="SI=F", name="은", market="COMEX", kind="future"), ("silver", "은 선물")
    ),
)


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
