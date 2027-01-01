from datetime import date
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.market.http import ProviderError
from app.market.schemas import Results
from app.services.company.feeds import DailyLimitError
from app.services.company.financials import CompanyResults
from app.services.market.financials import FinancialsService
from tests.services.company.test_financials import statement

ANNUAL = statement(2025, "year", 100, 80, two_years_ago=Results(revenue=50))
LATEST = statement(2026, "q3", 90, 70)
CAP = (1200.0, date(2026, 12, 30))


def build(found: object, cap: object = CAP) -> FinancialsService:
    statements, ranking = AsyncMock(), AsyncMock()
    statements.source_name = "DART"
    if isinstance(found, Exception):
        statements.results.side_effect = found
    else:
        statements.results.return_value = found
    ranking.company_cap.return_value = cap
    return FinancialsService(statements, ranking)


async def test_interim_and_three_years() -> None:
    found = await build(CompanyResults(LATEST, ANNUAL)).financials("005930.KS", "1")

    assert found is not None
    assert found.latest is not None
    assert (found.latest.year, found.latest.kind) == (2026, "q3")
    assert found.latest.growth.revenue == pytest.approx(90 / 70 - 1)
    assert [(y.year, y.results.revenue) for y in found.years] == [
        (2025, 100),
        (2024, 80),
        (2023, 50),
    ]
    assert [y.growth.revenue for y in found.years] == [
        pytest.approx(0.25),
        pytest.approx(0.6),
        None,
    ]
    assert found.trailing == Results(revenue=120, operating=120, net=120)
    assert (found.per, found.pbr, found.roe, found.debt_ratio) == (10, 2.4, 0.24, 0.5)
    assert found.price_day == CAP[1]


@pytest.mark.parametrize("more", [{"currency": "USD"}, {"consolidated": False}])
async def test_years_on_another_basis_are_left_out(more: dict[str, object]) -> None:
    other = statement(2025, "year", 100, 80, **more)
    found = await build(CompanyResults(LATEST, other)).financials("005930.KS", "1")
    assert found is not None
    assert (found.years, found.trailing, found.per, found.pbr) == ([], None, None, 2.4)


async def test_annual_report_is_not_shown_twice() -> None:
    found = await build(CompanyResults(ANNUAL, ANNUAL)).financials("005930.KS", "1")
    assert found is not None
    assert (found.latest, len(found.years), found.per) == (None, 3, 12)


async def test_without_market_cap_the_rest_remains() -> None:
    found = await build(CompanyResults(LATEST, ANNUAL), cap=None).financials("005930.KS", "1")
    assert found is not None
    assert (found.per, found.pbr, found.price_day) == (None, None, None)
    assert found.roe == 0.24


async def test_won_market_cap_is_not_divided_by_other_currency() -> None:
    foreign = statement(2025, "year", 100, 80, currency="USD")
    found = await build(CompanyResults(foreign, foreign)).financials("900140.KS", "1")
    assert found is not None
    assert (found.per, found.pbr, found.roe) == (None, None, 0.2)


@pytest.mark.parametrize(
    ("service", "status"),
    [
        (build(CompanyResults(LATEST, ANNUAL)), 200),
        (build(None), 404),
        (None, 404),
        (build(ProviderError("장애")), 502),
        (build(DailyLimitError()), 429),
    ],
)
def test_api(service: FinancialsService | None, status: int) -> None:
    app = create_app(Settings(_env_file=None))
    app.state.financials_service = service
    client = TestClient(app)
    assert client.get("/api/symbols/005930.KS/financials").status_code == status
    assert client.get("/api/symbols/AAPL/financials").status_code == 422
