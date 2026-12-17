"""차트 조회: 종목 정보 + 일봉(캐시). 3단계에서 워밍업 구간을 더 받아 지표를 계산한 뒤 자른다."""

import asyncio
from collections.abc import Callable
from datetime import date, timedelta

from app.core.cache import TtlCache
from app.market.port import CandleSource
from app.market.schemas import Candle, Chart, Symbol, SymbolKind
from app.market.search import SymbolSearch

PAST_TTL_SECONDS = 24 * 3600  # 지난 날짜만 든 구간은 바뀌지 않는다
LIVE_TTL_SECONDS = 60  # 오늘 봉은 장중에 바뀐다


def guess_kind(code: str) -> SymbolKind:
    """검색 소스가 모르는 코드의 종류를 코드 모양으로 짐작한다(yfinance 표기: CL=F 선물, ^GSPC 지수)"""
    if code.endswith("=F"):
        return "future"
    if code.startswith("^"):
        return "index"
    return "stock"


class ChartService:
    def __init__(
        self,
        candles: CandleSource,
        search: SymbolSearch,
        cache: TtlCache[str, list[Candle]],
        *,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._candles = candles
        self._search = search
        self._cache = cache
        self._today = today

    async def daily(self, code: str, start: date, end: date) -> Chart:
        # 종목 정보(검색 소스)와 시세를 함께 받는다 — 검색이 느려도 시세 대기와 겹친다
        candles, symbol = await asyncio.gather(
            self._daily_candles(code, start, end), self.symbol(code)
        )
        return Chart(
            symbol=symbol,
            interval="1d",
            adjusted=True,
            source=self._candles.name,
            candles=candles,
        )

    async def symbol(self, code: str) -> Symbol:
        """검색 소스에서 같은 코드를 찾고, 없으면(검색 실패 포함) 코드만으로 채운다 — 시세가 있으면 차트는 보여 준다"""
        found = next(
            (
                s
                for s in await self._search.search(code, 10)
                if s.code.casefold() == code.casefold()
            ),
            None,
        )
        return found or Symbol(code=code, name=code, market="", kind=guess_kind(code))

    async def _daily_candles(self, code: str, start: date, end: date) -> list[Candle]:
        # 캐시 키에 제공처·봉 종류·수정주가 여부를 넣는다(AGENTS.md 체크리스트)
        key = f"candles:{self._candles.name}:{code}:1d:adjusted:{start}:{end}"
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        candles = await self._candles.daily(code, start, end)
        if not candles:
            return candles  # 빈 결과는 제공처 장애일 수도 있다(yfinance 가 둘을 같은 예외로 준다) → 캐시하지 않는다
        # 서버 날짜와 거래소 현지 날짜는 하루까지 어긋난다(서버 KST 자정 직후 미국 장은 아직 "어제"). 어제까지 든 구간도 미완성 봉일 수 있다
        ttl = LIVE_TTL_SECONDS if end >= self._today() - timedelta(days=1) else PAST_TTL_SECONDS
        self._cache.set(key, candles, ttl_seconds=ttl)
        return candles
