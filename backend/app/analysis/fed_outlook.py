"""30일 연방기금 선물로 다음 회의의 금리 변화를 거꾸로 푼다(ADR 0040).

선물의 월평균 금리 = 100 - 가격. 새 금리는 회의 마지막 날의 다음 날부터 적용되므로, 회의가 하나인 달은
  월평균 * 그달 날수 = 회의 전 금리 * 회의일까지 날수 + 회의 뒤 금리 * 남은 날수
이다. 둘 중 하나를 알면 나머지가 나온다. 금리는 모두 %"""

from dataclasses import dataclass
from math import floor

STEP_BP = 25
ROUND_TO = (
    20  # 확률을 1/20 = 5% 단위로. 선물 한 호가(0.5bp)에 2~4.5%p 움직여 그 아래 숫자는 뜻이 없다
)


@dataclass(frozen=True)
class Move:
    before: float
    after: float

    @property
    def change_bp(self) -> float:
        return (self.after - self.before) * 100


def implied_rate(price: float) -> float:
    return 100 - price


def move_from_after(month: float, after: float, day: int, days: int) -> Move:
    """회의 뒤 금리(회의가 없는 다음 달의 평균)를 알 때. day 는 회의 마지막 날, days 는 그달 날수"""
    return Move((month * days - after * (days - day)) / day, after)


def move_from_before(month: float, before: float, day: int, days: int) -> Move:
    """회의 전 금리(지금의 실효금리)를 알 때"""
    return Move(before, (month * days - before * day) / (days - day))


def probabilities(change_bp: float) -> dict[int, float]:
    """금리 변화(bp) → 확률. 평균이 change_bp 가 되도록 이웃한 두 25bp 단위로만 나눈다. 0 이 된 쪽은 뺀다"""
    steps = change_bp / STEP_BP
    lower = floor(steps)
    upper = round((steps - lower) * ROUND_TO)
    shares = {lower * STEP_BP: ROUND_TO - upper, (lower + 1) * STEP_BP: upper}
    return {change: share / ROUND_TO for change, share in shares.items() if share}
