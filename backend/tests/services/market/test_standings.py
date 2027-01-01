from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles
from app.services.batches import RETRY_SECONDS
from app.services.market.standings import MAX_FAILURES, StandingService, is_halted

TODAY = date(2026, 12, 31)


def bar(ago: int, close: float = 100, volume: float | None = 5, *, last: date = TODAY) -> Candle:
    day = last - timedelta(days=ago)
    return Candle(t=day, o=close, h=close * 2, l=close, c=close, v=volume)


def bars(count: int, last: date = TODAY) -> DailyCandles:
    return DailyCandles(candles=[bar(i, last=last) for i in reversed(range(count))])


class Setup:
    def __init__(self, now: datetime = datetime(2026, 12, 31, 3, tzinfo=UTC)) -> None:
        self.time = 0.0
        self.source = AsyncMock()
        self.source.name = "fake"
        self.service = StandingService(
            self.source,
            TtlCache(ttl_seconds=7200, clock=lambda: self.time),
            concurrency=2,
            now=lambda: now,
            clock=lambda: self.time,
        )


def test_api_keeps_the_order_and_leaves_unknown_empty() -> None:
    setup = Setup()

    async def daily(code: str, start: date, end: date) -> DailyCandles:
        if code == "NOPE":
            raise CandlesNotFoundError(code)
        return bars(30)

    setup.source.daily.side_effect = daily
    app = create_app(Settings(_env_file=None))
    app.state.standing_service = setup.service
    client = TestClient(app)

    for _ in range(2):
        response = client.get("/api/market/standings?codes=NOPE,005930.ks")
    assert response.json()["items"] == [
        {"code": "NOPE", "standing": None, "failed": False},
        {
            "code": "005930.KS",
            "standing": {
                "as_of": "2026-12-31",
                "rsi": None,
                "from_ma20": 0,
                "from_ma60": None,
                "from_high": -0.5,  # 차트처럼 장중 고가에서 잰다
            },
            "failed": False,
        },
    ]
    assert setup.source.daily.await_count == 2
    assert setup.source.daily.await_args.args == ("005930.KS", date(2024, 12, 31), TODAY)


def test_halted_stock_has_bars_without_trades() -> None:
    """야후는 멈춘 종목(019490.KS)에 옛 가격과 거래량 0 인 봉을 날마다 준다"""
    halted = [bar(i, volume=5 if i > 14 else 0) for i in reversed(range(40))]
    resting = [bar(i, volume=5 if i > 13 else 0) for i in reversed(range(40))]
    assert is_halted(halted, TODAY)
    assert not is_halted(resting, TODAY)
    assert not is_halted([bar(1, 100, 0), bar(0, 101, 0)], TODAY)  # 환율
    assert is_halted([bar(i, volume=0) for i in reversed(range(112))], TODAY)  # 016790.KQ
    assert is_halted([bar(15, volume=None)], TODAY)


async def test_failure_keeps_the_last_value_and_says_so() -> None:
    setup = Setup()
    setup.source.daily.return_value = bars(30)
    before = (await setup.service.standings(["AAPL"])).items[0]
    setup.source.daily.side_effect = ProviderError("장애")
    setup.time = 7201
    after, new = (await setup.service.standings(["AAPL", "MSFT"])).items

    assert (before.failed, after.failed, new.failed) == (False, True, True)
    assert after.standing == before.standing is not None
    assert new.standing is None

    setup.source.daily.side_effect = None
    setup.time += RETRY_SECONDS + 1
    assert not (await setup.service.standings(["AAPL"])).items[0].failed


async def test_empty_answer_is_a_failure() -> None:
    """yfinance 는 야후의 오류 응답에도 빈 결과를 준다"""
    setup = Setup()
    setup.source.daily.return_value = DailyCandles()
    assert (await setup.service.standings(["AAPL"])).items[0].failed


@pytest.mark.parametrize("healthy", [0, 1])
async def test_stops_asking_a_broken_provider(healthy: int) -> None:
    """성공이 섞여도 멈추고, 1분 뒤에 다시 부른다"""
    setup = Setup()

    async def daily(code: str, start: date, end: date) -> DailyCandles:
        if int(code[:6]) % 3 < healthy:
            return bars(30)
        raise ProviderError("장애")

    setup.source.daily.side_effect = daily
    found = await setup.service.standings([f"{n:06}.KS" for n in range(40)])
    assert sum(not item.failed for item in found.items) <= 2
    calls = setup.source.daily.await_count
    assert calls <= MAX_FAILURES + 3
    await setup.service.standings(["AAPL"])
    assert setup.source.daily.await_count == calls
    setup.time = 61
    setup.source.daily.side_effect = None
    setup.source.daily.return_value = bars(30)
    assert not (await setup.service.standings(["MSFT"])).items[0].failed


async def test_today_is_the_day_of_each_exchange() -> None:
    """서울이 15일째인 때 뉴욕은 아직 14일째다"""
    setup = Setup(datetime(2026, 12, 31, 16, tzinfo=UTC))
    setup.source.daily.return_value = bars(30, last=date(2026, 12, 17))
    seoul, new_york = (await setup.service.standings(["005930.KS", "AAPL"])).items
    assert (seoul.standing is None, new_york.standing is None) == (True, False)
