import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.analysis.indicators import sma
from app.core.cache import TtlCache
from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import MinuteBar
from app.services.chart.minutes import (
    SHOWN_BARS,
    WARMUP_BARS,
    Minutes,
    MinuteService,
    first_shown,
    group,
    opening,
    session_vwap,
)
from app.services.chart.schemas import IndicatorRequest

NEW_YORK = ZoneInfo("America/New_York")
SEOUL = ZoneInfo("Asia/Seoul")


def bar(at: datetime, c: float = 2, v: float | None = 1) -> MinuteBar:
    return MinuteBar(t=at, o=1, h=c + 1, l=c - 1, c=c, v=v)


BAR = bar(datetime(2026, 12, 31, 14, 30, tzinfo=UTC), v=None)


def series(count: int, minutes: int, start: datetime) -> list[MinuteBar]:
    return [bar(start + timedelta(minutes=minutes * i), c=i + 2) for i in range(count)]


@pytest.fixture
def source() -> AsyncMock:
    source = AsyncMock()
    source.name = "시세"
    source.bars.return_value = [BAR]
    return source


@pytest.fixture
def service(source: AsyncMock) -> MinuteService:
    return MinuteService(source, TtlCache(ttl_seconds=60))


async def test_asks_for_bars_the_provider_has(service: MinuteService, source: AsyncMock) -> None:
    for minutes in Minutes:
        assert (await service.chart("AAPL", minutes)).minutes == minutes
    await service.chart("AAPL", Minutes.M1)
    assert [call.args for call in source.bars.await_args_list] == [
        ("AAPL", "7d", 1),
        ("AAPL", "7d", 1),
        ("AAPL", "1mo", 5),
        ("AAPL", "60d", 5),
        ("AAPL", "60d", 30),
        ("AAPL", "1y", 60),
        ("AAPL", "730d", 60),
        ("AAPL", "730d", 60),
    ]


@pytest.mark.parametrize(
    ("opened", "count", "minutes", "expected"),
    [
        (datetime(2026, 12, 31, 9, 30, tzinfo=NEW_YORK), 7, 240, ["09:30", "13:30"]),
        (datetime(2026, 12, 30, 9, tzinfo=SEOUL), 6, 120, ["09:00", "11:00", "13:00"]),
        (datetime(2026, 12, 31, 0, tzinfo=UTC), 24, 240, [f"{h:02}:00" for h in range(0, 24, 4)]),
        # 전날 18시에 열어 17시에 닫는 선물. 쉬는 시간의 앞뒤를 섞지 않는다
        (
            datetime(2026, 12, 30, 18, tzinfo=NEW_YORK),
            23,
            240,
            ["18:00", "22:00", "02:00", "06:00", "10:00", "14:00"],
        ),
        (
            datetime(2026, 12, 31, 7, 20, tzinfo=NEW_YORK),
            7,
            60,
            [f"{h:02}:20" for h in range(7, 14)],
        ),
        (datetime(2026, 12, 31, 9, 15, tzinfo=SEOUL), 7, 240, ["09:15", "13:15"]),
    ],
)
def test_groups_from_the_opening(
    opened: datetime, count: int, minutes: int, expected: list[str]
) -> None:
    grouped = group(series(count, 60, opened), minutes, 60)
    assert [f"{item.t:%H:%M}" for item in grouped] == expected
    assert {item.t.utcoffset() for item in grouped} == {opened.utcoffset()}


def test_rare_bar_in_the_break_does_not_move_the_opening() -> None:
    """선물은 쉬는 17시에도 드물게 봉이 온다"""
    start = datetime(2026, 12, 1, 18, tzinfo=NEW_YORK)
    days = [item for day in range(20) for item in series(23, 60, start + timedelta(days=day))]
    rare = bar(datetime(2026, 12, 21, 17, tzinfo=NEW_YORK))
    assert opening([*days, rare], 60) == 18 * 3600


