"""한국투자증권 수정주가가 지금 쓰는 yfinance 와 같은지 실측한다(ADR 0014 결정 2). 모의투자 앱키만 받는다.

backend/ 에서 `uv run python -m app.market.kis_measure`. 결과는 마크다운으로 찍는다(키·토큰은 찍지 않는다).
서버는 이 파일을 쓰지 않는다. 절차와 통과 조건은 docs/plan/phase8-kis.md."""

import asyncio
import io
import math
import sys
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from statistics import median

import httpx2
import numpy as np
import pandas as pd
import yfinance as yf

from app.core.config import Settings, get_settings
from app.market.calendar import exchange_today
from app.market.http import ProviderError, RateLimiter, ResilientHttp, RetryPolicy
from app.market.kis import (
    BASE_URLS,
    ERROR_CODE_FIELDS,
    MAX_BARS,
    KisDaily,
    KisRow,
    KisToken,
    to_rows,
)
from app.market.threaded import ThreadedCaller
from app.market.yfinance_candles import classify

# 해마다 배당률이 0.3% 를 넘고, 원 단위 반올림이 묻힐 만큼 주가가 높은 종목
DIVIDEND_STOCKS = ("005930.KS", "005380.KS", "105560.KS", "055550.KS", "033780.KS", "030200.KS")
DIVIDEND_YEARS = 3
# 액면분할일(거래 재개일): 삼성전자 50:1, 카카오 5:1. 앞뒤에 거래정지일이 있다
SPLITS = {"005930.KS": date(2018, 5, 4), "035720.KS": date(2021, 4, 15)}
UNKNOWN_CODE = "999999"

TOLERANCE = 0.0005  # 0.05%p
MIN_EVENT = 0.003  # 이보다 작은 배당은 원 단위 반올림에 묻혀 세지 않는다
MIN_DIVIDEND_STOCKS = 5
# 10년 차트가 기본 설정에서 받는 첫 날짜(services/chart.warmup_start)보다 앞. 긴 설정은 15년쯤이다(기록만)
REQUIRED_HISTORY = timedelta(days=365 * 10 + 3 + 420)
LONG_HISTORY = timedelta(days=365 * 15)

PROBE_RATES = (1, 2, 3, 5, 10, 15, 20)
PROBE_SECONDS = 3
NO_RETRY = RetryPolicy(attempts=1)
# 3초 동안 거절되지 않은 속도도 오래 부르면 거절될 수 있다. 본 측정은 절반 속도로 끈질기게 부른다
SAFETY = 0.5
PATIENT = RetryPolicy(attempts=5, base_delay=1)
REJECTED_ATTEMPTS = 3

BAR_FIELDS = ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol")


SPLIT = "`FID_ORG_ADJ_PRC=0` 이 수정주가다(액면분할)"
DIVIDEND = "배당락의 비율 변화가 yfinance 와 0.05%p 안에서 같다"
REPEAT = "같은 과거 봉을 두 번 받으면 값이 정확히 같다"
HISTORY = "10년 전과 워밍업 봉까지 받을 수 있다"


@dataclass(frozen=True)
class Step:
    """이웃한 두 거래일 사이에 (수정주가 ÷ 원주가)가 변한 배율. 배당 1% 면 약 0.99, 5:1 분할이면 0.2, 없으면 1"""

    day: date
    kis: float
    yahoo: float
    split: bool

    @property
    def is_event(self) -> bool:
        return max(abs(self.kis - 1), abs(self.yahoo - 1)) >= MIN_EVENT

    @property
    def matches(self) -> bool:
        return abs(self.kis / self.yahoo - 1) <= TOLERANCE


@dataclass(frozen=True)
class Check:
    """passed 가 None 이면 호출이 실패해 재지 못했다. 어긋난 것과 다르다"""

    name: str
    passed: bool | None
    detail: str


