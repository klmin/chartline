"""경제 지표의 변화(ADR 0043). 견줄 기간의 값이 없으면 None 이다. 있는 값끼리 이어 붙이면 다른 기간의 변화가 된다."""

from collections.abc import Callable, Mapping
from datetime import date

type Series = Mapping[date, float]  # 기준 기간의 첫날 → 값
type Measure = Callable[[Series, date], float | None]


def months_before(day: date, months: int) -> date:
    """day 는 그달 1일"""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, 1)


def level(series: Series, at: date) -> float | None:
    """제공처가 준 값 그대로"""
    return series.get(at)


def difference(series: Series, at: date) -> float | None:
    """한 달 전보다 늘어난 양"""
    now, before = series.get(at), series.get(months_before(at, 1))
    return None if now is None or before is None else now - before


def percent_change(months: int) -> Measure:
    """months 달 전보다 몇 % 올랐는지. 기관의 발표처럼 소수점 아래 한 자리까지"""

    def measure(series: Series, at: date) -> float | None:
        now, before = series.get(at), series.get(months_before(at, months))
        if now is None or not before:
            return None
        return round((now / before - 1) * 100, 1) + 0.0  # -0.0 을 없앤다

    return measure
