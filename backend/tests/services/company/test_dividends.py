from datetime import date

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import Candle, DailyCandles, Dividend
from app.services.company.dividends import DividendService
from tests.services.chart.test_chart import FakeCandles, service

TODAY = date(2026, 12, 15)


class Paying(FakeCandles):
    def __init__(self, paid: list[Dividend], close: float = 200) -> None:
        super().__init__()
        self.paid, self.close = paid, close

    async def daily(self, code: str, start: date, end: date) -> DailyCandles:
        bar = Candle(t=date(2026, 12, 11), o=1, h=1, l=1, c=self.close, v=1)
        return DailyCandles(candles=[bar], dividends=self.paid)


def get(source: FakeCandles, to: str = "2026-12-15") -> Response:
    app = create_app()
    app.state.dividend_service = DividendService(service(source), today=lambda: TODAY)
    # lifespan 을 켜지 않아 외부를 부르지 않는다
    return TestClient(app).get(f"/api/symbols/aapl/dividends?to={to}")


def test_sums_and_yield() -> None:
    days = [date(2024 + q // 4, q % 4 * 3 + 1, 5) for q in range(12)]  # 분기마다 3년
    body = get(Paying([Dividend(t=t, amount=0.1) for t in days])).json()
    assert body["years"] == [
        {"year": year, "amount": 0.4, "count": 4} for year in (2026, 2025, 2024)
    ]
    assert [d["t"] for d in body["recent"]] == [t.isoformat() for t in days[:3:-1]]
    assert body["last"] == "2026-12-11"
    assert (body["trailing"], body["trailing_count"], body["trailing_yield"]) == (0.4, 4, 0.002)


def test_past_end_has_no_yield() -> None:
    """지난 끝일의 수정주가는 그 뒤의 배당까지 빠져 있다"""
    paid = Paying([Dividend(t=date(2026, 10, 5), amount=1)])
    assert get(paid, to="2026-12-08").json()["trailing_yield"] == 0.005
    body = get(paid, to="2026-12-07").json()
    assert (body["trailing"], body["trailing_yield"]) == (1, None)


def test_stopped_dividend_and_non_positive_close() -> None:
    old = [Dividend(t=date(2020, 1, 5), amount=1)]
    body = get(Paying(old)).json()
    assert (body["trailing"], body["trailing_yield"]) == (0, 0)
    assert get(Paying(old, close=-37)).json()["trailing_yield"] is None


def test_no_dividend() -> None:
    body = get(Paying([])).json()
    assert body["years"] == body["recent"] == []
    assert body["last"] is body["trailing"] is body["trailing_yield"] is None


@pytest.mark.parametrize(
    ("error", "status"), [(CandlesNotFoundError("X"), 404), (ProviderError("secret"), 502)]
)
def test_failures(error: Exception, status: int) -> None:
    response = get(FakeCandles(error))
    assert response.status_code == status
    assert "secret" not in response.text
