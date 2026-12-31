"""거래소 현지 날짜. 일봉 날짜(Candle.t)는 거래소 현지 날짜라, '오늘 봉(장중이라 아직 바뀌는 봉)'도 그 시간대로 정한다."""

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

# yfinance 코드 접미사·지수 → 거래소 시간대. 없으면 미국(뉴욕): 미국 주식·CME 선물(CL=F·GC=F·SI=F)
_SUFFIX_ZONES = {
    "KS": "Asia/Seoul",
    "KQ": "Asia/Seoul",
    "T": "Asia/Tokyo",
    "HK": "Asia/Hong_Kong",
    "SS": "Asia/Shanghai",
    "SZ": "Asia/Shanghai",
    "TW": "Asia/Taipei",
    "TWO": "Asia/Taipei",
}
_INDEX_ZONES = {
    "^KS11": "Asia/Seoul",
    "^KQ11": "Asia/Seoul",
    "^N225": "Asia/Tokyo",
    "^HSI": "Asia/Hong_Kong",
    "^STOXX50E": "Europe/Zurich",
}
_CRYPTO = re.compile(
    r"-(USD|KRW|EUR|JPY|GBP)$"
)  # BTC-USD, BTC-KRW. 종류주(BRK-B)·신주인수권(-WTA)과 구별한다
CRYPTO_ZONE = "UTC"  # 쉬는 날이 없고 야후가 UTC 자정에 봉을 나눈다
CURRENCY_ZONE = "Europe/London"  # 야후가 환율(KRW=X)의 봉을 나누는 기준. 2026-12-31 실측
DEFAULT_ZONE = "America/New_York"


def is_crypto(code: str) -> bool:
    return _CRYPTO.search(code.upper()) is not None


def exchange_zone(code: str) -> ZoneInfo:
    upper = code.upper()
    if is_crypto(upper):
        return ZoneInfo(CRYPTO_ZONE)
    if upper.endswith("=X"):
        return ZoneInfo(CURRENCY_ZONE)
    suffix = upper.rsplit(".", 1)[1] if "." in upper else ""
    return ZoneInfo(_INDEX_ZONES.get(upper) or _SUFFIX_ZONES.get(suffix) or DEFAULT_ZONE)


def exchange_today(code: str, now: datetime) -> date:
    """now(시간대가 있는 시각)를 그 종목 거래소의 날짜로"""
    return now.astimezone(exchange_zone(code)).date()
