"""피벗 포인트 골든 테스트(ADR 0016): 손계산 + 독립 구현(reference.py) 교차 + 미래 데이터 없음."""

import math
from datetime import date, timedelta

import numpy as np
import pytest

from app.analysis import formulas
from app.analysis.formulas import Formula, Ohlcv, PriceLine
from app.analysis.formulas.pivot_points import PIVOT_MONTH, PIVOT_WEEK

from . import reference as ref
from .test_support_resistance import make_ohlcv

NAN = math.nan
Bar = tuple[float, float, float]  # 고가, 저가, 종가


def weekdays(start: date, end: date, closed: tuple[date, ...] = ()) -> list[date]:
    days = [start + timedelta(days=k) for k in range((end - start).days + 1)]
    return [d for d in days if d.weekday() < 5 and d not in closed]


def bars(days: list[date], changed: dict[date, Bar] | None = None) -> Ohlcv:
    """고가 110·저가 100·종가 105 인 봉들에서 몇 날만 바꾼다"""
    rows = [(changed or {}).get(d, (110.0, 100.0, 105.0)) for d in days]
    high, low, close = (np.array(c, dtype=np.float64) for c in zip(*rows, strict=True))
    return Ohlcv(close, high, low, close, close, np.array(days, dtype="datetime64[D]"))


def prices(lines: list[PriceLine]) -> dict[str, float]:
    return {x.pivot.level: round(x.price, 6) for x in lines if x.pivot}


def period(lines: list[PriceLine], days: list[date]) -> tuple[date, date, int, date]:
    """(기간 첫 봉, 마지막 봉, 봉 수, 유효 시작). 모든 선이 같다"""
    (only,) = {
        (days[x.pivot.start], days[x.pivot.end], x.pivot.bars, days[x.valid_from])
        for x in lines
        if x.pivot
    }
    return only


# ── 손 계산 ──


def test_week_hand() -> None:
    # 지난주 12-07~11: 고가 130(화), 저가 90(목), 종가 110(금). P=(130+90+110)/3=110, 폭 40
    # R1=220-90=130, S1=220-130=90, R2=150, S2=70. 다른 주의 고가 200 은 쓰지 않는다
    days = weekdays(date(2026, 11, 30), date(2026, 12, 16))
    data = bars(
        days,
        {
            date(2026, 12, 4): (200, 100, 105),
            date(2026, 12, 8): (130, 100, 105),
            date(2026, 12, 10): (110, 90, 105),
            date(2026, 12, 11): (112, 100, 110),
            date(2026, 12, 14): (200, 100, 105),
        },
    )
    lines = PIVOT_WEEK(data)
    assert prices(lines) == {"R2": 150, "R1": 130, "P": 110, "S1": 90, "S2": 70}
    assert period(lines, days) == (date(2026, 12, 7), date(2026, 12, 11), 5, date(2026, 12, 11))
    for x in lines:
        assert (x.kind, x.touches, x.first_touch, x.last_touch) == ("pivot_point", None, None, None)
        assert x.pivot
        assert (x.pivot.high, x.pivot.low, x.pivot.close) == (130, 90, 110)


def test_month_hand() -> None:
    # 11월: 고가 150, 저가 90, 마지막 날(30일) 종가 120. P=120, 폭 60
    days = weekdays(date(2026, 10, 28), date(2026, 12, 16))
    data = bars(
        days,
        {
            date(2026, 11, 2): (150, 100, 105),
            date(2026, 11, 20): (110, 90, 105),
            date(2026, 11, 30): (125, 100, 120),
            date(2026, 12, 1): (300, 50, 200),
        },
    )
    lines = PIVOT_MONTH(data)
    assert prices(lines) == {"R2": 180, "R1": 150, "P": 120, "S1": 90, "S2": 60}
    assert period(lines, days) == (date(2026, 11, 2), date(2026, 11, 30), 21, date(2026, 11, 30))


@pytest.mark.parametrize(
    ("last", "monday"),
    [
        (date(2026, 12, 10), date(2026, 11, 30)),  # 목: 이번 주는 아직 → 지난주
        (date(2026, 12, 11), date(2026, 12, 7)),  # 금: 이번 주가 끝났다
        (date(2026, 12, 14), date(2026, 12, 7)),  # 월
    ],
)
def test_week_is_used_only_after_it_ends(last: date, monday: date) -> None:
    days = weekdays(date(2026, 11, 20), last)
    start, end, count, known = period(PIVOT_WEEK(bars(days)), days)
    assert (start, end, count, known) == (monday, end, 5, end)
    assert end == monday + timedelta(days=4)