def test_group_merges_prices_and_known_volumes() -> None:
    at = datetime(2026, 12, 31, 9, 31, tzinfo=NEW_YORK)  # 첫 거래가 늦어도 9:30 부터 센다
    first, second, third = (at + timedelta(minutes=i) for i in range(3))
    merged = group([bar(first, 5, 3), bar(second, 9, None), bar(third, 4)], 3, 1)
    assert merged == [
        MinuteBar(t=at.replace(minute=30), o=1, h=10, l=4, c=9, v=3),
        MinuteBar(t=at.replace(minute=33), o=1, h=5, l=3, c=4, v=1),
    ]
    assert group([bar(first, v=None)], 3, 1)[0].v is None


def test_latest_price_joins_its_bar() -> None:
    """장중에는 마지막 가격이 봉의 시작이 아닌 시각으로 한 번 더 온다"""
    at = datetime(2026, 12, 31, 10, tzinfo=NEW_YORK)
    merged = group([bar(at, 5), bar(at.replace(minute=3, second=27), 8, 0)], 5, 5)
    assert [(item.t, item.c, item.v) for item in merged] == [(at, 8, 1)]


def test_repeated_hour_is_one_bar() -> None:
    hours = series(4, 60, datetime(2026, 11, 1, 4, tzinfo=UTC))
    local = [item.model_copy(update={"t": item.t.astimezone(NEW_YORK)}) for item in hours]
    assert [f"{item.t:%H:%M}" for item in group(local, 60, 60)] == ["00:00", "01:00", "02:00"]


def test_vwap_restarts_when_the_market_opens() -> None:
    """선물의 하루는 전날 18시에 시작한다. 자정에는 이어진다"""
    first = series(46, 30, datetime(2026, 12, 29, 18, tzinfo=NEW_YORK))
    second = series(46, 30, datetime(2026, 12, 30, 18, tzinfo=NEW_YORK))
    values = session_vwap([*first, *second], 30, 30)
    assert values
    assert values[0] == values[46] == 2
    assert values[45] == values[91] == pytest.approx(sum(range(2, 48)) / 46)
    # 장 중간부터 받은 첫날은 비운다
    assert session_vwap([*first[12:], *second], 30, 30) == [None] * 34 + values[46:]
    # 첫 봉의 거래량이 오지 않아도 거래가 적은 때라 둔다
    quiet = session_vwap([*first, second[0].model_copy(update={"v": 0}), *second[1:]], 30, 30)
    assert quiet
    assert quiet[46:48] == [None, 3]


def test_vwap_is_built_from_the_received_bars() -> None:
    bars = series(12, 5, datetime(2026, 12, 30, 9, tzinfo=SEOUL))
    fine, coarse = session_vwap(bars, 5, 5), session_vwap(bars, 10, 5)
    assert fine
    assert coarse == fine[1::2]
    assert len(group(bars, 10, 5)) == len(coarse)


def test_vwap_is_empty_on_a_day_without_the_opening_volume() -> None:
    """야후는 가격이 움직인 첫 봉에도 거래량 0 을 줄 때가 있다. 개장 거래가 빠지면 그날 끝까지 틀린다"""
    first, second = (series(6, 5, datetime(2026, 12, day, 9, tzinfo=SEOUL)) for day in (29, 30))
    unknown = second[0].model_copy(update={"v": 0})
    values = session_vwap([*first, unknown, *second[1:]], 10, 5)
    assert values
    assert None not in values[:3]
    assert values[3:] == [None] * 3


def test_vwap_is_empty_when_the_first_day_lacks_the_opening_bar() -> None:
    first, second = (series(6, 5, datetime(2026, 12, day, 9, tzinfo=SEOUL)) for day in (29, 30))
    values = session_vwap([*first[1:], *second], 5, 5)
    assert values
    assert values[:5] == [None] * 5
    assert None not in values[5:]


