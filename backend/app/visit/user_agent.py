"""User-Agent 에서 봇과 기기, 브라우저를 어림한다. 통계에 쓸 만큼만 보고 판 번호는 버린다."""

import re

_BOT = re.compile(
    r"bot|crawl|spider|slurp|headless|lighthouse|preview|scrap|https?:|curl|wget|python|axios|okhttp",
    re.IGNORECASE,
)
_TABLET = re.compile(r"iPad|Tablet|Android(?!.*Mobile)")
_MOBILE = re.compile(r"Mobi|iPhone|Android")
# 크롬을 바탕으로 만든 브라우저는 Chrome 과 Safari 도 적는다. 좁은 이름부터 본다
_BROWSERS = (
    ("카카오톡", re.compile("KAKAOTALK")),
    ("네이버 앱", re.compile(r"NAVER\(")),
    ("웨일", re.compile("Whale/")),
    ("삼성 인터넷", re.compile("SamsungBrowser/")),
    ("엣지", re.compile("Edg")),
    ("오페라", re.compile("OPR/")),
    ("파이어폭스", re.compile("Firefox/|FxiOS/")),
    ("크롬", re.compile("Chrome/|CriOS/")),
    ("사파리", re.compile("Safari/")),
)


def is_bot(user_agent: str) -> bool:
    return not user_agent or _BOT.search(user_agent) is not None


def device_of(user_agent: str) -> str:
    """아이패드의 사파리는 맥이라고 알려 PC 로 센다"""
    if _TABLET.search(user_agent):
        return "태블릿"
    return "휴대폰" if _MOBILE.search(user_agent) else "PC"


def browser_of(user_agent: str) -> str:
    return next((name for name, pattern in _BROWSERS if pattern.search(user_agent)), "기타")
