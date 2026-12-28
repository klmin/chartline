"""두 종목이 얼마나 같이 움직이는지. 프레임워크·네트워크를 모르는 순수 함수다.

일간 수익률로 재면 장이 열리는 시각이 다른 시장끼리(서울과 뉴욕) 실제보다 낮게 나온다. 그래서 주간 수익률로 잰다."""

from collections.abc import Mapping
from dataclasses import dataclass
from statistics import StatisticsError, correlation

MIN_RETURNS = 20  # 이보다 적으면 우연히 크게 나오기 쉽다


@dataclass(frozen=True)
class Correlation:
    value: float | None  # -1~1
    count: int  # 함께 쓴 수익률의 수


def return_correlation(a: Mapping[int, float], b: Mapping[int, float]) -> Correlation:
    """주 번호(하나씩 는다) → 마지막 종가. 이번 주와 앞 주가 두 종목에 모두 있는 주의 수익률로 잰다

    쉰 주를 건너뛰어 이으면 거래정지 동안의 몇 달치 등락이 한 주의 값처럼 들어가 결과를 좌우한다."""
    # 0 이하의 가격(2020년 WTI)에서는 수익률이 뜻을 갖지 못한다
    returns = [
        (a[now] / a[before] - 1, b[now] / b[before] - 1)
        for now in a
        if (before := now - 1) in a
        and now in b
        and before in b
        and min(a[before], a[now], b[before], b[now]) > 0
    ]
    if len(returns) < MIN_RETURNS:
        return Correlation(None, len(returns))
    try:
        value = correlation([x for x, _ in returns], [y for _, y in returns])
    except StatisticsError:  # 가격이 내내 그대로다(거래정지)
        return Correlation(None, len(returns))
    return Correlation(max(-1.0, min(1.0, value)), len(returns))
