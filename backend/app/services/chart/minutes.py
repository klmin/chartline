"""분봉과 그 지표(ADR 0055). 야후가 주지 않는 길이는 더 짧은 봉을 묶어 만든다."""

import asyncio
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import IntEnum

import numpy as np
from pydantic import BaseModel, Field

from app.analysis import indicators as ind
from app.analysis.indicators import SEED_DECAY
from app.core.cache import TtlCache
from app.market.port import MinuteSource
from app.market.schemas import MinuteBar
from app.services.chart.chart import NO_INDICATORS, compute_indicators
from app.services.chart.indicator_params import RECURSIVE_MAX
from app.services.chart.schemas import IndicatorRequest, Indicators

SHOWN_BARS = (
    1000  # 이만큼을 넘기는 첫 날까지 준다. 날 중간에서 자르면 새 봉이 올 때마다 첫 봉이 바뀐다
)
WARMUP_BARS = SEED_DECAY * RECURSIVE_MAX  # 가장 긴 지표가 안정될 만큼

DAY = 24 * 3600
NOON = DAY // 2
VWAP_MAX_MINUTES = 30  # 야후의 60분봉은 첫 봉의 거래량이 0 인 날이 많다
SHORTEST_BREAK = 1800  # 이보다 짧게 비면 장이 닫힌 것이 아니라 거래가 없던 것이다


class Minutes(IntEnum):
    """봉 하나의 길이(분)"""

    M1 = 1
    M3 = 3
    M5 = 5
    M10 = 10
    M30 = 30
    M60 = 60
    M120 = 120
    M240 = 240


@dataclass(frozen=True)
class Origin:
    """받을 봉의 길이와 기간. 야후는 1분봉을 7일, 5·30분봉을 60일, 60분봉을 730일(거래일) 준다"""

    minutes: int
    period: str


ORIGINS = {
    Minutes.M1: Origin(1, "7d"),
    Minutes.M3: Origin(1, "7d"),
    Minutes.M5: Origin(5, "1mo"),
    Minutes.M10: Origin(5, "60d"),
    Minutes.M30: Origin(30, "60d"),
    Minutes.M60: Origin(60, "1y"),
    Minutes.M120: Origin(60, "730d"),
    Minutes.M240: Origin(60, "730d"),
}


class MinuteChart(BaseModel):
    source: str
    minutes: Minutes = Field(description="봉 하나의 길이(분)")
    bars: list[MinuteBar] = Field(
        description="오래된 것부터. 거래소의 시계로 겹치지 않는다. 정규장만 있고 배당은 반영하지 않았다. 최근 거래가 없으면 빈다"
    )
    indicators: Indicators
    vwap: list[float | None] | None = Field(
        description="장이 열린 때부터 그 봉까지의 거래량 가중 평균가. 30분이 넘는 봉이거나 거래량이 없으면 null, 장 첫 봉의 거래량을 모르는 날은 빈 값"
    )


def _seconds(at: datetime | time) -> int:
    return at.hour * 3600 + at.minute * 60 + at.second


def opening(bars: Sequence[MinuteBar], minutes: int) -> int:
    """장이 열리는 시각(초). 하루 가운데 거래가 가장 오래 없다가 시작하는 때다. 선물은 전날 저녁이다.
    쉬지 않는 시장은 0시. minutes: 받은 봉의 길이"""
    counts = Counter(_seconds(bar.t) for bar in bars)
    often = max(counts.values()) / 10  # 쉬는 시간에도 드물게 봉이 온다
    times = sorted(at for at, count in counts.items() if count >= often)
    gaps = [
        (at - before) % DAY or DAY for before, at in zip([times[-1], *times], times, strict=False)
    ]
    longest = max(gaps)
    if longest - minutes * 60 < SHORTEST_BREAK:
        return 0
    return times[gaps.index(longest)] // 300 * 300  # 거래가 뜸한 종목은 첫 봉이 몇 분 늦다


def starts(bars: Sequence[MinuteBar], minutes: int, opened: int) -> list[datetime]:
    """봉마다 그것이 들어갈 봉의 시작(시차를 뗀 거래소의 시각). 장이 열린 때부터 minutes 분씩 나눈다"""
    return [
        (bar.t - timedelta(seconds=(_seconds(bar.t) - opened) % (minutes * 60))).replace(
            tzinfo=None, microsecond=0
        )
        for bar in bars
    ]


