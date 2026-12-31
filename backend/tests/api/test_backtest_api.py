from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.analysis.backtest import Rules
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.search import SymbolSearch
from app.services.chart.backtest import BacktestService
from tests.services.chart.test_backtest import backtests
from tests.services.chart.test_chart import FakeCandles
from tests.services.chart.test_chart_lines import WaveCandles, service

URL = "/api/symbols/005930.ks/backtest"


def client(candles: FakeCandles) -> TestClient:
    app = create_app()
    app.state.backtest_service = backtests(candles)
    return TestClient(app)  # lifespan 을 켜지 않아 외부를 부르지 않는다


def test_backtest() -> None:
    response = client(WaveCandles()).get(
        URL, params={"from": "2026-06-01", "to": "2026-12-15", "take": 1, "cost": 0}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["symbol"]["code"] == "005930.KS"
    assert body["rules"] == {"version": 1, "take": 1.0, "max_hold": 60, "cost": 0.0}
    assert body["formula"]["params"]["steps"] == 3
    assert body["summary"]["trade_count"] == len(body["trades"]) > 0
    assert set(body["trades"][0]) == {
        "fills",
        "end_date",
        "end_price",
        "reason",
        "return_rate",
        "bars_held",
    }


def test_trade_formula() -> None:
    query = {"from": "2026-06-01", "to": "2026-12-15", "formula": "breakout", "params": "reward:1"}
    response = client(WaveCandles()).get(URL, params=query)

    assert response.status_code == 200
    body = response.json()
    assert body["formula"]["name"] == "breakout"
    assert body["formula"]["params"]["reward"] == 1
    assert body["rules"]["take"] is None
    assert body["summary"]["any_day"]["trade_count"] > 0


def test_formulas_with_backtest_are_listed_in_openapi() -> None:
    query = create_app().openapi()["paths"]["/api/symbols/{code}/backtest"]["get"]["parameters"]
    formula = next(p for p in query if p["name"] == "formula")
    assert formula["schema"]["enum"] == ["split_buy", "pullback", "breakout", "oversold"]


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    candles = WaveCandles()
    seen: list[tuple[date, date, Rules]] = []
    run = BacktestService.run

    async def spy(self, code, start, end, request, rules):  # type: ignore[no-untyped-def]
        seen.append((start, end, rules))
        return await run(self, code, start, end, request, rules)

    monkeypatch.setattr(BacktestService, "run", spy)
    today = date.today()
    api = client(candles)
    assert api.get(URL).status_code == 200
    assert api.get(URL, params={"to": today + timedelta(days=900)}).status_code == 200
    assert seen == [(today - timedelta(days=5 * 365), today, Rules())] * 2
    assert {code for code, _, _ in candles.calls} == {"005930.KS"}


@pytest.mark.parametrize(
    "params",
    [
        {"take": "0.4"},
        {"take": "nan"},
        {"max_hold": "4"},
        {"max_hold": "251"},
        {"cost": "-0.001"},
        {"cost": "0.03"},
        {"params": "steps:9"},
        {"formula": "breakout", "params": "steps:3"},
        {"formula": "breakout", "take": "2"},
        {"formula": "fibonacci"},
        {"formula": "nope"},
        {"from": "2026-12-02", "to": "2026-12-01"},
        {"from": "2010-01-01", "to": "2026-12-01"},
        {"from": "0001-01-01", "to": "0001-01-05"},
        {"to": "0003-01-05"},
    ],
)
def test_invalid_input_is_422(params: dict[str, str]) -> None:
    candles = WaveCandles()
    assert client(candles).get(URL, params=params).status_code == 422
    assert candles.calls == []


@pytest.mark.parametrize(
    ("error", "status"),
    [(CandlesNotFoundError("X"), 404), (ProviderError("yfinance: timeout"), 502)],
)
def test_provider_errors(error: Exception, status: int) -> None:
    response = client(FakeCandles(error)).get(URL)
    assert response.status_code == status
    assert "yfinance" not in response.text


def test_app_wires_backtest_to_chart_service() -> None:
    app = create_app()
    app.state.symbol_search = SymbolSearch([])
    app.state.overview_service = None
    app.state.chart_service = service(WaveCandles())
    with TestClient(app) as running:
        response = running.get(URL, params={"from": "2026-06-01", "to": "2026-12-11"})
    assert response.status_code == 200
    assert response.json()["trades"]
