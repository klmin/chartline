from collections.abc import Callable

import httpx2

from app.market.http import ResilientHttp, RetryPolicy
from app.market.schemas import Symbol

NO_WAIT = RetryPolicy(attempts=3, base_delay=0, max_delay=0)


def http_with(
    handler: Callable[[httpx2.Request], httpx2.Response], name: str = "test"
) -> ResilientHttp:
    client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return ResilientHttp(client, name=name, retry=NO_WAIT)


class FakeSource:
    def __init__(self, symbols: list[Symbol], error: Exception | None = None) -> None:
        self.symbols = symbols
        self.error = error
        self.calls = 0

    async def search(self, query: str, limit: int) -> list[Symbol]:
        self.calls += 1
        if self.error:
            raise self.error
        return [
            s
            for s in self.symbols
            if query.lower() in s.name.lower() or query.lower() in s.code.lower()
        ][:limit]


def stock(code: str, name: str, market: str = "KOSPI") -> Symbol:
    return Symbol(code=code, name=name, market=market, kind="stock")
