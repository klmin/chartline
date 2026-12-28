"""배당금 모으기. 프레임워크·네트워크를 모르는 순수 함수다."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.analysis.periods import months_before

Paid = tuple[date, float]  # (배당락일, 한 주에 준 금액)


@dataclass(frozen=True)
class YearSum:
    year: int
    amount: float
    count: int


def by_year(paid: Sequence[Paid]) -> list[YearSum]:
    """배당락일이 든 해마다의 합. 최근 해부터, 배당이 없던 해도 사이에 있으면 0 으로 둔다"""
    if not paid:
        return []
    years = [day.year for day, _ in paid]
    return [
        YearSum(year, sum(a for day, a in paid if day.year == year), years.count(year))
        for year in range(max(years), min(years) - 1, -1)
    ]


def trailing_sum(paid: Sequence[Paid], last: date) -> float:
    """last 까지 1년 동안의 합. 꼭 1년 전 날은 넣지 않는다(해마다 같은 날이면 두 번 세게 된다)"""
    start = months_before(last, 12)
    return sum(amount for day, amount in paid if start < day <= last)
