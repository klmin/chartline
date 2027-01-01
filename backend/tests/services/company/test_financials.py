import asyncio
from datetime import UTC, date, datetime
from itertools import islice
from unittest.mock import AsyncMock

import pytest

from app.core.cache import TtlCache
from app.market.http import ProviderError
from app.market.schemas import ReportKind, Results, Statement
from app.services.company.feeds import DailyLimitError
from app.services.company.financials import CompanyResults, StatementService, reports_before


def statement(year: int, kind: ReportKind, now: float, before: float, **more: object) -> Statement:
    values: dict[str, object] = {
        "consolidated": True,
        "currency": "KRW",
        "url": "https://a.b",
        "two_years_ago": Results(),
        "equity": 500,
        "total_equity": 600,
        "liabilities": 300,
    }
    return Statement.model_validate(
        values
        | {
            "year": year,
            "kind": kind,
            "results": Results(revenue=now, operating=now, net=now),
            "year_ago": Results(revenue=before, operating=before, net=before),
        }
        | more
    )


def service(reports: dict[tuple[int, str], Statement]) -> tuple[StatementService, AsyncMock]:
    async def find(code: str, year: int, kind: str) -> Statement | None:
        await asyncio.sleep(0)
        return reports.get((year, kind))

    source = AsyncMock()
    source.name = "DART"
    source.statement.side_effect = find
    return StatementService(
        source, TtlCache(ttl_seconds=600), now=lambda: datetime(2026, 12, 31, 16, tzinfo=UTC)
    ), source


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2027, 1, 1), [(2026, "q3"), (2026, "half"), (2026, "q1"), (2025, "year")]),
        (date(2027, 2, 14), [(2026, "year"), (2026, "q3")]),
        (date(2027, 4, 29), [(2026, "year"), (2026, "q3")]),
        (date(2027, 4, 30), [(2027, "q1"), (2026, "year")]),
    ],
)
def test_reports_that_may_be_out(today: date, expected: list[tuple[int, str]]) -> None:
    assert list(islice(reports_before(today), len(expected))) == expected


def test_trailing_year() -> None:
    annual = statement(2025, "year", 100, 80)
    latest = statement(2026, "q3", 90, 70)
    assert CompanyResults(latest, annual).trailing() == Results(revenue=120, operating=120, net=120)
    assert CompanyResults(annual, annual).trailing() == annual.results
    assert CompanyResults(latest, None).trailing() is None


@pytest.mark.parametrize("more", [{"consolidated": False}, {"currency": "USD"}])
def test_different_bases_are_not_added(more: dict[str, object]) -> None:
    annual = statement(2025, "year", 100, 80, **more)
    assert CompanyResults(statement(2026, "q3", 90, 70), annual).trailing() is None


async def test_finds_the_latest_report_and_the_year_before() -> None:
    half, annual = statement(2026, "half", 1, 1), statement(2025, "year", 1, 1)
    found, source = service({(2026, "half"): half, (2025, "year"): annual})
    results = await asyncio.gather(*(found.results("005930.KS", "1") for _ in range(3)))

    assert results == [CompanyResults(half, annual)] * 3
    assert [call.args[1:] for call in source.statement.await_args_list] == [
        (2026, "q3"),
        (2026, "half"),
        (2025, "year"),
    ]


async def test_remembers_what_has_no_report_but_not_failures() -> None:
    found, source = service({})
    assert await found.results("069500.KS", "1") is None
    assert await found.results("069500.KS", "1") is None
    assert source.statement.await_count == 4

    source.statement.side_effect = ProviderError("장애")
    for _ in range(2):
        with pytest.raises(ProviderError):
            await found.results("005930.KS", "1")
    assert source.statement.await_count == 6


async def test_stops_at_the_daily_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.company.financials.STATEMENTS_PER_IP", 1)
    found, source = service({})
    with pytest.raises(DailyLimitError):
        await found.results("005930.KS", "1")
    assert source.statement.await_count == 1
