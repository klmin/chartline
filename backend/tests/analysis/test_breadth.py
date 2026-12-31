import random
from datetime import date, timedelta

from app.analysis.breadth import Share, breadth, last_two_days
from tests.analysis import reference

START = date(2025, 1, 1)
YEAR_DAYS = 364


def history(closes: list[float], end: date = START) -> dict[date, float]:
    """end 가 마지막 날이 되게 하루씩 거슬러 붙인다"""
    first = end - timedelta(days=len(closes) - 1)
    return {first + timedelta(days=n): close for n, close in enumerate(closes)}


def test_hand_calculated() -> None:
    """20일 평균: 19개의 10 과 마지막 값의 평균이다.
    A 는 11 → 평균 10.05 위, B 는 9 → 평균 9.95 아래, C 는 10 → 평균과 같아 위가 아니다"""
    flat = [10.0] * 19
    stocks = [history([*flat, last]) for last in (11.0, 9.0, 10.0)]
    result = breadth(stocks, START, START - timedelta(days=1))
    assert (result.counted, result.advancing, result.declining) == (3, 1, 1)
    assert result.above_20 == Share(1, 3)
    # 봉이 모자란 값은 세지 않는다
    assert (
        result.above_50 == result.above_200 == result.new_high == result.overbought == Share(0, 0)
    )


def test_new_high_and_low_use_closes_of_52_weeks() -> None:
    def year(first: float, last: float) -> dict[date, float]:
        return history([first] + [10.0] * YEAR_DAYS + [last])  # first 는 52주보다 하루 앞이다

    stocks = [
        year(99, 11),  # 52주 앞의 99 는 보지 않는다
        year(1, 9),
        year(10, 10),  # 같은 값은 신고가도 신저가도 아니다
        history([10.0] * (YEAR_DAYS - 1) + [11]),  # 상장한 지 52주가 안 된 종목
    ]
    result = breadth(stocks, START, START - timedelta(days=1))
    assert (result.new_high, result.new_low) == (Share(1, 3), Share(1, 3))


def test_matches_naive_calculation() -> None:
    rng = random.Random(1)
    walks = []
    for n in range(40):
        price, walk = 100.0, []
        for _ in range(420):
            price *= 1 + rng.gauss((n - 20) / 8000, 0.01)
            walk.append(price)
        walks.append(walk)
    result = breadth([history(walk) for walk in walks], START, START - timedelta(days=1))

    def above(n: int) -> Share:
        return Share(sum(w[-1] > (reference.sma(w, n)[-1] or 0) for w in walks), 40)

    strengths = [reference.rsi(w, 14)[-1] or 0 for w in walks]
    assert (result.above_20, result.above_50, result.above_200) == (
        above(20),
        above(50),
        above(200),
    )
    assert result.overbought == Share(sum(v >= 70 for v in strengths), 40)
    assert result.oversold == Share(sum(v <= 30 for v in strengths), 40)
    assert result.new_high == Share(sum(w[-1] > max(w[-364:-1]) for w in walks), 40)
    assert result.new_low == Share(sum(w[-1] < min(w[-364:-1]) for w in walks), 40)
    assert result.advancing == sum(w[-1] > w[-2] for w in walks)
    assert 0 < result.overbought.count < 40  # 한쪽으로 쏠린 시계열이면 비교가 뜻이 없다
    assert 0 < result.new_high.count < 40


def test_later_closes_do_not_change_result() -> None:
    previous = START - timedelta(days=1)
    closes = history([10.0 + n % 7 for n in range(400)])
    later = closes | {START + timedelta(days=1): 999.0}
    assert breadth([later], START, previous) == breadth([closes], START, previous)


def test_stock_without_one_of_last_two_days_is_not_counted() -> None:
    """하루가 빠진 종목의 이틀 치 변화를 하루 등락으로 세지 않는다"""
    previous = START - timedelta(days=1)
    closes = history([10.0] * 30)
    for absent in (START, previous):
        gap = {day: close for day, close in closes.items() if day != absent}
        assert breadth([closes, gap], START, previous).counted == 1


def test_last_two_days_need_more_than_half_of_stocks() -> None:
    days = [START + timedelta(days=n) for n in range(4)]
    stocks = [dict.fromkeys(days[:3], 1.0), dict.fromkeys(days[:2], 1.0), dict.fromkeys(days, 1.0)]
    assert last_two_days(stocks, before=days[3]) == (days[2], days[1])
    assert last_two_days(stocks, before=days[2]) == (days[1], days[0])
    assert last_two_days(stocks, before=days[1]) is None
    assert last_two_days([], before=START) is None