def test_month_ending_on_weekend_is_known_on_friday() -> None:
    # 2026-10-31 은 토요일 → 10-30(금)에 10월이 끝난 줄 안다
    days = weekdays(date(2026, 9, 28), date(2026, 10, 30))
    assert period(PIVOT_MONTH(bars(days)), days)[1:] == (days[-1], 22, days[-1])


def test_week_across_year_is_one_week() -> None:
    # 2026-12-28(월)~2027-01-01(금)은 한 주. 1월 1일은 휴장이라 다음 월요일 봉에서야 끝난 줄 안다
    closed = (date(2027, 1, 1),)
    days = weekdays(date(2026, 12, 14), date(2026, 12, 31), closed)
    assert period(PIVOT_WEEK(bars(days)), days)[:2] == (date(2026, 12, 21), date(2026, 12, 25))
    days = weekdays(date(2026, 12, 14), date(2027, 1, 4), closed)
    assert period(PIVOT_WEEK(bars(days)), days) == (
        date(2026, 12, 28),
        date(2026, 12, 31),
        4,
        date(2027, 1, 4),
    )


def test_month_end_holiday_is_known_one_bar_late() -> None:
    closed = (date(2026, 12, 31), date(2027, 1, 1))  # 국내 연말 휴장
    days = weekdays(date(2026, 10, 30), date(2026, 12, 30), closed)
    assert period(PIVOT_MONTH(bars(days)), days)[0] == date(2026, 11, 2)
    days = weekdays(date(2026, 10, 30), date(2027, 1, 4), closed)
    start, end, _, known = period(PIVOT_MONTH(bars(days)), days)
    assert (start, end, known) == (date(2026, 12, 1), date(2026, 12, 30), date(2027, 1, 4))


def test_whole_week_closed_falls_back_to_week_with_bars() -> None:
    closed = tuple(weekdays(date(2026, 12, 7), date(2026, 12, 11)))
    days = weekdays(date(2026, 11, 23), date(2026, 12, 15), closed)
    assert period(PIVOT_WEEK(bars(days)), days)[:3] == (date(2026, 11, 30), date(2026, 12, 4), 5)


def test_single_bar_week() -> None:
    closed = tuple(weekdays(date(2026, 12, 8), date(2026, 12, 11)))
    days = weekdays(date(2026, 11, 30), date(2026, 12, 14), closed)
    only = date(2026, 12, 7)
    assert period(PIVOT_WEEK(bars(days)), days) == (only, only, 1, date(2026, 12, 14))


def test_non_positive_levels_are_dropped() -> None:
    # H=100, L=10, C=12 → P=40.67, 폭 90. R1=71.33, S1=-18.67, S2=-49.33 → S1·S2 만 뺀다
    days = weekdays(date(2026, 12, 4), date(2026, 12, 11))
    changed = {d: (100.0, 10.0, 12.0) for d in days[1:]}
    assert prices(PIVOT_WEEK(bars(days, changed))) == {
        "R2": 130.666667,
        "R1": 71.333333,
        "P": 40.666667,
    }


FRIDAY = date(2026, 12, 11)
WEEK = weekdays(date(2026, 12, 7), FRIDAY)


@pytest.mark.parametrize(
    "data",
    [
        bars(WEEK),  # 앞 주의 봉이 없다
        bars(WEEK[:3]),  # 끝난 주가 없다
        bars([date(2026, 12, 4), *WEEK], {WEEK[1]: (110, 0, 105)}),  # 0 이하 저가
        bars([date(2026, 12, 4), *WEEK], {WEEK[1]: (110, -37.6, 105)}),
        bars([date(2026, 12, 4), *WEEK], {d: (105, 105, 105) for d in WEEK}),  # 거래정지
        bars([date(2026, 12, 4), date(2026, 12, 6), *WEEK]),  # 일요일 봉
        bars([date(2026, 12, 4), *WEEK, date(2026, 12, 12)]),  # 토요일 봉
        bars([date(2026, 12, 4), *WEEK], {d: (NAN, NAN, NAN) for d in WEEK}),  # 빠진 봉
        bars([date(2026, 12, 4), *WEEK]).take(slice(0, 0)),  # 빈 입력
    ],
)
def test_no_lines(data: Ohlcv) -> None:
    assert PIVOT_WEEK(data) == []