@dataclass(frozen=True)
class Failed:
    """측정 항목 하나가 끝내 실패했다. 나머지 결과는 살린다"""

    reason: str


async def attempt[T](work: Awaitable[T]) -> T | Failed:
    try:
        return await work
    except ProviderError as error:
        return Failed(str(error))
    except (
        Exception
    ) as error:  # yfinance 는 여러 예외를 던진다. 내용에 무엇이 들지 몰라 이름만 남긴다
        return Failed(type(error).__name__)


def windows(start: date, end: date) -> list[tuple[date, date]]:
    """평일이 100일을 넘지 않는 구간들. 20주는 평일이 딱 100일이다"""
    span = timedelta(weeks=MAX_BARS // 5)
    result = []
    while start <= end:
        result.append((start, min(end, start + span - timedelta(days=1))))
        start += span
    return result


def row_day(row: KisRow) -> date:
    return datetime.strptime(row["stck_bsop_date"], "%Y%m%d").date()


def number(row: KisRow, field: str) -> float:
    """빈 값은 0 으로 본다"""
    return float(row.get(field) or 0)


def kis_factors(adjusted: Iterable[KisRow], raw: Iterable[KisRow]) -> dict[date, float]:
    """날짜별 수정 종가 ÷ 원주가 종가"""
    raw_close = {row_day(row): number(row, "stck_clpr") for row in raw}
    pairs = ((row_day(row), number(row, "stck_clpr")) for row in adjusted)
    return {day: close / raw_close[day] for day, close in pairs if close and raw_close.get(day)}


def yahoo_factors(frame: pd.DataFrame) -> tuple[dict[date, float], set[date]]:
    """날짜별 수정 비율과 분할일. Yahoo 의 Close 는 분할을 이미 반영했으므로 분할 배율을 따로 곱해 원주가 기준으로 맞춘다"""
    if frame.empty:
        return {}, set()
    days = pd.DatetimeIndex(frame.index).date
    splits = frame["Stock Splits"].fillna(0).to_numpy(float)
    ratio = (frame["Adj Close"] / frame["Close"]).to_numpy(float)
    factors = ratio * np.cumprod(np.where(splits > 0, splits, 1.0))
    known = np.isfinite(factors) & (factors > 0)
    return (
        {day: float(f) for day, f, ok in zip(days, factors, known, strict=True) if ok},
        {day for day, split in zip(days, splits, strict=True) if split > 0},
    )


def steps(kis: dict[date, float], yahoo: dict[date, float], split_days: set[date]) -> list[Step]:
    """두 제공처에 모두 있는 날끼리 견준다"""
    return [
        Step(
            day=day,
            kis=kis[before] / kis[day],
            yahoo=yahoo[before] / yahoo[day],
            split=any(before < split <= day for split in split_days),
        )
        for before, day in pairwise(sorted(kis.keys() & yahoo.keys()))
    ]


def judge_split(found: dict[str, list[Step]]) -> Check:
    """0 이 수정주가면 분할일의 배율이 Yahoo 와 같고, 0 과 1 의 뜻이 반대면 역수가 된다"""
    events = [(code, step) for code, items in found.items() for step in items if step.split]
    missing = [code for code, items in found.items() if not any(step.split for step in items)]
    if missing or not events:
        return Check(SPLIT, False, f"분할일을 찾지 못했다: {', '.join(missing) or '종목 없음'}")
    if all(abs(step.kis * step.yahoo - 1) <= TOLERANCE for _, step in events):
        return Check(SPLIT, False, "0 과 1 의 뜻이 반대다")
    detail = ", ".join(f"{c} {s.day} KIS {s.kis:.5f} / Yahoo {s.yahoo:.5f}" for c, s in events)
    return Check(SPLIT, all(step.matches for _, step in events), detail)


def judge_dividends(found: dict[str, list[Step]]) -> Check:
    events = {
        code: [step for step in items if step.is_event and not step.split]
        for code, items in found.items()
    }
    # KIS 에만 있는 변화도 어긋난 것으로 세지만, 견준 종목 수에는 Yahoo 배당이 있는 종목만 넣는다
    compared = [
        code
        for code, items in events.items()
        if any(abs(step.yahoo - 1) >= MIN_EVENT for step in items)
    ]
    flat = [step for items in events.values() for step in items]
    wrong = [step for step in flat if not step.matches]
    detail = f"{len(compared)}종목 {len(flat)}번 중 {len(wrong)}번 어긋남"
    if wrong and all(abs(step.kis - 1) <= TOLERANCE for step in flat):
        detail += ". KIS 는 배당을 반영하지 않는다"
    if len(compared) < MIN_DIVIDEND_STOCKS:
        detail += f". 배당 종목이 {MIN_DIVIDEND_STOCKS}개보다 적다"
    return Check(DIVIDEND, not wrong and len(compared) >= MIN_DIVIDEND_STOCKS, detail)


def judge_repeat(
    first: Sequence[KisRow],
    again: Sequence[KisRow],
    shifted: Sequence[KisRow],
    *,
    shifted_start: date,
) -> Check:
    """같은 구간을 다시 받은 것과, 구간 경계를 옮겨 받은 것이 겹치는 날에 모두 같아야 한다.
    가격과 거래량으로만 정하고, 다른 필드(전일 대비 등)의 차이는 이름만 적는다"""
    by_day = {row_day(row): row for row in first}
    same_days = [row_day(row) for row in first] == [row_day(row) for row in again]
    repeated = [(by_day[row_day(row)], row) for row in again if row_day(row) in by_day]
    overlap = [(by_day[row_day(row)], row) for row in shifted if row_day(row) in by_day]
    # 옮긴 구간과 겹치는 기간의 봉은 빠짐없이 와야 한다
    expected = sum(day >= shifted_start for day in by_day)
    bars = [
        sum(any(a.get(f) != b.get(f) for f in BAR_FIELDS) for a, b in pairs)
        for pairs in (repeated, overlap)
    ]
    others = {
        field
        for a, b in (*repeated, *overlap)
        for field in a.keys() | b.keys()
        if field not in BAR_FIELDS and a.get(field) != b.get(field)
    }
    detail = (
        f"다시 받은 {len(repeated)}봉 중 {bars[0]}봉, 경계를 옮긴 {len(overlap)}봉 중 {bars[1]}봉 다름"
        + ("" if same_days and len(overlap) == expected else ". 받은 날짜가 다르다")
        + (f". 다른 필드 차이: {', '.join(sorted(others))}" if others else "")
    )
    passed = same_days and bool(overlap) and len(overlap) == expected and not any(bars)
    return Check(REPEAT, passed, detail)


def judge_history(first_days: dict[str, date | None], start: date) -> Check:
    """구간의 첫 봉이 시작일에서 2주 안에 있어야 한다(명절 연휴가 길어야 열흘 남짓이다)"""
    limit = start + timedelta(weeks=2)
    short = [code for code, day in first_days.items() if day is None or day > limit]
    detail = f"{start} 부터 요청, 받지 못한 종목: {', '.join(short) or '없음'}"
    return Check(HISTORY, bool(first_days) and not short, detail)


def yahoo_history(code: str, start: date, end: date, timeout: float) -> pd.DataFrame:
    frame: pd.DataFrame = yf.Ticker(code).history(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        auto_adjust=False,
        actions=True,
        timeout=timeout,
    )
    return frame


type Connect = Callable[[float, int, RetryPolicy], KisDaily]
type Yahoo = Callable[[str, date, date], Awaitable[pd.DataFrame]]


@dataclass(frozen=True)
class Span:
    """한 종목의 한 기간을 두 제공처에서 받은 것"""

    adjusted: list[KisRow]
    raw: list[KisRow]
    yahoo: pd.DataFrame

    def steps(self) -> list[Step]:
        return steps(kis_factors(self.adjusted, self.raw), *yahoo_factors(self.yahoo))


@dataclass(frozen=True)
class Probe:
    rate: int
    calls: int
    errors: list[str]

    def __str__(self) -> str:
        reasons = f" ({', '.join(sorted(set(self.errors)))})" if self.errors else ""
        return f"초당 {self.rate}번: {self.calls}번 중 {len(self.errors)}번 거절{reasons}"


def progress(text: object) -> None:
    print(text, file=sys.stderr, flush=True)


async def probe_rates(connect: Connect, end: date) -> list[Probe]:
    """초당 호출 수를 올려 가며 처음 거절될 때까지 부른다. 재시도하지 않고, 거절되면 더 올리지 않는다"""
    result: list[Probe] = []
    for rate in PROBE_RATES:
        calls = rate * PROBE_SECONDS
        kis = connect(rate, calls, NO_RETRY)
        answers = await asyncio.gather(
            *(attempt(kis.window("005930", end, end, adjusted=True)) for _ in range(calls))
        )
        errors = [answer.reason for answer in answers if isinstance(answer, Failed)]
        if not result and len(errors) == calls:
            raise ProviderError(f"가장 느린 속도에서도 모두 실패했다: {errors[0]}")
        result.append(Probe(rate, calls, errors))
        progress(result[-1])
        await asyncio.sleep(1)  # 앞 단계의 호출이 다음 단계의 1초에 섞이지 않게
        if errors:
            break
    return result


async def rows_of(
    kis: KisDaily, code: str, start: date, end: date, *, adjusted: bool = True
) -> list[KisRow]:
    """한도 초과가 HTTP 200 의 실패 응답으로 오면 ResilientHttp 가 재시도하지 않으므로 여기서 다시 부른다"""
    for left in reversed(range(REJECTED_ATTEMPTS)):
        try:
            return await kis.window(short(code), start, end, adjusted=adjusted)
        except ProviderError as error:
            if error.status != 200 or not left:
                raise
        await asyncio.sleep(1)
    raise AssertionError("닿지 않는다")


async def fetch_span(kis: KisDaily, yahoo: Yahoo, code: str, start: date, end: date) -> Span:
    async def rows(adjusted: bool) -> list[KisRow]:
        parts = await asyncio.gather(
            *(rows_of(kis, code, a, b, adjusted=adjusted) for a, b in windows(start, end))
        )
        return [row for part in parts for row in part]

    adjusted, raw, frame = await asyncio.gather(rows(True), rows(False), yahoo(code, start, end))
    return Span(adjusted, raw, frame)


def short(code: str) -> str:
    return code.split(".")[0]


def succeeded[T](found: dict[str, T | Failed]) -> dict[str, T]:
    return {code: value for code, value in found.items() if not isinstance(value, Failed)}


def with_failures[T](check: Check, found: dict[str, T | Failed], *, needs_all: bool) -> Check:
    """받지 못한 종목을 적는다. 받은 것만으로 통과라 할 수 없으면 '재지 못함'이다"""
    failed = [f"{code}({v.reason})" for code, v in found.items() if isinstance(v, Failed)]
    if not failed:
        return check
    # 받지 못한 종목 때문에 조건을 못 채운 것인지, 받은 값이 어긋난 것인지 가른다
    passed = check.passed if check.passed is False or not needs_all else None
    return Check(check.name, passed, f"{check.detail}. 받지 못함: {', '.join(failed)}")


async def measure(connect: Connect, yahoo: Yahoo, today: date) -> tuple[list[Check], str]:
    """통과 조건과 마크다운 보고서. 항목 하나가 실패해도 나머지는 보고한다"""
    end = today - timedelta(days=1)  # 오늘 봉은 장중에 바뀐다
    probes = await probe_rates(connect, end)
    clean = max((probe.rate for probe in probes if not probe.errors), default=1)
    kis = connect(clean * SAFETY, 4, PATIENT)
    progress(f"본 측정을 초당 {clean * SAFETY:g}번으로 시작한다")

    async def each[T](works: dict[str, Awaitable[T]]) -> dict[str, T | Failed]:
        found = await asyncio.gather(*(attempt(work) for work in works.values()))
        return dict(zip(works, found, strict=True))

    async def first_day(code: str, start: date) -> date | None:
        rows = await rows_of(kis, code, *windows(start, end)[0])
        return row_day(rows[0]) if rows else None

    async def repeated() -> Check:
        start, stop = windows(end - timedelta(days=700), end)[0]
        shift = timedelta(weeks=4)
        first = await rows_of(kis, "005930", start, stop)
        again = await rows_of(kis, "005930", start, stop)
        shifted = await rows_of(kis, "005930", start + shift, stop + shift)
        return judge_repeat(first, again, shifted, shifted_start=start + shift)

    async def shape(code: str, start: date, stop: date) -> str:
        return describe_shape(await kis.payload(code, start, stop, adjusted=True))

    margin = timedelta(weeks=9)
    dividend_start = end - timedelta(days=365 * DIVIDEND_YEARS)
    required, long = today - REQUIRED_HISTORY, today - LONG_HISTORY
    month = timedelta(days=30)
    dividends, splits, first_days, long_days, repeat, shapes = await asyncio.gather(
        each({c: fetch_span(kis, yahoo, c, dividend_start, end) for c in DIVIDEND_STOCKS}),
        each({c: fetch_span(kis, yahoo, c, d - margin, d + margin) for c, d in SPLITS.items()}),
        each({c: first_day(c, required) for c in DIVIDEND_STOCKS}),
        each({c: first_day(c, long) for c in DIVIDEND_STOCKS}),
        attempt(repeated()),
        each(
            {
                f"없는 종목({UNKNOWN_CODE})": shape(UNKNOWN_CODE, end - month, end),
                "있는 종목의 상장 전 구간(005930, 1960년)": shape(
                    "005930", date(1960, 1, 4), date(1960, 2, 3)
                ),
            }
        ),
    )
    spans = [*succeeded(splits).items(), *succeeded(dividends).items()]
    split_steps = {code: span.steps() for code, span in succeeded(splits).items()}
    dividend_steps = {code: span.steps() for code, span in succeeded(dividends).items()}
    checks = [
        measured_split(split_steps, splits),
        measured_dividends(dividend_steps, dividends),
        Check(REPEAT, None, repeat.reason) if isinstance(repeat, Failed) else repeat,
        measured_history(first_days, required),
    ]
    verdict = {True: "통과", False: "어긋남", None: "재지 못함"}
    events = [
        (code, step)
        for found in (split_steps, dividend_steps)
        for code, items in found.items()
        for step in items
        if step.is_event or step.split
    ]
    report = [
        f"# 한국투자증권 일봉 실측 ({today})",
        "\n## 통과 조건\n",
        "| 조건 | 결과 | 내용 |\n|---|---|---|",
        *(f"| {c.name} | {verdict[c.passed]} | {c.detail} |" for c in checks),
        "\n## 배당락·분할일의 (수정주가 ÷ 원주가) 변화\n",
        "| 종목 | 날짜 | 종류 | KIS | yfinance | 같음 |\n|---|---|---|---|---|---|",
        *(
            f"| {code} | {s.day} | {'분할' if s.split else '배당'} | {s.kis:.5f} | {s.yahoo:.5f} "
            f"| {'예' if s.matches else '아니오'} |"
            for code, s in events
        ),
        "\n## 기록\n",
        *(f"- {probe}" for probe in probes),
        f"- {long} 부터 요청했을 때 첫 봉: "
        + ", ".join(f"{code} {text(day)}" for code, day in long_days.items()),
        *(f"- {code} {describe_days(span)}" for code, span in spans),
        *(f"- {code} {describe_prices(span)}" for code, span in succeeded(dividends).items()),
        *(
            f"- {code} {describe_volume(span, SPLITS[code])}"
            for code, span in succeeded(splits).items()
        ),
        *(f"- {label}: {text(found)}" for label, found in shapes.items()),
        "\n## 분할 전후 거래정지일 (거래량 0)\n",
        "| 종목 | 구분 | 날짜 | 시가 | 고가 | 저가 | 종가 | flng_cls_code | prtt_rate |",
        "|---|---|---|---|---|---|---|---|---|",
        *halted(succeeded(splits)),
    ]
    return checks, "\n".join(report)


def text(value: object) -> str:
    return f"받지 못함({value.reason})" if isinstance(value, Failed) else str(value or "없음")


def measured_split(found: dict[str, list[Step]], fetched: dict[str, Span | Failed]) -> Check:
    if not found:
        return with_failures(Check(SPLIT, None, "받은 종목이 없다"), fetched, needs_all=True)
    return with_failures(judge_split(found), fetched, needs_all=True)


def measured_dividends(found: dict[str, list[Step]], fetched: dict[str, Span | Failed]) -> Check:
    """받은 종목이 모자라면 재지 못한 것이고, 충분하면 받은 것으로 정한다"""
    check = judge_dividends(found)
    short_of_stocks = len(found) < MIN_DIVIDEND_STOCKS
    wrong = any(
        step.is_event and not step.split and not step.matches for s in found.values() for step in s
    )
    if short_of_stocks and not wrong:
        check = Check(check.name, None, check.detail)
    return with_failures(check, fetched, needs_all=short_of_stocks)


def measured_history(found: dict[str, date | Failed | None], start: date) -> Check:
    days = succeeded(found)
    if not days:
        return with_failures(Check(HISTORY, None, "받은 종목이 없다"), found, needs_all=True)
    return with_failures(judge_history(days, start), found, needs_all=True)


def describe_shape(payload: object) -> str:
    """값이 없는 응답의 모양. 없는 종목과 봉이 없는 구간을 가를 수 있는지 본다. 제공처 문구(msg1)는 옮기지 않는다"""
    if not isinstance(payload, dict):
        return "예상과 다른 응답"
    try:
        bars = f"{len(to_rows(payload))}봉"
    except ProviderError as error:
        bars = str(error)
    summary, rows = payload.get("output1"), payload.get("output2")
    filled = (
        sorted(k for k, v in summary.items() if str(v).strip(" 0."))
        if isinstance(summary, dict)
        else []
    )
    return (
        f"rt_cd={payload.get('rt_cd')!r}, {bars}, output2 "
        + (f"{len(rows)}행" if isinstance(rows, list) else "없음")
        + f", output1 에 값이 있는 필드: {', '.join(filled) or '없음'}"
    )


def describe_days(span: Span) -> str:
    """한쪽에만 있는 거래일. 비율은 둘 다 있는 날만 견주므로 빠진 봉은 여기서 본다"""
    kis = {row_day(row) for row in span.adjusted}
    raw = {row_day(row) for row in span.raw}
    yahoo = set(yahoo_factors(span.yahoo)[0])

    def listing(days: set[date]) -> str:
        shown = ", ".join(map(str, sorted(days)[:5]))
        return f"{len(days)}일" + (f"({shown}{' …' if len(days) > 5 else ''})" if days else "")

    return (
        f"KIS {len(kis)}봉, yfinance 에만 {listing(yahoo - kis)}, KIS 에만 {listing(kis - yahoo)}, "
        f"수정·원주가의 날짜 차이 {listing(kis ^ raw)}"
    )


def describe_prices(span: Span) -> str:
    """수정주가의 반올림 단위"""
    values = [
        number(row, field)
        for row in span.adjusted
        for field in ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr")
    ]
    if not values:
        return "받은 봉이 없다"
    if not all(value.is_integer() for value in values):
        return "수정주가에 소수점이 있다"
    return f"수정주가는 정수, 모든 값의 최대공약수 {math.gcd(*(int(value) for value in values))}원"


def describe_volume(span: Span, split_day: date) -> str:
    """분할 전 거래량이 원주가 기준·Yahoo(분할 반영)의 몇 배인지"""
    raw = {row_day(row): number(row, "acml_vol") for row in span.raw}
    yahoo = dict(zip(pd.DatetimeIndex(span.yahoo.index).date, span.yahoo["Volume"], strict=True))
    before = {
        row_day(row): number(row, "acml_vol") for row in span.adjusted if row_day(row) < split_day
    }

    def ratio(other: dict[date, float]) -> str:
        ratios = [volume / other[day] for day, volume in before.items() if other.get(day)]
        return f"{median(ratios):.4f}배" if ratios else "견줄 봉 없음"

    return f"분할 전 거래량(수정): 원주가 조회의 {ratio(raw)}, yfinance 의 {ratio(yahoo)}"


def halted(splits: dict[str, Span]) -> list[str]:
    fields = ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "flng_cls_code", "prtt_rate")
    return [
        f"| {code} | {label} | {row_day(row)} | "
        + " | ".join(str(row.get(field, "")) for field in fields)
        + " |"
        for code, span in splits.items()
        for label, rows in (("수정", span.adjusted), ("원주가", span.raw))
        for row in rows
        if number(row, "acml_vol") == 0
    ]


