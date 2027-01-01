"""차트 조회: 종목 정보 + 일봉(캐시) + 지표.

지표는 요청 기간 앞의 봉을 더 받아(워밍업) 계산한 뒤 요청 기간으로 자른다. 안 하면 앞부분이 비거나,
EMA·Wilder 평활처럼 시작점 영향이 남는 지표가 기준 도구와 어긋난다(phase1-chart.md "지표")."""

import asyncio
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from hashlib import blake2b
from typing import Literal

import numpy as np

from app.analysis import indicators as ind
from app.analysis.formulas import Ohlcv
from app.analysis.position import quantities_per_loss
from app.core.cache import TtlCache
from app.market.calendar import exchange_today, is_crypto
from app.market.port import CandleSource
from app.market.schemas import Candle, DailyCandles, MinuteBar, Symbol, SymbolKind
from app.market.search import SymbolSearch
from app.services.chart.bars import TRADING_DAYS, Interval, dividends_by_bar, period_start, resample
from app.services.chart.schemas import (
    Atr,
    BollingerBands,
    BuyStepOut,
    Chart,
    EntryOut,
    FormulaRef,
    IchimokuLines,
    IndicatorRequest,
    Indicators,
    LineRequest,
    MacdLines,
    PivotPeriodOut,
    PriceLineOut,
    Rsi,
    StochasticLines,
    SwingOut,
    Turnover,
    VolumeProfileOut,
    YearRange,
)

PAST_TTL_SECONDS = 24 * 3600  # 지난 날짜만 든 구간은 바뀌지 않는다
LIVE_TTL_SECONDS = 60  # 오늘 봉은 장중에 바뀐다
NO_INDICATORS = IndicatorRequest()
MIN_WARMUP_BARS = 250  # 기본 지표(EMA26·RSI14·MACD 12·26·9)에 넉넉한 하한
YEAR = timedelta(weeks=52)
EARLIEST = date(1900, 1, 1)
# 화면이 전체 기간을 뜻하며 보내는 시작일. 봉 종류나 지표를 바꿔도 받은 일봉을 다시 쓰도록 늘 같은 날부터 받는다
ALL_HISTORY = date(1970, 1, 1)
CALENDAR_DAYS_PER_BAR = 1.6  # 주 5일 + 휴장(KRX 는 한 해 약 245거래일 → 1.49)에 여유를 둔다


def warmup_start(start: date, request: IndicatorRequest, interval: Interval = "1d") -> date:
    """요청 시작일이 든 봉의 앞으로 max(지표별 워밍업 봉, 250)개를 더 받는 날짜(달력일로 넉넉히 환산)"""
    if start <= ALL_HISTORY:
        return EARLIEST
    first = period_start(start, interval)
    if request.empty:
        return first
    bars = max(request.warmup_bars, MIN_WARMUP_BARS) * TRADING_DAYS[interval]
    # 월봉·연봉은 수십 년을 거슬러 date 범위를 벗어날 수 있다. 1900년 앞의 일봉은 없다
    return first - min(to_calendar_days(bars), first - EARLIEST)


def to_calendar_days(bars: int) -> timedelta:
    return timedelta(days=int(bars * CALENDAR_DAYS_PER_BAR) + 10)


def lines_start(end: date, request: LineRequest) -> date:
    """금액선 계산에 쓰는 첫 날짜: 끝일 앞으로 계산식이 요구하는 봉 수(Formula.history_bars)만큼의 거래일.
    요청 시작일과 상관없이 끝일로만 정한다 — 화면 기간을 바꿔도 같은 끝일이면 같은 선이 나온다"""
    return end - to_calendar_days(request.formula.history_bars(request.params))


CURRENCIES: dict[str, Literal["KRW", "USD"]] = {
    "KS": "KRW",
    "KQ": "KRW",
    "": "USD",
    "KRW": "KRW",
    "USD": "USD",
}


