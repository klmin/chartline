"""yfinance 일봉 어댑터(ADR 0003). yfinance 는 동기 라이브러리라 스레드에서 돌리고, 동시 수·타임아웃·재시도를 여기서 건다."""

import math
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf
from numpy.typing import NDArray

from app.market.calendar import is_crypto
from app.market.fixed import PRICE_SCALE
from app.market.http import DEFAULT_RETRY, ProviderError, RetryPolicy
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles, Dividend
from app.market.threaded import ThreadedCaller

# yfinance 는 기본으로 오류를 로그만 남기고 빈 표를 돌려준다. 예외로 받아야 재시도·404 를 가를 수 있다
yf.config.debug.hide_exceptions = False

SATURDAY = 5

# 수정 비율의 이웃한 두 봉 차이가 이보다 작으면 제공처의 오차다. 25개 종목에서 오차는 2.4e-6 이하, 배당은 4.7e-5 이상이었다
RATIO_NOISE = 1e-5

Fetch = Callable[[str, date, date, float], pd.DataFrame]


def fetch_history(code: str, start: date, end: date, timeout: float) -> pd.DataFrame:
    """분할·배당을 반영한 수정주가. end 는 yfinance 에서 제외라 하루 더한다.
    auto_adjust 를 끄고 직접 조정한다: 켜면 Adj Close 의 오차가 봉마다 다르게 들어간다(adjust).
    keepna: 기본값이면 거래량까지 0 인 빈 봉(지수)을 yfinance 가 미리 버려 빠진 날을 알 수 없다"""
    frame: pd.DataFrame = yf.Ticker(code).history(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        interval="1d",
        auto_adjust=False,
        actions=True,  # 배당금. 가격은 adjust 가 직접 조정한다
        keepna=True,
        timeout=timeout,
    )
    return adjust(frame)


def adjust(frame: pd.DataFrame) -> pd.DataFrame:
    """OHLC 에 수정 비율(Adj Close / Close)을 곱한다. 분할은 제공처가 Close 에 이미 반영했다.

    비율은 배당락 사이에서 일정해야 하는데, Yahoo 의 Adj Close 는 봉마다·요청마다 1e-6 쯤 다르다.
    그대로 곱하면 원래 같던 가격이 달라져 피벗과 지정가 체결이 요청마다 바뀐다 → 배당락 사이는 중앙값 하나로 맞춘다.
    중앙값도 요청마다 1e-7 쯤 다르다. 원주가(Yahoo 는 float32 로 준다)와 비율이 둘 다 24비트면 곱과 합이 float64 에서
    반올림되지 않아, 비율이 얼마든 "저점의 평균 = 저가" 같은 동점이 그대로 남는다 → 비율을 float32 로 줄인다"""
    if frame.empty:
        return frame
    raw = (frame["Adj Close"] / frame["Close"]).to_numpy(float)
    start = first_adjustable(raw)
    frame, ratio = frame.iloc[start:], steady(raw[start:]).astype(np.float32)
    prices = ["Open", "High", "Low", "Close"]
    adjusted = {name: frame[name] * ratio.astype(float) for name in prices}
    result = frame.assign(**adjusted, Amount=amount(frame))
    result.attrs["cut"] = start > 0
    return result


def first_adjustable(ratio: NDArray[np.float64]) -> int:
    """수정 비율이 0 이하인 마지막 봉의 다음 번호. 그 앞은 수정주가를 알 수 없어 쓰지 않는다.
    Yahoo 는 분할 전 단위의 배당을 분할이 반영된 종가에서 빼, 배당이 종가보다 크면 비율이 음수가 된다
    (SK하이닉스 2002-12-27 이전). 가격이 음수인 날(2020년 WTI)은 비율이 1 이라 남는다"""
    broken = np.flatnonzero(ratio <= 0)
    return int(broken[-1]) + 1 if broken.size else 0


def amount(frame: pd.DataFrame) -> pd.Series:
    """거래대금 어림: (고가+저가+종가)÷3 * 거래량. 제공처가 거래대금을 주지 않는다.
    배당을 반영하기 전 가격을 쓴다 — 거래량은 배당과 상관없어 수정주가를 곱하면 오래된 날일수록 작아진다.
    분할은 제공처가 가격과 거래량에 함께 반영해 곱이 그대로다"""
    return (frame["High"] + frame["Low"] + frame["Close"]) / 3 * frame["Volume"]


def to_coins(frame: pd.DataFrame) -> pd.DataFrame:
    """코인의 거래량을 수량으로 바꾼다. 야후는 코인만 거래량을 금액으로 준다(BTC-KRW 가 BTC-USD 의 환율 배다)"""
    if frame.empty:
        return frame
    price = (frame["High"] + frame["Low"] + frame["Close"]) / 3
    return frame.assign(Amount=frame["Volume"], Volume=frame["Volume"] / price)


def scaled(frame: pd.DataFrame, scale: int) -> pd.DataFrame:
    """가격의 단위를 바꾼다(PRICE_SCALE). 거래량이 있는 종목에는 쓰지 않는다 — 거래대금은 그대로 둔다"""
    if frame.empty:
        return frame
    return frame.assign(**{name: frame[name] * scale for name in ("Open", "High", "Low", "Close")})


