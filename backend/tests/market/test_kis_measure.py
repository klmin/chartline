import itertools
from collections.abc import Callable
from datetime import date, timedelta

import pandas as pd
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.market import kis_measure
from app.market.http import ProviderError, RetryPolicy
from app.market.kis import KisRow
from app.market.kis_measure import (
    DIVIDEND_STOCKS,
    REQUIRED_HISTORY,
    SPLITS,
    Yahoo,
    judge_repeat,
    measure,
    run,
    windows,
)
from app.services.chart.chart import MIN_WARMUP_BARS, to_calendar_days

TODAY = date(2026, 12, 23)
RATIOS = {"005930": 50, "035720": 5}
SPLIT_DAYS = {code.split(".")[0]: day for code, day in SPLITS.items()}


def ex_dates(code: str) -> list[date]:
    """평일인 6월 말. 배당 1%"""
    return [
        d for d in (date(2024, 6, 28), date(2025, 6, 27), date(2026, 6, 29)) if code != "035720"
    ]


class FakeKis:
    """수정주가는 늘 100,000원. 원주가는 뒤에 올 배당·분할만큼 높다"""

    def __init__(self) -> None:
        self.dividends = True
        self.swapped = False
        self.drift = 0
        self.limit = 5
        self.listed = date(2000, 1, 4)
        self.broken: Callable[[int, str, date], ProviderError | None] = lambda *_: None
        self.gap: tuple[date, date] | None = None
        self.per_second = 0.0
        self.calls = 0

    def connect(self, per_second: float, _concurrency: int, _retry: RetryPolicy) -> "FakeKis":
        self.per_second = per_second
        self.calls = 0
        return self

    async def window(self, code: str, start: date, end: date, *, adjusted: bool) -> list[KisRow]:
        self.calls += 1
        if error := self.broken(self.calls, code, start):
            raise error
        if self.per_second > self.limit and self.calls > self.limit:
            raise ProviderError("kis: HTTP 500 EGW00201", status=500, code="EGW00201")
        assert len(pd.bdate_range(start, end)) <= 100
        days = [day.date() for day in pd.bdate_range(max(start, self.listed), end)]
        if self.gap:
            days = [day for day in days if not self.gap[0] <= day <= self.gap[1]]
        return [self._row(code, day, adjusted != self.swapped) for day in days]

    async def payload(self, code: str, start: date, end: date, *, adjusted: bool) -> object:
        name = "" if code == kis_measure.UNKNOWN_CODE else "삼성전자"
        return {"rt_cd": "0", "output1": {"hts_kor_isnm": name, "acml_vol": "0"}, "output2": [{}]}

    def _row(self, code: str, day: date, adjusted: bool) -> KisRow:
        price = 100_000.0 + (self.calls * self.drift if adjusted else 0)
        split_day = SPLIT_DAYS.get(code)
        if not adjusted:
            if self.dividends:
                price /= 0.99 ** sum(day < ex for ex in ex_dates(code))
            if split_day and day < split_day:
                price *= RATIOS[code]
        stopped = bool(split_day and timedelta(0) < split_day - day <= timedelta(days=3))
        value = str(round(price))
        return {
            "stck_bsop_date": f"{day:%Y%m%d}",
            "stck_oprc": value,
            "stck_hgpr": value,
            "stck_lwpr": value,
            "stck_clpr": value,
            "acml_vol": "0" if stopped else "1000",
        }


async def fake_yahoo(code: str, start: date, end: date) -> pd.DataFrame:
    code = code.split(".")[0]
    index = pd.bdate_range(start, end, tz="Asia/Seoul")
    later = [sum(day < ex for ex in ex_dates(code)) for day in index.date]
    adjusted = pd.Series([0.99**n for n in later], index=index) * 100.0
    splits = [float(RATIOS[code]) if SPLIT_DAYS.get(code) == day else 0.0 for day in index.date]
    return pd.DataFrame(
        {"Close": 100.0, "Adj Close": adjusted, "Volume": 1000, "Stock Splits": splits},
        index=index,
    )


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    async def skip(_: float) -> None: ...

    monkeypatch.setattr(kis_measure.asyncio, "sleep", skip)


