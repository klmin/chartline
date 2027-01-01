"""시장 심리 게이지(미국 ADR 0029, 한국 ADR 0047): 다섯 값이 최근 1년 중 어느 위치인지의 평균. 0 은 공포, 10 은 탐욕.

지금 분위기를 요약하는 참고값이다. 과거 시험에서 공포에 사고 탐욕에 파는 규칙은 맞지 않았다. 매매 신호로 쓰지 않는다."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.analysis.indicators import Series, sma

RANK_WINDOW = 252  # 약 1년
TREND_PERIOD = 125
VIX_PERIOD = 50
CREDIT_DAYS = 20
RELATIVE_DAYS = 60
VOLATILITY_DAYS, WON_PERIOD = 20, 50

SP500, VIX, SP500_ETF = "^GSPC", "^VIX", "SPY"
HIGH_YIELD, TREASURY, EMERGING, EQUAL_WEIGHT = "HYG", "IEF", "EEM", "RSP"
SYMBOLS = (SP500, VIX, SP500_ETF, HIGH_YIELD, TREASURY, EMERGING, EQUAL_WEIGHT)
KOSPI, KOSDAQ, WON = "^KS11", "^KQ11", "KRW=X"
KOSPI_ETF, KOREA_TREASURY = "069500.KS", "114260.KS"
KOREA_SYMBOLS = (KOSPI, KOSDAQ, WON, KOSPI_ETF, KOREA_TREASURY)
MIN_BARS = TREND_PERIOD + RANK_WINDOW - 1  # 가장 긴 준비 구간 뒤로 1년치


@dataclass(frozen=True)
class Factor:
    """value 는 비율(0.01 = 1%), score 는 0~10. 준비 구간은 NaN"""

    name: str
    basis: str
    value: Series
    score: Series


def percentile_score(values: Series, window: int = RANK_WINDOW) -> Series:
    """그 봉까지 window 개 중 순위(같은 값은 평균 순위) ÷ window * 10. 뒤의 봉은 쓰지 않는다"""
    return pd.Series(values).rolling(window).rank(pct=True).to_numpy(np.float64) * 10


def distance(close: Series, period: int) -> Series:
    """이동평균에서 떨어진 비율"""
    return close / sma(close, period) - 1


def excess_return(close: Series, base: Series, days: int) -> Series:
    """days 봉 동안의 수익률에서 base 의 수익률을 뺀 것"""
    result = np.full(len(close), np.nan)
    result[days:] = close[days:] / close[:-days] - base[days:] / base[:-days]
    return result


def factors(closes: Mapping[str, Series]) -> list[Factor]:
    """closes 는 SYMBOLS 의 종가. 모두 같은 날짜로 맞추고 MIN_BARS 개 이상이어야 마지막 봉의 점수가 나온다"""
    vix = distance(closes[VIX], VIX_PERIOD)
    credit = excess_return(closes[HIGH_YIELD], closes[TREASURY], CREDIT_DAYS)
    emerging = excess_return(closes[EMERGING], closes[SP500_ETF], RELATIVE_DAYS)
    breadth = excess_return(closes[EQUAL_WEIGHT], closes[SP500_ETF], RELATIVE_DAYS)
    trend = distance(closes[SP500], TREND_PERIOD)
    return [
        Factor(
            "S&P 500 추세",
            f"S&P 500 지수가 최근 {TREND_PERIOD}일 평균보다 얼마나 높은가. 높을수록 탐욕",
            trend,
            percentile_score(trend),
        ),
        # 변동성은 낮을수록 탐욕이다
        Factor(
            "변동성 (VIX)",
            f"앞으로 주가가 크게 흔들릴 것으로 보는 정도(VIX)가 최근 {VIX_PERIOD}일 평균보다 얼마나 높은가. "
            "낮을수록 탐욕",
            vix,
            percentile_score(-vix),
        ),
        Factor(
            "하이일드 회사채와 국채 비교",
            f"신용등급이 낮아 이자가 높은 회사채(HYG)가 안전한 미 국채(IEF)보다 {CREDIT_DAYS}일 동안 "
            "얼마나 더 올랐나. 더 올랐을수록 탐욕",
            credit,
            percentile_score(credit),
        ),
        Factor(
            "신흥국과 미국 주식 비교",
            f"신흥국 주식(EEM)이 S&P 500(SPY)보다 {RELATIVE_DAYS}일 동안 얼마나 더 올랐나. "
            "더 올랐을수록 탐욕",
            emerging,
            percentile_score(emerging),
        ),
        Factor(
            "여러 종목이 고르게 오르는지",
            f"S&P 500 을 모두 같은 비중으로 담은 ETF(RSP)가 큰 회사 위주인 ETF(SPY)보다 {RELATIVE_DAYS}일 동안 "
            "얼마나 더 올랐나. 더 올랐을수록 탐욕",
            breadth,
            percentile_score(breadth),
        ),
    ]


def volatility(close: Series, days: int) -> Series:
    """days 봉 동안 하루 등락(로그)의 표준편차"""
    moves = pd.Series(np.log(close)).diff()
    return moves.rolling(days).std().to_numpy(np.float64)


def korea_factors(closes: Mapping[str, Series]) -> list[Factor]:
    """closes 는 KOREA_SYMBOLS 의 종가. 조건은 factors 와 같다"""
    kospi = distance(closes[KOSPI], TREND_PERIOD)
    kosdaq = distance(closes[KOSDAQ], TREND_PERIOD)
    swing = distance(volatility(closes[KOSPI], VOLATILITY_DAYS), VIX_PERIOD)
    won = distance(closes[WON], WON_PERIOD)
    stocks = excess_return(closes[KOSPI_ETF], closes[KOREA_TREASURY], CREDIT_DAYS)
    return [
        Factor(
            "코스피 추세",
            f"코스피가 최근 {TREND_PERIOD}일 평균보다 얼마나 높은가. 높을수록 탐욕",
            kospi,
            percentile_score(kospi),
        ),
        Factor(
            "코스닥 추세",
            f"코스닥이 최근 {TREND_PERIOD}일 평균보다 얼마나 높은가. 높을수록 탐욕",
            kosdaq,
            percentile_score(kosdaq),
        ),
        Factor(
            "변동성 (코스피)",
            f"최근 {VOLATILITY_DAYS}일 동안 코스피가 출렁인 정도가 그 {VIX_PERIOD}일 평균보다 얼마나 큰가. "
            "작을수록 탐욕",
            swing,
            percentile_score(-swing),
        ),
        Factor(
            "원/달러 환율",
            f"원/달러 환율이 최근 {WON_PERIOD}일 평균보다 얼마나 높은가. "
            "낮을수록(원화가 강할수록) 탐욕",
            won,
            percentile_score(-won),
        ),
        Factor(
            "주식과 국채 비교",
            f"코스피 200 ETF(KODEX 200)가 안전한 국채(KODEX 국고채3년)보다 {CREDIT_DAYS}일 동안 "
            "얼마나 더 올랐나. 더 올랐을수록 탐욕",
            stocks,
            percentile_score(stocks),
        ),
    ]


@dataclass(frozen=True)
class Gauge:
    symbols: tuple[str, ...]
    factors: Callable[[Mapping[str, Series]], list[Factor]]


US, KOREA = Gauge(SYMBOLS, factors), Gauge(KOREA_SYMBOLS, korea_factors)


def total_score(parts: list[Factor]) -> Series:
    """같은 비중의 평균. 하나라도 없으면 NaN"""
    return np.mean([part.score for part in parts], axis=0)
