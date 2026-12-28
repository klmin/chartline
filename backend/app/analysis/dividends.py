"""배당금 모으기. 프레임워크·네트워크를 모르는 순수 함수다."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from statistics import median

from app.analysis.periods import months_before

MAX_SHIFT_DAYS = 14  # 같은 배당의 배당락일이 해마다 움직이는 폭
SAME_WITHIN = 3  # 금액이 이 배수 안이면 같은 배당으로 본다. 넘게 다르면 특별배당일 수 있다

Paid = tuple[date, float]  # (배당락일, 한 주에 준 금액)


@dataclass(frozen=True)
class YearSum:
    year: int
    amount: float
    count: int


def by_year(paid: Sequence[Paid], last: date) -> list[YearSum]:
    """배당락일이 든 해마다의 합. last 의 해부터 거슬러 가고, 배당이 없던 해는 0 으로 둔다"""
    if not paid:
        return []
    years = [day.year for day, _ in paid]
    return [
        YearSum(year, sum(a for day, a in paid if day.year == year), years.count(year))
        for year in range(max(last.year, *years), min(years) - 1, -1)
    ]


def trailing_year(paid: Sequence[Paid], last: date) -> list[Paid]:
    """last 까지 1년 동안의 배당(paid 는 날짜 오름차순).
    배당락일은 요일에 맞춰 해마다 며칠씩 움직인다. 올해 것이 작년보다 일찍 오면 1년 안에 두 해 치가 들므로,
    한 해 뒤의 같은 배당이 이미 나온 것은 뺀다. 정기·특별을 알려 주지 않아 날짜와 금액이 비슷한지로 가린다. 배당이 잦으면 이웃한 배당을 짝으로 잘못 보지 않게 폭을 줄인다"""
    start = months_before(last, 12)
    year = [(day, amount) for day, amount in paid if start < day <= last]
    if len(year) < 2:
        return year
    gap = median((b - a).days for (a, _), (b, _) in pairwise(year))
    shift = timedelta(days=min(MAX_SHIFT_DAYS, (gap - 1) // 2))

    def repeated(day: date, amount: float) -> bool:
        return any(
            months_before(day, -12) - later <= shift
            and amount / SAME_WITHIN <= other <= amount * SAME_WITHIN
            for later, other in year
        )

    return [(day, amount) for day, amount in year if not repeated(day, amount)]