def to_turnover(symbol: Symbol, amounts: list[float | None]) -> Turnover | None:
    """통화는 주식이면 시세 코드의 거래소 접미사로(없으면 미국), 코인이면 짝지은 통화로(BTC-USD) 안다"""
    separator = "-" if symbol.kind == "crypto" else "."
    currency = CURRENCIES.get(symbol.code.partition(separator)[2].upper())
    if symbol.kind not in ("stock", "etf", "crypto") or currency is None or not amounts:
        return None
    return Turnover(currency=currency, values=[None if a is None else round(a, 2) for a in amounts])


def to_year_range(daily: DailyCandles, fetched_from: date) -> YearRange | None:
    """fetched_from 은 봉을 달라고 한 첫날이다. 52주 안에 상장한 종목은 상장일부터 구한다"""
    candles = daily.candles
    if not candles:
        return None
    last = candles[-1]
    start = last.t - YEAR
    if fetched_from > start or (daily.cut and candles[0].t > start):
        return None
    year = [c for c in candles if c.t > start]
    high = max(year, key=lambda c: (c.h, c.t))
    low = min(reversed(year), key=lambda c: c.l)

    def distance(price: float) -> float | None:
        return round(last.c / price - 1, 6) if price > 0 else None

    return YearRange(
        high=high.h,
        high_date=high.t,
        from_high=distance(high.h),
        low=low.l,
        low_date=low.t,
        from_low=distance(low.l),
    )


def to_ohlcv(candles: list[Candle]) -> Ohlcv:
    def column(values: list[float | None]) -> ind.Series:
        return np.array([np.nan if v is None else v for v in values], dtype=np.float64)

    return Ohlcv(
        column([c.o for c in candles]),
        column([c.h for c in candles]),
        column([c.l for c in candles]),
        column([c.c for c in candles]),
        column([c.v for c in candles]),
        np.array([c.t for c in candles], dtype="datetime64[D]"),
    )


def compute_lines(candles: list[Candle], request: LineRequest) -> list[PriceLineOut]:
    """candles(날짜 오름차순, 확정된 봉만)의 마지막 봉 시점 금액선. 봉 번호를 날짜로 바꾸고 근거를 붙인다"""
    if not candles:
        return []
    formula = request.formula
    ref = FormulaRef(name=formula.name, version=formula.version, params=request.params)

    def day(bar: int | None) -> date | None:
        return None if bar is None else candles[bar].t

    lines = formula.compute(to_ohlcv(candles), request.params)
    return [
        PriceLineOut(
            price=round(line.price, 6),
            kind=line.kind,
            touches=line.touches,
            first_touch=day(line.first_touch),
            last_touch=day(line.last_touch),
            valid_from=candles[line.valid_from].t,
            as_of=candles[-1].t,
            close=candles[-1].c,
            buy=line.buy
            and BuyStepOut(
                step=line.buy.step,
                weight=round(line.buy.weight, 6),
                average_price=round(line.buy.average_price, 6),
                source=line.buy.source,
            ),
            entry=line.entry and EntryOut(basis=line.entry.basis, period=line.entry.period),
            loss_rate=None if line.loss_rate is None else round(line.loss_rate, 6),
            gain_rate=None if line.gain_rate is None else round(line.gain_rate, 6),
            quantity_per_loss=quantity,
            swing=line.swing
            and SwingOut(
                ratio=line.swing.ratio,
                start_date=candles[line.swing.start].t,
                start_price=round(line.swing.start_price, 6),
                end_date=candles[line.swing.end].t,
                end_price=round(line.swing.end_price, 6),
                truncated=line.swing.truncated,
            ),
            pivot=line.pivot
            and PivotPeriodOut(
                level=line.pivot.level,
                start_date=candles[line.pivot.start].t,
                end_date=candles[line.pivot.end].t,
                bars=line.pivot.bars,
                high=round(line.pivot.high, 6),
                low=round(line.pivot.low, 6),
                close=round(line.pivot.close, 6),
            ),
            profile=line.profile
            and VolumeProfileOut(
                level=line.profile.level,
                start_date=candles[line.profile.start].t,
                value_area_share=round(line.profile.value_area_share, 6),
                low=round(line.profile.low, 6),
                high=round(line.profile.high, 6),
                shares=[round(share, 6) for share in line.profile.shares],
            ),
            formula=ref,
        )
        for line, quantity in zip(lines, quantities_per_loss(lines), strict=True)
    ]


