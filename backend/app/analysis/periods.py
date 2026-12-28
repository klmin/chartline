"""마지막 봉에서 거슬러 잰 기간별 수익률. 프레임워크·네트워크를 모르는 순수 함수다."""

from bisect import bisect_right
from calendar import monthrange
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.analysis.backtest import performance

MAX_GAP_DAYS = 14  # 긴 연휴보다 길다. 거래정지 앞의 종가를 한 달 전 값처럼 쓰지 않는다


def months_before(day: date, months: int) -> date:
    """같은 날짜가 없는 달이면 그 달의 마지막 날(3월 31일의 한 달 전은 2월 28일)"""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


@dataclass(frozen=True)
class PeriodReturn:
    base: date  # 견준 종가의 날짜
    total: float
    max_drawdown: float  # 양수


def return_since(days: Sequence[date], closes: Sequence[float], start: date) -> PeriodReturn | None:
    """start 까지의 마지막 종가 대비. 그때 봉이 없거나(상장 전, 거래정지) 기간 안에 0 이하의 종가가 있으면 값이 없다"""
    at = bisect_right(days, start) - 1
    if at < 0 or (start - days[at]).days > MAX_GAP_DAYS or min(closes[at:]) <= 0:
        return None
    result = performance([close / closes[at] for close in closes[at:]])
    return PeriodReturn(days[at], result.total_return, result.max_drawdown)


def annualized(total: float, years: int) -> float:
    """해마다 같은 비율로 올랐다고 본 수익률"""
    return float((1 + total) ** (1 / years)) - 1
