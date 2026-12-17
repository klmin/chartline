"""차트 조회: 종목 정보 + 일봉(캐시) + 지표.

지표는 요청 기간 앞의 봉을 더 받아(워밍업) 계산한 뒤 요청 기간으로 자른다. 안 하면 앞부분이 비거나,
EMA·Wilder 평활처럼 시작점 영향이 남는 지표가 기준 도구와 어긋난다(phase1-chart.md "지표")."""

import asyncio
from collections.abc import Callable
from datetime import date, timedelta

import numpy as np

from app.analysis import indicators as ind
from app.core.cache import TtlCache
from app.market.port import CandleSource
from app.market.schemas import Candle, Symbol, SymbolKind
from app.market.search import SymbolSearch
from app.services.schemas import (
    BollingerBands,
    Chart,
    IndicatorRequest,
    Indicators,
    MacdLines,
    Rsi,
)

PAST_TTL_SECONDS = 24 * 3600  # 지난 날짜만 든 구간은 바뀌지 않는다
LIVE_TTL_SECONDS = 60  # 오늘 봉은 장중에 바뀐다
NO_INDICATORS = IndicatorRequest()
MIN_WARMUP_BARS = 250  # 기본 지표(EMA26·RSI14·MACD 12·26·9)에 넉넉한 하한
CALENDAR_DAYS_PER_BAR = 1.6  # 주 5일 + 휴장(KRX 는 한 해 약 245거래일 → 1.49)에 여유를 둔다


def warmup_start(start: date, request: IndicatorRequest) -> date:
    """요청 시작일 앞으로 max(지표별 워밍업 봉, 250) 거래일을 더 받는 날짜(달력일로 넉넉히 환산)"""
    if request.empty:
        return start
    bars = max(request.warmup_bars, MIN_WARMUP_BARS)
    return start - timedelta(days=int(bars * CALENDAR_DAYS_PER_BAR) + 10)


def compute_indicators(
    candles: list[Candle], request: IndicatorRequest, keep_from: int
) -> Indicators:
    """candles 전체로 계산하고 keep_from 번째 봉부터 잘라 돌려준다"""
    close = np.array([c.c for c in candles], dtype=np.float64)
    volume = np.array([np.nan if c.v is None else c.v for c in candles], dtype=np.float64)

    def cut(values: ind.Series) -> list[float | None]:
        return ind.to_nullable(values[keep_from:])

    out = Indicators(
        ma={str(n): cut(ind.sma(close, n)) for n in request.ma},
        ema={str(n): cut(ind.ema(close, n)) for n in request.ema},
        volume_ma={str(request.volume_ma): cut(ind.volume_ma(volume, request.volume_ma))}
        if request.volume_ma
        else {},
    )
    if request.bb:
        period, k = request.bb
        bands = ind.bbands(close, period, k)
        out.bb = BollingerBands(
            period=period,
            k=k,
            upper=cut(bands.upper),
            middle=cut(bands.middle),
            lower=cut(bands.lower),
        )
    if request.rsi:
        out.rsi = Rsi(period=request.rsi, values=cut(ind.rsi(close, request.rsi)))
    if request.macd:
        fast, slow, signal = request.macd
        m = ind.macd(close, fast, slow, signal)
        out.macd = MacdLines(
            fast=fast,
            slow=slow,
            signal=signal,
            macd=cut(m.macd),
            signal_line=cut(m.signal),
            histogram=cut(m.histogram),
        )
    return out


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

    async def daily(
        self, code: str, start: date, end: date, request: IndicatorRequest = NO_INDICATORS
    ) -> Chart:
        # 종목 정보(검색 소스)와 시세를 함께 받는다 — 검색이 느려도 시세 대기와 겹친다
        all_candles, symbol = await asyncio.gather(
            self._daily_candles(code, warmup_start(start, request), end), self.symbol(code)
        )
        keep_from = next((i for i, c in enumerate(all_candles) if c.t >= start), len(all_candles))
        return Chart(
            symbol=symbol,
            interval="1d",
            adjusted=True,
            source=self._candles.name,
            candles=all_candles[keep_from:],
            indicators=compute_indicators(all_candles, request, keep_from)
            if not request.empty
            else Indicators(),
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
