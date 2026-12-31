import pytest

from app.visit.user_agent import browser_of, device_of, is_bot

WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)"
GALAXY = "Mozilla/5.0 (Linux; Android 15; SM-S931N) AppleWebKit/537.36 (KHTML, like Gecko)"


@pytest.mark.parametrize(
    ("user_agent", "device", "browser"),
    [
        (WINDOWS, "PC", "크롬"),
        (f"{WINDOWS} Edg/140.0.0.0", "PC", "엣지"),
        (f"{WINDOWS} Whale/4.30.0.0", "PC", "웨일"),
        ("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0", "PC", "파이어폭스"),
        (f"{IPHONE} Version/19.0 Mobile/15E148 Safari/604.1", "휴대폰", "사파리"),
        (f"{IPHONE} CriOS/140.0 Mobile/15E148 Safari/604.1", "휴대폰", "크롬"),
        (f"{IPHONE} Mobile/15E148 KAKAOTALK 11.0.0", "휴대폰", "카카오톡"),
        (f"{IPHONE} Mobile/15E148 Safari/605.1 NAVER(inapp; search; 2000; 12.0)", "휴대폰", "네이버 앱"),
        (f"{GALAXY} SamsungBrowser/28.0 Chrome/130.0 Mobile Safari/537.36", "휴대폰", "삼성 인터넷"),
        (f"{GALAXY} Chrome/140.0.0.0 Safari/537.36", "태블릿", "크롬"),
        ("Something/1.0", "PC", "기타"),
    ],
)  # fmt: skip
def test_people(user_agent: str, device: str, browser: str) -> None:
    assert not is_bot(user_agent)
    assert (device_of(user_agent), browser_of(user_agent)) == (device, browser)


@pytest.mark.parametrize(
    "user_agent",
    [
        "",
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)",
        "facebookexternalhit/1.1; kakaotalk-scrap/1.0; +https://devtalk.kakao.com/",
        WINDOWS.replace("Chrome", "HeadlessChrome"),
        "python-requests/2.32",
    ],
)
def test_bots(user_agent: str) -> None:
    assert is_bot(user_agent)
