from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.market.session import window_at

NY = ZoneInfo("America/New_York")
SEOUL = ZoneInfo("Asia/Seoul")


def at(text: str, zone: ZoneInfo = NY) -> float:
    return datetime.fromisoformat(text).replace(tzinfo=zone).timestamp()


def us_meta(day: str, close: str = "16:00", **fields: Any) -> dict[str, Any]:
    """야후 응답의 모양. 단축 거래일에도 애프터마켓의 끝은 20:00 으로 온다(2026-12-24 실측)"""

    def period(start: str, end: str) -> dict[str, float]:
        return {"start": at(f"{day} {start}"), "end": at(f"{day} {end}")}

    return {
        "instrumentType": "EQUITY",
        "hasPrePostMarketData": True,
        "currentTradingPeriod": {
            "pre": period("04:00", "09:30"),
            "regular": period("09:30", close),
            "post": period(close, "20:00"),
        },
        **fields,
    }


def session(code: str, meta: Any, now: float) -> str | None:
    window = window_at(code, meta, now)
    return window and window.session


@pytest.mark.parametrize(
    ("winter", "summer", "expected"),
    [
        ("17:59", "16:59", "closed"),
        ("18:00", "17:00", "pre"),
        ("23:29", "22:29", "pre"),
        ("23:30", "22:30", "regular"),
    ],
)
def test_us_opens_an_hour_earlier_in_korea_in_summer(
    winter: str, summer: str, expected: str
) -> None:
    for day, clock in (("2026-12-30", winter), ("2026-07-15", summer)):
        assert session("NVDA", us_meta(day), at(f"{day} {clock}", SEOUL)) == expected


@pytest.mark.parametrize(
    ("clock", "normal", "short"),
    [
        ("12:59", "regular", "regular"),
        ("13:00", "regular", "post"),
        ("16:59", "post", "post"),
        ("17:00", "post", "closed"),
        ("19:59", "post", "closed"),
        ("20:00", "closed", "closed"),
    ],
)
def test_us_short_day_ends_after_market_four_hours_after_close(
    clock: str, normal: str, short: str
) -> None:
    now = at(f"2026-12-24 {clock}")
    assert session("NVDA", us_meta("2026-12-24"), now) == normal
    assert session("NVDA", us_meta("2026-12-24", "13:00"), now) == short


@pytest.mark.parametrize(
    ("clock", "expected"),
    [("08:59", "closed"), ("09:00", "regular"), ("15:29", "regular"), ("15:30", "closed")],
)
@pytest.mark.parametrize("code", ["005930.KS", "247540.KQ"])
def test_domestic_has_only_regular_hours(code: str, clock: str, expected: str) -> None:
    meta = {"instrumentType": "EQUITY", "hasPrePostMarketData": False}
    assert session(code, meta, at(f"2026-12-30 {clock}", SEOUL)) == expected


@pytest.mark.parametrize(
    ("code", "fields"),
    [
        ("NQ=F", {"instrumentType": "FUTURE"}),
        ("BTC-USD", {"instrumentType": "CRYPTOCURRENCY"}),
        ("^GSPC", {"instrumentType": "INDEX"}),
        ("KRW=X", {"instrumentType": "CURRENCY"}),
        ("7203.T", {"hasPrePostMarketData": False}),
        ("NVDA", {"currentTradingPeriod": None}),
        ("NVDA", {"currentTradingPeriod": {"regular": {"start": "x"}}}),
    ],
)
def test_others_have_no_session(code: str, fields: dict[str, Any]) -> None:
    now = datetime(2026, 12, 30, 15, tzinfo=UTC).timestamp()
    assert window_at(code, us_meta("2026-12-30", **fields), now) is None


@pytest.mark.parametrize("meta", [None, [], {}])
def test_broken_meta_has_no_session(meta: Any) -> None:
    assert window_at("NVDA", meta, 0) is None
