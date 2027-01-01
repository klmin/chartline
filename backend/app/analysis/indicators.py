"""표준 지표(ADR 0004: TA-Lib). 프레임워크·네트워크를 모르는 순수 함수다.

입력은 봉 순서대로의 float 배열, 출력은 같은 길이 배열이고 값이 없는 앞부분(워밍업)은 NaN 이다
(앞으로 옮겨 그리는 선행스팬만 옮긴 만큼 길다 — ichimoku).
JSON 으로 내보낼 때 NaN 은 null 로 바꾼다(to_nullable). 정의와 함정은 docs/plan/phase1-chart.md "지표".
"""

from dataclasses import dataclass
from itertools import pairwise

import numpy as np
import numpy.typing as npt
import talib
from talib import MA_Type  # type: ignore[attr-defined]  # 0.8 타입 정보가 MA_Type 을 내보내지 않는다

Series = npt.NDArray[np.float64]
SEED_DECAY = 14  # ln(1e6) ≈ 13.8: 재귀 평활의 시작점 영향이 e^-14(≈1e-6) 아래가 되는 감쇠 배수


def _f64(values: npt.ArrayLike) -> Series:
    return np.ascontiguousarray(values, dtype=np.float64)


def sma(close: npt.ArrayLike, period: int) -> Series:
    """n 일 단순 평균. 앞 n-1 개는 NaN"""
    return _f64(talib.SMA(_f64(close), timeperiod=period))


def ema(close: npt.ArrayLike, period: int) -> Series:
    """alpha = 2/(n+1). 첫 값은 앞 n 개의 SMA 로 시드한다(TA-Lib). 앞 n-1 개는 NaN"""
    return _f64(talib.EMA(_f64(close), timeperiod=period))


@dataclass(frozen=True)
class Bands:
    upper: Series
    middle: Series
    lower: Series


def bbands(close: npt.ArrayLike, period: int, k: float) -> Bands:
    """SMA(n) ± k·모표준편차(ddof=0, TA-Lib)"""
    upper, middle, lower = talib.BBANDS(
        _f64(close), timeperiod=period, nbdevup=k, nbdevdn=k, matype=MA_Type.SMA
    )
    return Bands(_f64(upper), _f64(middle), _f64(lower))


def rsi(close: npt.ArrayLike, period: int) -> Series:
    """Wilder 평활 RSI. 하락이 한 번도 없으면 100, 상승이 없으면 0.

    상승·하락이 모두 0(시작부터 완전 횡보)인 구간은 도구마다 값이 다르다(설치한 TA-Lib 0.8.4 는 50,
    TradingView 는 100 이라는 보고가 있다). 정의되지 않는 값이라 NaN 으로 둔다. Wilder 평균은 한 번 0 이 아니게 되면
    다시 정확히 0 이 되지 않으므로, '시작부터 그 봉까지 가격 변화가 없었다'와 같은 조건이다."""
    values = _f64(close)
    out = _f64(talib.RSI(values, timeperiod=period))
    unchanged = np.cumsum(np.abs(np.diff(values, prepend=values[:1]))) == 0  # 빈 입력이면 빈 마스크
    out[unchanged] = np.nan
    return out


@dataclass(frozen=True)
class Macd:
    macd: Series
    signal: Series
    histogram: Series


def macd(close: npt.ArrayLike, fast: int, slow: int, signal: int) -> Macd:
    """MACD = EMA(fast) - EMA(slow), 시그널 = MACD 의 EMA(signal), 히스토그램 = MACD - 시그널.

    TA-Lib 은 MACD 선도 시그널이 나오는 봉(slow + signal - 2)부터 값을 준다 — 앞부분은 NaN"""
    m, s, h = talib.MACD(_f64(close), fastperiod=fast, slowperiod=slow, signalperiod=signal)
    return Macd(_f64(m), _f64(s), _f64(h))


@dataclass(frozen=True)
class Stochastic:
    k: Series
    d: Series


def stochastic(
    high: npt.ArrayLike,
    low: npt.ArrayLike,
    close: npt.ArrayLike,
    period: int,
    smooth: int,
    signal: int,
) -> Stochastic:
    """Slow 스토캐스틱: %K = SMA(smooth) of 100·(종가 - n일 최저)/(n일 최고 - n일 최저), %D = SMA(signal) of %K.

    TA-Lib 은 %K 도 %D 가 나오는 봉(period + smooth + signal - 2 번째)부터 준다 — 앞부분은 NaN.
    n일 최고와 최저가 같으면 0/0 이라 정의되지 않는데 TA-Lib 은 0(과매도처럼 보인다)을 준다.
    그 봉이 평균에 드는 %K·%D 를 모두 NaN 으로 둔다"""
    h, low_, c = _f64(high), _f64(low), _f64(close)
    k, d = talib.STOCH(
        h,
        low_,
        c,
        fastk_period=period,
        slowk_period=smooth,
        slowk_matype=MA_Type.SMA,
        slowd_period=signal,
        slowd_matype=MA_Type.SMA,
    )
    k, d = _f64(k), _f64(d)
    bars = np.arange(len(c))
    flat = talib.MAX(h, timeperiod=period) == talib.MIN(low_, timeperiod=period)
    since_flat = bars - np.maximum.accumulate(np.where(flat, bars, -np.inf))
    k[since_flat < smooth] = np.nan
    d[since_flat < smooth + signal - 1] = np.nan
    return Stochastic(k, d)


