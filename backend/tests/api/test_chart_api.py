from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle
from app.market.search import SymbolSearch
from app.services.chart import ChartService
from tests.market.fakes import FakeSource, stock
from tests.services.test_chart import CANDLE, FakeCandles


@pytest.fixture
def candles() -> FakeCandles:
    return FakeCandles()


@pytest.fixture
def client(candles: FakeCandles) -> Iterator[TestClient]:
    app = create_app()
    app.state.symbol_search = SymbolSearch([FakeSource([stock("005930.KS", "삼성전자")])])
    app.state.chart_service = ChartService(
        candles, app.state.symbol_search, TtlCache[str, list[Candle]](ttl_seconds=60)
    )
    with TestClient(app) as client:
        yield client


def test_chart(client: TestClient, candles: FakeCandles) -> None:
    response = client.get(
        "/api/symbols/005930.ks/chart", params={"from": "2026-01-02", "to": "2026-12-14"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "symbol": {"code": "005930.KS", "name": "삼성전자", "market": "KOSPI", "kind": "stock"},
        "interval": "1d",
        "adjusted": True,
        "source": "fake",
        "candles": [{"t": "2026-12-14", "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 10.0}],
        "indicators": {"ma": {}, "ema": {}, "bb": None, "volume_ma": {}, "rsi": None, "macd": None},
    }
    assert candles.calls == [("005930.KS", date(2026, 1, 2), date(2026, 12, 14))]
    assert CANDLE.t.isoformat() == "2026-12-14"


def test_default_range_is_one_year_to_today(client: TestClient, candles: FakeCandles) -> None:
    client.get("/api/symbols/CL=F/chart")

    _, start, end = candles.calls[0]
    assert end == date.today()
    assert end - start == timedelta(days=365)


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/symbols/AAPL/chart", {"from": "2026-12-15", "to": "2026-12-01"}),  # 거꾸로
        ("/api/symbols/AAPL/chart", {"from": "2010-01-01", "to": "2026-12-01"}),  # 10년 넘음
        ("/api/symbols/AAPL/chart", {"from": "not-a-date"}),
        ("/api/symbols/AA!PL/chart", {}),  # 코드에 허용하지 않는 문자
        ("/api/symbols/" + "A" * 21 + "/chart", {}),
    ],
)
def test_rejects_invalid_params(client: TestClient, path: str, params: dict[str, str]) -> None:
    """형식이 틀린 입력은 422. 404 는 형식은 맞는데 제공처에 없는 코드다"""
    assert client.get(path, params=params).status_code == 422


def test_disallowed_code_is_422(client: TestClient) -> None:
    assert client.get("/api/symbols/A B/chart").status_code == 422


@pytest.mark.parametrize(
    ("error", "status"),
    [(CandlesNotFoundError("X"), 404), (ProviderError("yfinance: timeout"), 502)],
)
def test_provider_errors(
    client: TestClient, candles: FakeCandles, error: Exception, status: int
) -> None:
    candles.error = error

    response = client.get("/api/symbols/ZZZZ/chart")

    assert response.status_code == status
    assert "yfinance" not in response.text  # 제공처 내부 메시지를 그대로 내보내지 않는다


def test_chart_with_indicators(client: TestClient, candles: FakeCandles) -> None:
    response = client.get(
        "/api/symbols/AAPL/chart",
        params={
            "from": "2026-12-01",
            "to": "2026-12-14",
            "ma": "20,5",
            "bb": "20,2",
            "rsi": 14,
            "macd": "12,26,9",
            "volume_ma": 20,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body["indicators"]["ma"]) == {"5", "20"}
    assert body["indicators"]["bb"]["period"] == 20
    assert body["indicators"]["macd"]["slow"] == 26
    _, start, _ = candles.calls[0]
    assert start < date(2026, 12, 1) - timedelta(days=250)  # 워밍업 봉을 더 받는다


@pytest.mark.parametrize(
    "params",
    [
        {"ma": "1"},
        {"ma": "251"},
        {"ma": "5,10,20,30,40,50,60"},
        {"ma": "a,b"},
        {"bb": "20"},
        {"bb": "20,9"},
        {"rsi": 1},
        {"rsi": 101},
        {"ema": "20,101"},
        {"macd": "12,101,9"},
        {"macd": "26,12,9"},
        {"macd": "12,26"},
        {"volume_ma": 999},
    ],
)
def test_rejects_invalid_indicator_params(client: TestClient, params: dict[str, str | int]) -> None:
    assert client.get("/api/symbols/AAPL/chart", params=params).status_code == 422
