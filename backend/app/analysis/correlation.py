"""두 종목이 얼마나 같이 움직이는지. 프레임워크·네트워크를 모르는 순수 함수다.

일간 수익률로 재면 장이 열리는 시각이 다른 시장끼리(서울과 뉴욕) 실제보다 낮게 나온다. 그래서 주간 수익률로 잰다."""

from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from statistics import StatisticsError, correlation

MIN_RETURNS = 20  # 이보다 적으면 우연히 크게 나오기 쉽다


@dataclass(frozen=True)
class Correlation:
    value: float | None  # -1~1
    count: int  # 함께 쓴 수익률의 수


def return_correlation[K: Hashable](a: Mapping[K, float], b: Mapping[K, float]) -> Correlation:
    """기간(주) → 마지막 종가. 두 종목에 모두 있는 기간끼리만 앞 기간 대비 수익률을 내어 잰다"""
    common = [key for key in a if key in b]
    returns = [
        (a[now] / a[before] - 1, b[now] / b[before] - 1)
        for before, now in pairwise(common)
        # 0 이하의 가격(2020년 WTI)에서는 수익률이 뜻을 갖지 못한다
        if min(a[before], a[now], b[before], b[now]) > 0
    ]
    if len(returns) < MIN_RETURNS:
        return Correlation(None, len(returns))
    try:
        value = correlation([x for x, _ in returns], [y for _, y in returns])
    except StatisticsError:  # 가격이 내내 그대로다(거래정지)
        return Correlation(None, len(returns))
    return Correlation(max(-1.0, min(1.0, value)), len(returns))