@dataclass(frozen=True)
class Ichimoku:
    """displacement 는 구름을 앞으로 옮긴 봉 수. span_a·span_b 는 옮긴 자리에 맞춘 값이라 입력보다 그만큼 길다"""

    displacement: int
    conversion: Series
    base: Series
    span_a: Series
    span_b: Series


def ichimoku(
    high: npt.ArrayLike, low: npt.ArrayLike, conversion: int, base: int, span: int
) -> Ichimoku:
    """일목균형표(ADR 0030). 선은 n봉 최고가와 최저가의 가운데, 선행스팬 1 은 전환선과 기준선의 평균이다.

    i 번째 선행스팬은 i - displacement 번째 봉까지의 시세로 정해진다. 오늘을 첫 봉으로 세어 base - 1 봉 옮긴다.
    후행스팬은 뒤에 나온 종가라 여기서 주지 않는다(화면이 캔들을 옮겨 그린다)"""
    h, low_ = _f64(high), _f64(low)

    def middle(period: int) -> Series:
        return _f64(talib.MIDPRICE(h, low_, timeperiod=period))

    lead = np.full(base - 1, np.nan)
    fast, slow = middle(conversion), middle(base)
    return Ichimoku(
        displacement=len(lead),
        conversion=fast,
        base=slow,
        span_a=np.concatenate([lead, (fast + slow) / 2]),
        span_b=np.concatenate([lead, middle(span)]),
    )


def atr(high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, period: int) -> Series:
    """Wilder ATR. TR = max(고-저, |고-전일종가|, |저-전일종가|), 첫 값은 2번째 봉부터 n 개 TR 의 평균이고
    이후 avg = (avg·(n-1) + TR) / n (TA-Lib). 첫 봉은 전일 종가가 없어 쓰지 않는다 → 앞 n 개는 NaN"""
    return _f64(talib.ATR(_f64(high), _f64(low), _f64(close), timeperiod=period))


def volume_ma(volume: npt.ArrayLike, period: int) -> Series:
    """거래량 n 일 단순 평균. 거래량이 없는 봉(NaN)이 든 창만 NaN 이다.

    TA-Lib SMA 는 NaN 을 한 번 만나면 누적합이 깨져 그 뒤가 전부 NaN 이 된다(거래량은 빠진 봉이 있다).
    그래서 창마다 평균을 따로 낸다 — 정의는 SMA 와 같다(test_indicators 가 TA-Lib SMA 와 같은지 본다)"""
    values = _f64(volume)
    out = np.full(len(values), np.nan)
    if 0 < period <= len(values):
        out[period - 1 :] = np.lib.stride_tricks.sliding_window_view(values, period).mean(axis=1)
    return out


def vwap(
    high: npt.ArrayLike,
    low: npt.ArrayLike,
    close: npt.ArrayLike,
    volume: npt.ArrayLike,
    sessions: npt.ArrayLike,
) -> Series:
    """거래량 가중 평균가. 봉의 (고가 + 저가 + 종가) / 3 을 거래량으로 가중해 sessions 가 같은 봉끼리 누적한다.

    거래량을 모르는 봉(NaN)은 세지 않는다. 그 세션에서 아직 거래가 없었으면 NaN 이다"""
    traded = np.nan_to_num(_f64(volume))
    amount = (_f64(high) + _f64(low) + _f64(close)) / 3 * traded
    out = np.full(len(traded), np.nan)
    days = np.asarray(sessions)
    edges = [0, *(np.flatnonzero(days[1:] != days[:-1]) + 1), len(days)]
    for start, end in pairwise(edges):
        total = np.cumsum(traded[start:end])
        np.divide(np.cumsum(amount[start:end]), total, out=out[start:end], where=total > 0)
    return out


def to_nullable(values: Series, digits: int = 6) -> list[float | None]:
    """JSON 용: NaN·Infinity 는 None, 나머지는 반올림(부동소수 잡음 제거)"""
    return [round(float(v), digits) if np.isfinite(v) else None for v in values]
