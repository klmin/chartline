"""시장 폭(ADR 0039): 얼마나 많은 종목이 함께 오르는지 센다. 참고값이고 매매 신호가 아니다.

지표는 indicators 의 것을 그대로 쓰고 여기서는 종목 수만 센다."""

from collections import Counter
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from app.analysis.indicators import SEED_DECAY, Series, rsi, sma

Closes = Mapping[date, float]

YEAR = timedelta(weeks=52)
RSI_PERIOD = 14
RSI_BARS = SEED_DECAY * RSI_PERIOD  # 이보다 짧으면 시작점에 따라 값이 다르다
OVERBOUGHT, OVERSOLD = 70, 30


@dataclass(frozen=True)
class Share:
    """total 은 계산할 수 있던 종목 수. 상장한 지 얼마 안 된 종목은 긴 기간의 값에서 빠진다"""

    count: int
    total: int


@dataclass(frozen=True)
class Breadth:
    counted: int  # 마지막 두 거래일의 종가가 모두 있는 종목
    advancing: int
    declining: int
    above_20: Share
    above_50: Share
    above_200: Share
    new_high: Share
    new_low: Share
    overbought: Share
    oversold: Share


def last_two_days(histories: Collection[Closes], before: date) -> tuple[date, date] | None:
    """before 앞의 마지막 거래일과 그 앞 거래일. 절반이 넘는 종목에 종가가 있는 날만 거래일로 본다"""
    seen = Counter(day for closes in histories for day in closes if day < before)
    days = sorted(day for day, count in seen.items() if count * 2 > len(histories))
    return (days[-1], days[-2]) if len(days) > 1 else None


def breadth(histories: Collection[Closes], last: date, previous: date) -> Breadth:
    """last 뒤의 종가는 쓰지 않는다"""
    usable = [
        {day: closes[day] for day in sorted(closes) if day <= last}
        for closes in histories
        if last in closes and previous in closes
    ]
    series = [np.array(list(closes.values()), dtype=np.float64) for closes in usable]
    changes = [closes[last] - closes[previous] for closes in usable]
    years = [past for closes in usable if (past := _past_year(closes, last))]
    strengths = [float(rsi(s, RSI_PERIOD)[-1]) for s in series if len(s) >= RSI_BARS]

    def above(period: int) -> Share:
        return _share([s for s in series if len(s) >= period], lambda s: _above(s, period))

    return Breadth(
        counted=len(usable),
        advancing=sum(change > 0 for change in changes),
        declining=sum(change < 0 for change in changes),
        above_20=above(20),
        above_50=above(50),
        above_200=above(200),
        new_high=_share(years, lambda year: year[-1] > max(year[:-1])),
        new_low=_share(years, lambda year: year[-1] < min(year[:-1])),
        overbought=_share(strengths, lambda value: value >= OVERBOUGHT),
        oversold=_share(strengths, lambda value: value <= OVERSOLD),
    )


def _share[T](items: Collection[T], matches: Callable[[T], bool]) -> Share:
    return Share(sum(map(matches, items)), len(items))


def _above(close: Series, period: int) -> bool:
    return bool(close[-1] > sma(close, period)[-1])


def _past_year(closes: Closes, last: date) -> list[float]:
    """마지막 날까지 52주의 종가. 상장한 지 52주가 안 되었으면 비운다"""
    start = last - YEAR
    if min(closes) > start:
        return []
    return [close for day, close in closes.items() if day > start]