def group(bars: Sequence[MinuteBar], minutes: int, received: int) -> list[MinuteBar]:
    """거래소의 시계로 장이 열린 때부터 minutes 분씩 묶는다(240분이면 뉴욕은 9:30, 13:30).
    received: 받은 봉의 길이(분).
    서머타임이 끝나 두 번 오는 시각은 한 봉이 된다. 차트는 시각이 늘어나기만 해야 그린다"""
    if not bars:
        return []
    groups: dict[datetime, list[MinuteBar]] = {}
    for at, bar in zip(starts(bars, minutes, opening(bars, received)), bars, strict=True):
        groups.setdefault(at, []).append(bar)
    return [_merge(at.replace(tzinfo=items[0].t.tzinfo), items) for at, items in groups.items()]


def _merge(at: datetime, bars: list[MinuteBar]) -> MinuteBar:
    volumes = [bar.v for bar in bars if bar.v is not None]
    return MinuteBar(
        t=at,
        o=bars[0].o,
        h=max(bar.h for bar in bars),
        l=min(bar.l for bar in bars),
        c=bars[-1].c,
        v=sum(volumes) if volumes else None,
    )


def first_shown(bars: Sequence[MinuteBar]) -> int:
    """SHOWN_BARS 개를 넘기는 첫 날의 첫 봉"""
    if len(bars) <= SHOWN_BARS:
        return 0
    day = bars[-SHOWN_BARS].t.date()
    return next(i for i, bar in enumerate(bars) if bar.t.date() == day)


def session_vwap(
    bars: Sequence[MinuteBar], minutes: int, received: int
) -> list[float | None] | None:
    """group 한 봉마다, 그날 장이 열린 때부터 그 봉까지의 평균가(ADR 0056). 묶기 전의 봉으로 쌓는다.

    개장 거래량이 빠지면 그날 끝까지 치우치므로, 첫 봉의 거래량이 오지 않은 날은 비운다"""
    if minutes > VWAP_MAX_MINUTES or all(not bar.v for bar in bars):
        return None
    opened = opening(bars, received)
    since = timedelta(seconds=opened)
    days = [(bar.t - since).toordinal() for bar in bars]
    values = ind.vwap(
        [bar.h for bar in bars],
        [bar.l for bar in bars],
        [bar.c for bar in bars],
        [np.nan if bar.v is None else bar.v for bar in bars],
        days,
    )
    unknown = set()
    if not opened <= _seconds(bars[0].t) < opened + received * 60:
        unknown.add(days[0])  # 받은 첫날에 장이 열린 때의 봉이 없다
    if opened < NOON:  # 저녁에 여는 선물은 첫 봉의 거래가 적어 빠져도 거의 같다
        firsts = {day: bar for day, bar in zip(reversed(days), reversed(bars), strict=True)}
        unknown |= {day for day, bar in firsts.items() if not bar.v and bar.h > bar.l}
    values[[day in unknown for day in days]] = np.nan
    return list(
        dict(zip(starts(bars, minutes, opened), ind.to_nullable(values), strict=True)).values()
    )


@dataclass(frozen=True)
class MinuteSeries:
    bars: list[MinuteBar]
    vwap: list[float | None] | None


class MinuteService:
    def __init__(
        self, source: MinuteSource, cache: TtlCache[tuple[str, Minutes], MinuteSeries]
    ) -> None:
        self._source = source
        self._cache = cache
        self._fetching: dict[tuple[str, Minutes], asyncio.Task[MinuteSeries]] = {}

    async def chart(
        self, code: str, minutes: Minutes, request: IndicatorRequest = NO_INDICATORS
    ) -> MinuteChart:
        """종목이 없으면 CandlesNotFoundError, 제공처 장애면 ProviderError"""
        key = (code, minutes)
        series = self._cache.get(key)
        if series is None:
            task = self._fetching.get(key)
            if task is None:
                task = asyncio.create_task(self._fetch(code, minutes), name=f"minutes {key}")
                self._fetching[key] = task
                task.add_done_callback(lambda _: self._fetching.pop(key))
            series = await asyncio.shield(task)  # 한 요청이 끊겨도 나머지는 받는다
        bars, vwap = series.bars, series.vwap
        start = first_shown(bars)
        return MinuteChart(
            source=self._source.name,
            minutes=minutes,
            bars=bars[start:],
            indicators=Indicators()
            if request.empty
            else compute_indicators(bars, request, keep_from=start),
            vwap=vwap and vwap[start:],
        )

    async def _fetch(self, code: str, minutes: Minutes) -> MinuteSeries:
        origin = ORIGINS[minutes]
        received = await self._source.bars(code, origin.period, origin.minutes)
        bars = group(received, minutes, origin.minutes)
        vwap = session_vwap(received, minutes, origin.minutes)
        start = max(0, first_shown(bars) - WARMUP_BARS)
        series = MinuteSeries(bars[start:], vwap and vwap[start:])
        if bars:  # 장애가 빈 결과로 올 때가 있다
            self._cache.set((code, minutes), series)
        return series
