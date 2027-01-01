"""지표 쿼리 파라미터 파싱('ma=5,20,60', 'bb=20,2', 'macd=12,26,9'). 상한은 phase1-chart.md "API" — 계산이 폭주하지 않게 막는다."""

import re

from app.analysis import formulas
from app.services.chart.schemas import IndicatorRequest, LineRequest

MAX_LINES = 6  # MA·EMA 각각 최대 개수
PERIOD_MIN, PERIOD_MAX = 2, 250
# EMA·RSI·MACD·ATR 은 기간의 7~14배를 워밍업으로 받는다(IndicatorRequest.warmup_bars) — 받는 봉이 폭주하지 않게 더 낮게 묶는다
RECURSIVE_MAX = 100


class InvalidIndicatorParam(ValueError):  # noqa: N818 — API 422 로 바뀌는 입력 오류
    pass


def _ints(name: str, text: str, count: int | None = None, upper: int = PERIOD_MAX) -> list[int]:
    parts = [p.strip() for p in text.split(",")]
    try:
        values = [int(p) for p in parts]
    except ValueError:
        raise InvalidIndicatorParam(f"{name}: 정수를 쉼표로 이어 쓴다") from None
    if count is not None and len(values) != count:
        raise InvalidIndicatorParam(f"{name}: 값 {count}개가 필요하다")
    if not all(PERIOD_MIN <= v <= upper for v in values):
        raise InvalidIndicatorParam(f"{name}: 기간은 {PERIOD_MIN}~{upper}")
    return values


def _periods(name: str, text: str | None, upper: int = PERIOD_MAX) -> tuple[int, ...]:
    if not text:
        return ()
    values = sorted(set(_ints(name, text, upper=upper)))
    if len(values) > MAX_LINES:
        raise InvalidIndicatorParam(f"{name}: 최대 {MAX_LINES}개")
    return tuple(values)


def parse_indicators(
    *,
    ma: str | None = None,
    ema: str | None = None,
    bb: str | None = None,
    rsi: int | None = None,
    macd: str | None = None,
    volume_ma: int | None = None,
    stoch: str | None = None,
    ichimoku: str | None = None,
    atr: int | None = None,
) -> IndicatorRequest:
    bands = None
    if bb:
        period, _, k = bb.partition(",")
        try:
            k_value = float(k)
        except ValueError:
            raise InvalidIndicatorParam("bb: '기간,배수' 꼴(20,2)") from None
        if not 0.5 <= k_value <= 5:
            raise InvalidIndicatorParam("bb: 배수는 0.5~5")
        bands = (_ints("bb", period, 1)[0], k_value)
    lines = None
    if macd:
        fast, slow, signal = _ints("macd", macd, 3, upper=RECURSIVE_MAX)
        if fast >= slow:
            raise InvalidIndicatorParam("macd: 빠른 기간 < 느린 기간")
        lines = (fast, slow, signal)
    stochastic = None
    if stoch:
        k_period, k_smooth, d_period = _ints("stoch", stoch, 3)
        stochastic = (k_period, k_smooth, d_period)
    cloud = None
    if ichimoku:
        conversion, base, span = _ints("ichimoku", ichimoku, 3)
        if not conversion < base < span:
            raise InvalidIndicatorParam("ichimoku: 전환선 < 기준선 < 선행스팬 2 기간")
        cloud = (conversion, base, span)
    for name, value, upper in (
        ("rsi", rsi, RECURSIVE_MAX),
        ("atr", atr, RECURSIVE_MAX),
        ("volume_ma", volume_ma, PERIOD_MAX),
    ):
        if value is not None and not PERIOD_MIN <= value <= upper:
            raise InvalidIndicatorParam(f"{name}: 기간은 {PERIOD_MIN}~{upper}")
    return IndicatorRequest(
        ma=_periods("ma", ma),
        ema=_periods("ema", ema, upper=RECURSIVE_MAX),
        bb=bands,
        rsi=rsi,
        macd=lines,
        volume_ma=volume_ma,
        stoch=stochastic,
        ichimoku=cloud,
        atr=atr,
    )


MAX_LINE_PARAMS_TEXT = 200
# 이름과 값을 나눠 각각 검사한다 — 공백·이름을 한 식에 넣으면 역추적이 입력 길이의 제곱으로 는다(CodeQL)
PARAM_NAME = re.compile(r"[a-z_]+")
PARAM_VALUE = re.compile(r"[+-]?\d+(?:\.\d+)?")  # 10진수만(1_000·1e3·nan 은 받지 않는다)


def parse_line_params(formula_name: str, text: str | None) -> LineRequest:
    """'left:5,right:5,tol:0.5' → 범위 검사를 마친 계산식 파라미터. 형식·이름·범위가 틀리면 InvalidIndicatorParam"""
    formula = formulas.get(formula_name)
    given: dict[str, float] = {}
    for part in filter(None, (p.strip() for p in (text or "").split(","))):
        name, _, value = (x.strip() for x in part.partition(":"))
        if not (PARAM_NAME.fullmatch(name) and PARAM_VALUE.fullmatch(value)):
            raise InvalidIndicatorParam(
                f"{formula_name}: '이름:값' 을 쉼표로 이어 쓴다(값은 10진수)"
            )
        if name in given:
            raise InvalidIndicatorParam(f"{formula_name}: {name} 를 두 번 썼다")
        given[name] = float(value)
    try:
        return LineRequest(formula, formula.resolve(given))
    except ValueError as error:
        raise InvalidIndicatorParam(str(error)) from None


def parse_line_option(
    option: str, formula_name: str, on: bool, text: str | None
) -> LineRequest | None:
    """켠 금액선의 요청. 끄고 파라미터만 준 요청은 InvalidIndicatorParam"""
    if on:
        return parse_line_params(formula_name, text)
    if text:
        raise InvalidIndicatorParam(f"{option}_params 는 {option}=true 와 함께 쓴다")
    return None
