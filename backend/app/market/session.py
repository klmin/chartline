"""국내와 미국 주식·ETF 의 장 구분: 프리마켓, 정규장, 애프터마켓, 장 마감(phase6-market-overview.md).

미국은 야후가 준 그날의 구간(currentTradingPeriod)을 쓴다. 서머타임과 단축 거래일이 들어 있다. 휴장일에도 장이 열린
것으로 올 수 있어(ADR 0026) 구간 안에 거래가 있을 때만 그 장으로 본다. 국내는 서울 시각으로 정한다."""

from collections.abc import Sequence
from datetime import datetime, time, timedelta
from typing import Any, NamedTuple

from app.market.calendar import exchange_zone
from app.market.schemas import Session

KRX = (".KS", ".KQ")
KRX_HOURS = (time(9), time(15, 30))  # 야후는 늘 15:00 에 끝난다고 준다(2026-12 실측)
# 야후는 단축 거래일에도 애프터마켓이 20:00 까지라고 주지만 거래는 17:00 에 끝난다(2026-12-24 실측)
POST_LENGTH = timedelta(hours=4).total_seconds()
CLOSING_PRINT = timedelta(minutes=10).total_seconds()  # 종가는 장이 끝난 몇 초 뒤의 시각으로 온다


class Window(NamedTuple):
    """지금이 들어 있는 구간 [start, end). 시각은 유닉스 초. 장이 열리지 않는 때면 closed 이고 시각이 없다"""

    session: Session
    start: float = 0
    end: float = 0

    def holds(self, at: float) -> bool:
        return self.start <= at < self.end


CLOSED = Window("closed")


def window_at(code: str, meta: Any, now: float) -> Window | None:
    """장을 구분하지 않는 종목(코인, 지수, 환율, 선물, 다른 나라)이거나 구간이 없으면 None"""
    try:
        if meta["instrumentType"] not in ("EQUITY", "ETF"):
            return None
        if code.endswith(KRX):
            windows = [_krx_window(code, now)]
        elif meta["hasPrePostMarketData"] is True:
            windows = _us_windows(meta["currentTradingPeriod"])
        else:
            return None
    except (LookupError, TypeError, ValueError):
        return None
    return next((w for w in windows if w.holds(now)), CLOSED)


def _krx_window(code: str, now: float) -> Window:
    zone = exchange_zone(code)
    day = datetime.fromtimestamp(now, zone).date()
    start, end = (datetime.combine(day, at, zone).timestamp() for at in KRX_HOURS)
    return Window("regular", start, end)


def _us_windows(periods: Any) -> list[Window]:
    start, end = (float(periods["regular"][edge]) for edge in ("start", "end"))
    return [
        Window("pre", float(periods["pre"]["start"]), start),
        Window("regular", start, end),
        Window("post", end, min(float(periods["post"]["end"]), end + POST_LENGTH)),
    ]


def is_regular_close(window: Window, at: float) -> bool:
    """프리마켓이나 애프터마켓에 받은 현재값이 정규장 종가인지. 시간외 가격이면 종가를 몰라 등락을 낼 수 없다"""
    grace = {"pre": 0, "post": CLOSING_PRINT}.get(window.session)
    return grace is not None and at < window.start + grace


def last_trade(
    window: Window, times: Sequence[float], closes: Sequence[float | None]
) -> tuple[float, float] | None:
    """구간 안의 마지막 (시각, 가격)"""
    trades = [
        (at, price)
        for at, price in zip(times, closes, strict=False)
        if price is not None and window.holds(at)
    ]
    return max(trades, default=None)