def test_no_vwap_without_volume_or_for_long_bars() -> None:
    bars = series(6, 60, datetime(2026, 12, 30, 9, tzinfo=SEOUL))
    assert session_vwap(bars, 60, 60) is None
    assert session_vwap([item.model_copy(update={"v": None}) for item in bars], 30, 30) is None
    assert session_vwap([], 30, 30) is None


def test_shows_whole_days() -> None:
    bars = series(3 * 1440, 1, datetime(2026, 12, 29, tzinfo=UTC))
    assert first_shown(bars) == 2 * 1440
    assert first_shown(bars[:-1000]) == 1440
    assert first_shown(bars[:SHOWN_BARS]) == 0


async def test_indicators_use_bars_before_the_shown_ones(
    service: MinuteService, source: AsyncMock
) -> None:
    source.bars.return_value = bars = series(5 * 1440, 1, datetime(2026, 12, 27, tzinfo=UTC))
    request = IndicatorRequest(ma=(120,), rsi=14)
    chart = await service.chart("BTC-USD", Minutes.M1, request)

    shown = len(chart.bars)
    assert chart.bars == bars[-shown:]
    expected = sma(np.array([item.c for item in bars], dtype=np.float64), 120)[-shown:]
    assert chart.indicators.ma["120"] == pytest.approx(expected.tolist())
    assert chart.indicators.rsi
    assert len(chart.indicators.rsi.values) == shown
    assert None not in chart.indicators.rsi.values
    assert shown + WARMUP_BARS < len(bars)


async def test_vwap_lines_up_with_the_shown_bars(service: MinuteService, source: AsyncMock) -> None:
    source.bars.return_value = bars = [
        item
        for day in range(1, 29)
        for item in series(390, 1, datetime(2026, 12, day, 9, tzinfo=SEOUL))
    ]
    chart = await service.chart("005930.KS", Minutes.M1)
    assert len(bars) > len(chart.bars) + WARMUP_BARS
    assert chart.vwap
    assert len(chart.vwap) == len(chart.bars)
    assert chart.vwap[0] == chart.vwap[390] == 2  # 저마다 그날의 첫 봉이다
    assert chart.vwap[389] == pytest.approx(sum(range(2, 392)) / 390)


async def test_same_requests_share_one_fetch(service: MinuteService, source: AsyncMock) -> None:
    await asyncio.gather(*(service.chart("AAPL", Minutes.M5) for _ in range(5)))
    source.bars.assert_awaited_once()


async def test_empty_answer_is_asked_again(service: MinuteService, source: AsyncMock) -> None:
    source.bars.return_value = []
    request = IndicatorRequest(ma=(5,))
    assert (await service.chart("AAPL", Minutes.M5, request)).bars == []
    source.bars.return_value = [BAR]
    assert (await service.chart("AAPL", Minutes.M5)).bars == [BAR]


@pytest.mark.parametrize(
    ("error", "status"), [(CandlesNotFoundError("X"), 404), (ProviderError("x"), 502)]
)
def test_api(service: MinuteService, source: AsyncMock, error: Exception, status: int) -> None:
    app = create_app(Settings(_env_file=None))
    app.state.minute_service = service
    url = "/api/symbols/aapl/minutes"
    with TestClient(app) as client:
        answer = client.get(f"{url}?ma=5,20").json()
        assert answer["minutes"] == 5
        assert answer["bars"][0] == {
            "t": "2026-12-31T14:30:00Z",
            "o": 1.0,
            "h": 3.0,
            "l": 1.0,
            "c": 2.0,
            "v": None,
        }
        assert answer["indicators"]["ma"] == {"5": [None], "20": [None]}
        source.bars.side_effect = error
        assert client.get(f"{url}?minutes=240").status_code == status
        assert client.get(f"{url}?minutes=7").status_code == 422
        assert client.get(f"{url}?ma=1").status_code == 422
