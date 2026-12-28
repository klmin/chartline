"""월별 수익률. 프레임워크·네트워크를 모르는 순수 함수다.

그 달 마지막 종가 ÷ 앞 달 마지막 종가 - 1. 앞 달에 봉이 없거나(상장한 달, 거래정지) 종가가 0 이하면 값이 없다."""

from collections.abc import Mapping
from dataclasses import dataclass
from statistics import fmean

type Month = tuple[int, int]  # (연, 월)


def _change(closes: Mapping[Month, float], start: Month, end: Month) -> float | None:
    before, after = closes.get(start), closes.get(end)
    if before is None or after is None or before <= 0 or after <= 0:
        return None
    return after / before - 1


def month_return(closes: Mapping[Month, float], month: Month) -> float | None:
    """closes 는 달마다 마지막 종가"""
    year, number = month
    previous = (year, number - 1) if number > 1 else (year - 1, 12)
    return _change(closes, previous, month)


def year_return(closes: Mapping[Month, float], year: int) -> float | None:
    """지난해 12월 종가부터 그해 마지막 봉까지. 상장한 해는 한 해가 온전하지 않아 비운다"""
    last = max((m for m in closes if m[0] == year), default=None)
    return None if last is None else _change(closes, (year - 1, 12), last)


@dataclass(frozen=True)
class MonthStats:
    count: int
    mean: float | None
    up_ratio: float | None


def month_stats(returns: Mapping[Month, float], number: int) -> MonthStats:
    """해마다의 같은 달(1~12)을 모은 평균과 오른 해의 비율"""
    values = [r for (_, month), r in returns.items() if month == number]
    if not values:
        return MonthStats(0, None, None)
    return MonthStats(len(values), fmean(values), sum(r > 0 for r in values) / len(values))