@pytest.mark.parametrize(
    ("formula", "history", "sunday"),
    [(PIVOT_WEEK, 11, date(2026, 11, 29)), (PIVOT_MONTH, 47, date(2026, 10, 4))],
)
def test_weekend_bar_counts_only_within_history(
    formula: Formula, history: int, sunday: date
) -> None:
    """창(주 11봉, 월 47봉)의 첫 봉이 일요일이면 내지 않고, 한 봉 밀려 창 밖이면 낸다"""
    assert formula.history_bars({}) == history
    days = [sunday, *weekdays(sunday, sunday + timedelta(days=100))]
    assert formula(bars(days[:history])) == []
    assert len(formula(bars(days[: history + 1]))) == 5


def test_missing_bars_are_dropped_first_and_indices_restored() -> None:
    # 화요일(고가 500)의 종가가 빠지면 그 봉은 쓰지 않는다. 금요일이 빠지면 목요일까지로 보아 끝난 줄 모른다
    days = weekdays(date(2026, 11, 27), FRIDAY)
    tuesday = bars(days, {date(2026, 12, 8): (500, 100, NAN)})
    lines = PIVOT_WEEK(tuesday)
    assert period(lines, days) == (date(2026, 12, 7), FRIDAY, 4, FRIDAY)
    assert prices(lines)["R2"] == 115  # P=105, 폭 10
    friday = bars(days, {FRIDAY: (NAN, NAN, NAN)})
    assert period(PIVOT_WEEK(friday), days)[0] == date(2026, 11, 30)


def test_dates_are_required() -> None:
    walk = make_ohlcv(30, 1)
    with pytest.raises(ValueError, match="날짜"):
        PIVOT_WEEK(walk)


# ── 독립 구현 교차·미래 데이터 없음 ──


def dated_walk(n: int, seed: int) -> tuple[Ohlcv, list[date]]:
    """평일에서 5% 를 휴장으로 빼고 한 주는 통째로 쉰다"""
    rng = np.random.default_rng(seed)
    week_off = tuple(weekdays(date(2021, 9, 20), date(2021, 9, 24)))
    days = [
        d for d in weekdays(date(2020, 1, 1), date(2030, 1, 1), week_off) if rng.random() > 0.05
    ]
    days = days[:n]
    w = make_ohlcv(n, seed)
    shift = 200  # 랜덤워크가 0 아래로 내려가지 않게
    columns = (a + shift for a in (w.open, w.high, w.low, w.close))
    return Ohlcv(*columns, w.volume, np.array(days, dtype="datetime64[D]")), days


@pytest.mark.parametrize(("formula", "unit"), [(PIVOT_WEEK, "week"), (PIVOT_MONTH, "month")])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_no_lookahead_and_matches_reference(formula: Formula, unit: str, seed: int) -> None:
    """t 까지 자른 입력의 결과 = t 까지만 훑는 독립 구현 = 최근 history_bars 봉만 준 결과"""
    data, days = dated_walk(700, seed)
    high, low, close = list(data.high), list(data.low), list(data.close)
    history = formula.history_bars({})
    found = late = 0
    for t in range(len(data)):
        lines = formula(data.upto(t))
        expected = ref.pivot_points(days, high, low, close, t, unit)
        if expected is None:
            assert lines == [], t
            continue
        levels, start, end, known = expected
        assert [x.price for x in lines] == pytest.approx(levels, abs=1e-9), t
        for x in lines:
            assert x.pivot
            assert (x.pivot.start, x.pivot.end, x.valid_from) == (start, end, known), t
            assert x.valid_from <= t
        found += 1
        late += known > end
        cut = max(0, t + 1 - history)
        recent = formula(data.take(slice(cut, t + 1)))
        assert [x.price for x in recent] == [x.price for x in lines], t
        assert {x.valid_from + cut for x in recent} == {known}, t
    assert found > 600
    assert late  # 마지막 평일이 휴장이라 늦게 안 경우도 나온다


def test_registered() -> None:
    assert formulas.get("pivot_week") is PIVOT_WEEK
    assert formulas.get("pivot_month") is PIVOT_MONTH
    for formula in (PIVOT_WEEK, PIVOT_MONTH):
        assert (formula.version, formula.resolve()) == (1, {})
        with pytest.raises(ValueError, match="모르는 파라미터"):
            formula.resolve({"lookback": 5})
