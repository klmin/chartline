"""마지막 봉에서 거슬러 잰 기간별 수익률. 프레임워크·네트워크를 모르는 순수 함수다."""

from bisect import bisect_right
from calendar import monthrange
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from statistics import fmean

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


def _last_until(days: Sequence[date], start: date) -> int | None:
    """start 까지의 마지막 봉. 없거나(상장 전) 너무 앞서면(거래정지) None"""
    at = bisect_right(days, start) - 1
    return None if at < 0 or (start - days[at]).days > MAX_GAP_DAYS else at


def return_since(days: Sequence[date], closes: Sequence[float], start: date) -> PeriodReturn | None:
    """start 까지의 마지막 종가 대비. 그때 봉이 없거나(상장 전, 거래정지) 기간 안에 0 이하의 종가가 있으면 값이 없다"""
    at = _last_until(days, start)
    if at is None or min(closes[at:]) <= 0:
        return None
    result = performance([close / closes[at] for close in closes[at:]])
    return PeriodReturn(days[at], result.total_return, result.max_drawdown)


def monthly_buy_return(days: Sequence[date], closes: Sequence[float], months: int) -> float | None:
    """months 달 전부터 달마다 같은 금액을 그날까지의 마지막 종가로 샀을 때, 넣은 돈 대비 수익률.

    산 날마다의 수익률을 평균한 것과 같다. 사지 못한 달(상장 전, 거래정지)이나 0 이하의 종가가 있으면 값이 없다"""
    if not days or closes[-1] <= 0:
        return None
    bought = [_last_until(days, months_before(days[-1], ago)) for ago in range(months, 0, -1)]
    prices = [closes[at] for at in bought if at is not None]
    if len(prices) < months or min(prices) <= 0:
        return None
    return fmean(closes[-1] / price for price in prices) - 1


def annualized(total: float, years: int) -> float:
    """해마다 같은 비율로 올랐다고 본 수익률"""
    return float((1 + total) ** (1 / years)) - 1
