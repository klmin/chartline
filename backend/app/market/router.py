from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.market.schemas import Symbol
from app.market.search import SymbolSearch

router = APIRouter(prefix="/api", tags=["market"])


def symbol_search(request: Request) -> SymbolSearch:
    search: SymbolSearch = request.app.state.symbol_search
    return search


@router.get("/symbols", response_model=list[Symbol])
async def search_symbols(
    request: Request,
    q: Annotated[str, Query(min_length=1, max_length=50, description="종목 이름 또는 코드")],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[Symbol]:
    query = q.strip()
    if not query:
        return []
    return await symbol_search(request).search(query, limit)