async def run(settings: Settings) -> bool:
    """실전 앱키는 거부한다. 모두 통과하면 True"""
    if settings.kis_env != "demo":
        raise SystemExit(
            "실측은 모의투자 앱키로만 한다. KIS_ENV=demo 로 두고 모의투자 앱키를 넣는다"
        )
    key, secret = settings.kis_app_key, settings.kis_app_secret
    if not (key and key.get_secret_value() and secret and secret.get_secret_value()):
        raise SystemExit("KIS_APP_KEY 와 KIS_APP_SECRET 이 비어 있다. 저장소 루트의 .env 에 넣는다")
    base_url = BASE_URLS["demo"]
    timeout = settings.http_timeout_seconds
    caller = ThreadedCaller(
        name="yfinance",
        timeout_seconds=timeout * 4,
        max_concurrency=2,
        retryable=lambda error: classify(error) == "retry",
    )
    try:
        async with httpx2.AsyncClient(timeout=timeout) as client:
            token = KisToken(
                ResilientHttp(
                    client, name="kis", retry=NO_RETRY, error_code_fields=ERROR_CODE_FIELDS
                ),
                base_url=base_url,
                app_key=key,
                app_secret=secret,
            )
            await token.headers()  # 발급 시간이 호출 한도 측정에 섞이지 않게 먼저 받는다

            def connect(per_second: float, concurrency: int, retry: RetryPolicy) -> KisDaily:
                http = ResilientHttp(
                    client,
                    name="kis",
                    max_concurrency=concurrency,
                    retry=retry,
                    limiter=RateLimiter(per_second),
                    error_code_fields=ERROR_CODE_FIELDS,
                )
                return KisDaily(http, token, base_url=base_url)

            def yahoo(code: str, start: date, end: date) -> Awaitable[pd.DataFrame]:
                return caller.run(yahoo_history, code, start, end, timeout)

            today = exchange_today("005930.KS", datetime.now(UTC))
            checks, report = await measure(connect, yahoo, today)
    finally:
        caller.close()
    print(report)
    return all(check.passed is True for check in checks)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # 윈도우에서 파일로 넘기면 기본이 cp949 다
    try:
        passed = asyncio.run(run(get_settings()))
    except ProviderError as error:
        raise SystemExit(f"실측하지 못했다: {error}") from None
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