def compute_indicators(
    candles: Sequence[Candle | MinuteBar], request: IndicatorRequest, keep_from: int
) -> Indicators:
    """candles 전체로 계산하고 keep_from 번째 봉부터 잘라 돌려준다"""
    close = np.array([c.c for c in candles], dtype=np.float64)
    volume = np.array([np.nan if c.v is None else c.v for c in candles], dtype=np.float64)
    high = np.array([c.h for c in candles], dtype=np.float64)
    low = np.array([c.l for c in candles], dtype=np.float64)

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
    if request.atr:
        out.atr = Atr(period=request.atr, values=cut(ind.atr(high, low, close, request.atr)))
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
    if request.stoch:
        period, smooth, signal = request.stoch
        s = ind.stochastic(high, low, close, period, smooth, signal)
        out.stoch = StochasticLines(
            period=period, smooth=smooth, signal=signal, k=cut(s.k), d=cut(s.d)
        )
    if request.ichimoku:
        cloud, size = ind.ichimoku(high, low, *request.ichimoku), len(candles)
        out.ichimoku = IchimokuLines(
            periods=request.ichimoku,
            displacement=cloud.displacement,
            conversion=cut(cloud.conversion),
            base=cut(cloud.base),
            span_a=cut(cloud.span_a[:size]),
            span_b=cut(cloud.span_b[:size]),
            ahead_a=ind.to_nullable(cloud.span_a[size:]),
            ahead_b=ind.to_nullable(cloud.span_b[size:]),
        )
    return out


def guess_kind(code: str) -> SymbolKind:
    """검색 소스가 모르는 코드의 종류를 코드 모양으로 짐작한다(yfinance 표기: CL=F 선물, KRW=X 환율, ^GSPC 지수, BTC-USD 코인)"""
    if code.endswith("=F"):
        return "future"
    if code.endswith("=X"):
        return "currency"
    if code.startswith("^"):
        return "index"
    if is_crypto(code):
        return "crypto"
    return "stock"