def steady(ratio: NDArray[np.float64]) -> NDArray[np.float64]:
    """이웃한 값의 차이가 RATIO_NOISE 이하로 이어지는 구간을 중앙값 하나로 바꾼다. 빈 값(NaN)은 그대로 둔다"""
    result = ratio.copy()
    known = np.flatnonzero(np.isfinite(ratio))
    values = ratio[known]
    jumps = np.flatnonzero(np.abs(np.diff(values)) > RATIO_NOISE * np.abs(values[:-1])) + 1
    for run in np.split(known, jumps):
        if run.size:
            result[run] = np.median(ratio[run])
    return result


def _number(value: Any) -> float | None:
    number = float(value)
    return number if math.isfinite(number) else None


def to_dividends(frame: pd.DataFrame) -> list[Dividend]:
    if "Dividends" not in frame:
        return []
    if frame.attrs.get("cut"):  # 첫 봉의 배당이 앞의 수정 비율을 깨뜨린 것이라 단위가 다르다
        frame = frame.iloc[1:]
    paid = {
        day: amount
        for day, value in zip(pd.DatetimeIndex(frame.index).date, frame["Dividends"], strict=True)
        if (amount := _number(value)) is not None and amount > 0
    }
    return [Dividend(t=day, amount=paid[day]) for day in sorted(paid)]


def to_daily(frame: pd.DataFrame, *, weekends: bool = False) -> DailyCandles:
    """인덱스는 거래소 시간대의 자정이라 .date 가 곧 현지 거래일이다. OHLC 가 비거나 무한대이거나 모두 0 인 행은
    봉으로 쓰지 않고(NaN 을 응답에 넣지 않는다) missing 에 날짜만 남긴다. 주말의 빈 행은 거래일이 아니라 뺀다(달러인덱스는 일요일마다 온다). 쉬지 않는 코인은 weekends 로 남긴다.
    같은 날짜가 겹치면(yfinance 가 장중 마지막 봉을 한 번 더 붙이는 경우) 값이 있는 마지막 행만 남긴다"""
    if frame.empty:
        return DailyCandles()
    days = pd.DatetimeIndex(frame.index).date
    volumes = frame["Volume"] if "Volume" in frame else pd.Series([None] * len(frame))
    amounts = frame["Amount"] if "Amount" in frame else pd.Series([None] * len(frame))
    candles: dict[date, tuple[Candle, float | None]] = {}
    empty: set[date] = set()
    for day, *ohlc, volume, traded in zip(
        days,
        frame["Open"],
        frame["High"],
        frame["Low"],
        frame["Close"],
        volumes,
        amounts,
        strict=True,
    ):
        o, h, l, c = (_number(x) for x in ohlc)  # noqa: E741
        if o is None or h is None or l is None or c is None or not (o or h or l or c):
            empty.add(day)
            continue
        v = None if volume is None else _number(volume)
        candle = Candle(t=day, o=o, h=h, l=l, c=c, v=v)
        candles[day] = candle, None if traded is None else _number(traded)
    rows = [candles[day] for day in sorted(candles)]
    return DailyCandles(
        candles=[candle for candle, _ in rows],
        amounts=[traded for _, traded in rows],
        missing=sorted(
            day for day in empty - candles.keys() if weekends or day.weekday() < SATURDAY
        ),
        dividends=to_dividends(frame),
        cut=bool(frame.attrs.get("cut")),
    )


class YFinanceCandles:
    name = "yfinance"

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 4,
        retry: RetryPolicy = DEFAULT_RETRY,
        fetch: Fetch = fetch_history,
    ) -> None:
        self._timeout = timeout_seconds
        self._caller = ThreadedCaller(
            name=self.name,
            timeout_seconds=timeout_seconds * 2,
            max_concurrency=max_concurrency,
            retry=retry,
            retryable=lambda error: classify(error) == "retry",
        )
        self._fetch = fetch

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        try:
            frame = await self._caller.run(self._fetch, code, start, end, self._timeout)
        except ProviderError:
            raise
        except Exception as error:  # 재시도하지 않는 예외: 종목이 없거나 그 기간에 봉이 없다
            if classify(error) == "not-found":
                raise CandlesNotFoundError(code) from None
            return DailyCandles()
        if is_crypto(code):
            return to_daily(to_coins(frame), weekends=True)
        if scale := PRICE_SCALE.get(code):
            frame = scaled(frame, scale)
        return to_daily(frame)

    def close(self) -> None:
        self._caller.close()


def classify(error: Exception) -> str:
    """yfinance 예외 → not-found(404) | empty(종목은 있고 그 기간에 봉이 없다) | retry

    - YFTzMissingError·YFTickerMissingError: 종목 자체가 없다
    - YFPricesMissingError: 시간대(=종목)는 찾았는데 그 기간 봉이 없다(주말·휴장만 고른 기간).
      다만 yfinance 는 Yahoo 오류 응답(crumb 실패 등)에도 이 예외를 던져 장애와 구별되지 않는다 → 빈 결과는 캐시하지 않는다(ChartService)
    - HTTP 404: 없음. 401 은 쿠키·crumb 인증 실패(일시 장애)에도 오므로 재시도하고, 끝내 실패하면 502 로 둔다
      (없는 종목을 장애로 보이는 편이 장애를 "없는 종목"으로 보이는 것보다 낫다. 없는 티커는 보통 YFTzMissingError 로 온다)
    """
    name = type(error).__name__
    if name in ("YFTzMissingError", "YFTickerMissingError"):
        return "not-found"
    if name == "YFPricesMissingError":
        return "empty"
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status == 404:
        return "not-found"
    return "retry"