async def verdicts(kis: FakeKis, yahoo: Yahoo = fake_yahoo) -> tuple[list[bool | None], str]:
    checks, report = await measure(kis.connect, yahoo, TODAY)  # type: ignore[arg-type]
    return [check.passed for check in checks], report


async def test_passes_when_both_providers_adjust_alike() -> None:
    passed, report = await verdicts(FakeKis())

    assert passed == [True, True, True, True]
    assert "6종목 18번 중 0번 어긋남" in report
    assert "| 005930.KS | 2018-05-04 | 분할 | 0.02000 | 0.02000 | 예 |" in report
    assert "초당 5번: 15번 중 0번 거절" in report
    assert "초당 10번: 30번 중 25번 거절 (kis: HTTP 500 EGW00201)" in report
    assert "초당 15번" not in report
    assert (
        "없는 종목(999999): rt_cd='0', 0봉, output2 1행, output1 에 값이 있는 필드: 없음" in report
    )
    assert "output1 에 값이 있는 필드: hts_kor_isnm" in report
    assert "| 005930.KS | 수정 | 2018-05-03 | 100000 |" in report


@pytest.mark.parametrize(
    ("change", "expected", "text"),
    [
        (
            lambda kis: setattr(kis, "dividends", False),
            [True, False, True, True],
            "배당을 반영하지",
        ),
        (lambda kis: setattr(kis, "swapped", True), [False, False, True, True], "뜻이 반대다"),
        (lambda kis: setattr(kis, "drift", 1), [True, True, False, True], "다름"),
        (
            lambda kis: setattr(kis, "listed", date(2016, 6, 1)),
            [True, True, True, False],
            "받지 못한 종목: 005930.KS",
        ),
    ],
)
async def test_each_condition_can_fail(
    change: Callable[[FakeKis], None], expected: list[bool], text: str
) -> None:
    kis = FakeKis()
    change(kis)

    passed, report = await verdicts(kis)

    assert passed == expected
    assert text in report


async def test_stops_when_every_probe_call_fails() -> None:
    kis = FakeKis()
    kis.limit = 0

    with pytest.raises(ProviderError, match="모두 실패"):
        await verdicts(kis)


def test_required_history_covers_what_the_chart_requests() -> None:
    start = TODAY.replace(year=TODAY.year - 10)
    needed = start - to_calendar_days(MIN_WARMUP_BARS)

    assert timedelta(0) <= needed - (TODAY - REQUIRED_HISTORY) <= timedelta(days=30)


async def test_one_failed_span_keeps_the_rest_of_the_report() -> None:
    kis = FakeKis()
    lost = ProviderError("kis: timeout")
    kis.broken = lambda _, code, start: lost if code == "035720" else None

    passed, report = await verdicts(kis)

    assert passed == [None, True, True, True]
    assert "받지 못함: 035720.KS(kis: timeout)" in report


async def test_yahoo_failure_is_not_a_mismatch() -> None:
    async def yahoo(code: str, start: date, end: date) -> pd.DataFrame:
        if code in DIVIDEND_STOCKS[:2]:
            raise RuntimeError("SECRET")
        return await fake_yahoo(code, start, end)

    passed, report = await verdicts(FakeKis(), yahoo)

    assert passed == [None, None, True, True]
    assert "005380.KS(RuntimeError)" in report
    assert "SECRET" not in report


async def test_five_dividend_stocks_are_enough() -> None:
    async def yahoo(code: str, start: date, end: date) -> pd.DataFrame:
        if code == DIVIDEND_STOCKS[-1]:
            raise RuntimeError
        return await fake_yahoo(code, start, end)

    passed, _ = await verdicts(FakeKis(), yahoo)

    assert passed == [True, True, True, True]