class ChartService:
    def __init__(
        self,
        candles: CandleSource,
        search: SymbolSearch,
        cache: TtlCache[str, DailyCandles],
        *,
        today: Callable[[], date] = date.today,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        lines_cache: TtlCache[str, list[PriceLineOut]] | None = None,
    ) -> None:
        self._candles = candles
        self._search = search
        self._cache = cache
        self._fetching: dict[str, asyncio.Task[DailyCandles]] = {}
        self._today = today
        self._now = now
        self._lines_cache = lines_cache or TtlCache[str, list[PriceLineOut]](ttl_seconds=3600)

    @property
    def source(self) -> str:
        return self._candles.name

    async def daily(
        self,
        code: str,
        start: date,
        end: date,
        request: IndicatorRequest = NO_INDICATORS,
        lines: Sequence[LineRequest] = (),
        interval: Interval = "1d",
    ) -> Chart:
        """지표는 interval 봉으로, 금액선은 늘 일봉으로 계산한다"""
        lines_end = min(end, self._today())  # 미래 끝일로 구간을 잡으면 데이터가 든 봉이 모자라다
        fetch_from = min(
            [
                warmup_start(start, request, interval),
                *(lines_start(lines_end, line) for line in lines),
            ]
        )
        # 종목 정보(검색 소스)와 시세를 함께 받는다 — 검색이 느려도 시세 대기와 겹친다
        daily, symbol = await asyncio.gather(self.candles(code, fetch_from, end), self.symbol(code))
        bars = resample(daily, interval)
        all_candles = bars.candles
        # 오늘 봉은 장이 열리기 전이라 비었을 수 있다 → 지난 날만 빠졌다고 알린다
        today = exchange_today(code, self._now())
        keep_from = next((i for i, c in enumerate(all_candles) if c.t >= start), len(all_candles))
        return Chart(
            symbol=symbol,
            interval=interval,
            adjusted=True,
            source=self._candles.name,
            candles=all_candles[keep_from:],
            missing=[day for day in daily.missing if start <= day < today],
            turnover=to_turnover(symbol, bars.amounts[keep_from:]),
            dividends=dividends_by_bar(all_candles[keep_from:], daily.dividends, interval),
            year_range=to_year_range(daily, fetch_from),
            indicators=compute_indicators(all_candles, request, keep_from)
            if not request.empty
            else Indicators(),
            lines=[x for line in lines for x in self._lines(code, daily.candles, lines_end, line)],
        )

    def _lines(
        self, code: str, candles: list[Candle], end: date, request: LineRequest
    ) -> list[PriceLineOut]:
        """확정된 봉만으로 계산한다: 거래소 현지 날짜로 오늘인 봉은 장중이라 아직 바뀐다(ADR 0009 6항).
        계산 구간은 끝일로만 정해(lines_start) 같은 끝일·같은 파라미터면 결과가 같다 → ADR 0005 키로 캐시(ADR 0010).
        키에는 첫 봉의 수정 종가를 넣는다: 분할·배당으로 과거 가격이 다시 계산되면 첫 봉 값도 바뀌어 옛 선을 쓰지 않는다.
        거래량은 가격과 따로 정정될 수 있어 해시를 넣는다(ADR 0017 6항)"""
        today = exchange_today(code, self._now())
        first = lines_start(end, request)
        settled = [c for c in candles if first <= c.t < today]
        if not settled:
            return []
        formula = request.formula
        params = ",".join(f"{k}={v!r}" for k, v in sorted(request.params.items()))
        volumes = blake2b(repr([c.v for c in settled]).encode(), digest_size=8).hexdigest()
        key = (
            f"lines:{self._candles.name}:{code}:1d:adjusted:{formula.name}:{formula.version}:"
            f"{params}:{settled[0].t}:{settled[0].c!r}:{settled[-1].t}:{volumes}"
        )
        cached = self._lines_cache.get(key)
        if cached is not None:
            return cached
        result = compute_lines(settled, request)
        ttl = LIVE_TTL_SECONDS if end >= self._today() - timedelta(days=1) else PAST_TTL_SECONDS
        self._lines_cache.set(key, result, ttl_seconds=ttl)
        return result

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

    async def candles(self, code: str, start: date, end: date) -> DailyCandles:
        """일봉(캐시). 차트와 백테스트가 같은 봉을 쓴다"""
        # 캐시 키에 제공처·봉 종류·수정주가 여부를 넣는다(AGENTS.md 체크리스트)
        key = f"candles:{self._candles.name}:{code}:1d:adjusted:{start}:{end}"
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        # 화면을 열면 차트, 수익률, 배당이 같은 일봉을 한꺼번에 묻는다. 먼저 온 요청이 받는 것을 함께 기다린다
        task = self._fetching.get(key)
        if task is None:
            task = asyncio.create_task(self._fetch(key, code, start, end), name=key)
            self._fetching[key] = task
            task.add_done_callback(lambda _: self._fetching.pop(key))
        return await asyncio.shield(task)  # 한 요청이 끊겨도 나머지는 받는다

    async def _fetch(self, key: str, code: str, start: date, end: date) -> DailyCandles:
        daily = await self._candles.daily(code, start, end)
        if not daily.candles:
            return daily  # 빈 결과는 제공처 장애일 수도 있다(yfinance 가 둘을 같은 예외로 준다) → 캐시하지 않는다
        # 서버 날짜와 거래소 현지 날짜는 하루까지 어긋난다(서버 KST 자정 직후 미국 장은 아직 "어제"). 어제까지 든 구간도 미완성 봉일 수 있다
        ttl = LIVE_TTL_SECONDS if end >= self._today() - timedelta(days=1) else PAST_TTL_SECONDS
        self._cache.set(key, daily, ttl_seconds=ttl)
        return daily