async def test_higher_probe_rate_failing_entirely_only_ends_the_probe() -> None:
    kis = FakeKis()
    down = ProviderError("kis: HTTP 500", status=500)
    kis.broken = lambda *_: down if kis.per_second == 10 else None

    passed, report = await verdicts(kis)

    assert passed == [True, True, True, True]
    assert "초당 10번: 30번 중 30번 거절" in report
    assert kis.per_second == 2.5


async def test_rejection_with_http_200_is_retried() -> None:
    kis = FakeKis()
    rejected = ProviderError("kis: 실패 응답 X", status=200, code="X")
    kis.broken = lambda call, *_: rejected if kis.per_second == 2.5 and call % 7 == 0 else None

    assert (await verdicts(kis))[0] == [True, True, True, True]


async def test_missing_bars_are_reported() -> None:
    kis = FakeKis()
    kis.gap = (date(2025, 9, 1), date(2025, 9, 30))

    _, report = await verdicts(kis)

    assert "yfinance 에만 22일(2025-09-01, 2025-09-02," in report


def bar(day: str, **fields: str) -> KisRow:
    return {"stck_bsop_date": day, "stck_clpr": "100", "prdy_vrss": "1", **fields}


def test_repeat_ignores_other_fields_but_names_them() -> None:
    first = [bar("20250102"), bar("20250103")]

    check = judge_repeat(
        first, first, [bar("20250103", prdy_vrss="0")], shifted_start=date(2025, 1, 3)
    )

    assert check.passed
    assert "prdy_vrss" in check.detail


@pytest.mark.parametrize(
    ("again", "shifted"),
    [
        ([bar("20250102"), bar("20250103", stck_clpr="101")], [bar("20250102"), bar("20250103")]),
        ([bar("20250102")], [bar("20250102"), bar("20250103")]),
        ([bar("20250102"), bar("20250103")], [bar("20250102", stck_clpr="101"), bar("20250103")]),
        ([bar("20250102"), bar("20250103")], [bar("20250102")]),
        ([bar("20250102"), bar("20250103")], []),
    ],
)
def test_repeat_fails_on_changed_or_missing_bars(
    again: list[KisRow], shifted: list[KisRow]
) -> None:
    first = [bar("20250102"), bar("20250103")]

    assert not judge_repeat(first, again, shifted, shifted_start=date(2025, 1, 2)).passed


def test_repeat_fails_when_first_overlapping_bar_is_missing() -> None:
    first = [bar("20250102"), bar("20250103"), bar("20250106")]

    check = judge_repeat(first, first, [bar("20250106")], shifted_start=date(2025, 1, 3))

    assert not check.passed
    assert "받은 날짜가 다르다" in check.detail


def test_windows_cover_period_without_gap_or_overlap() -> None:
    start, end = TODAY - REQUIRED_HISTORY, TODAY
    found = windows(start, end)

    assert found[0][0] == start
    assert found[-1][1] == end
    assert all(b[0] - a[1] == timedelta(days=1) for a, b in itertools.pairwise(found))
    assert max(len(pd.bdate_range(a, b)) for a, b in found) == 100


@pytest.mark.parametrize(
    "settings",
    [
        Settings(
            _env_file=None,
            kis_env="real",
            kis_app_key=SecretStr("k"),
            kis_app_secret=SecretStr("s"),
        ),
        Settings(
            _env_file=None, kis_env="demo", kis_app_key=SecretStr(""), kis_app_secret=SecretStr("")
        ),
        Settings(_env_file=None, kis_env="demo", kis_app_key=None, kis_app_secret=None),
    ],
)
async def test_refuses_real_or_missing_key_before_any_call(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(**_: object) -> None:
        pytest.fail("외부 호출을 준비했다")

    monkeypatch.setattr(kis_measure.httpx2, "AsyncClient", fail)
    with pytest.raises(SystemExit, match="KIS"):
        await run(settings)


def test_dividend_stocks_are_enough() -> None:
    assert len(DIVIDEND_STOCKS) >= kis_measure.MIN_DIVIDEND_STOCKS
