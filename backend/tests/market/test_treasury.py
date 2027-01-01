from datetime import date

import httpx2
import pytest

from app.market.http import ProviderError
from app.market.treasury import TreasuryYields, to_curves

from .fakes import http_with

HEADER = 'Date,"3 Mo","2 Yr","5 Yr","10 Yr","20 Yr","30 Yr"\n'
DEC_24 = "12/24/2026,4.35,4.85,4.86,5.04,5.46,5.43\n"
DEC_23 = "12/23/2026,4.35,4.86,4.87,5.03,5.45,5.42\n"
DEC_22 = "12/22/2026,4.35,4.80,4.87,5.03,5.45,5.42\n"
JAN_4 = "01/04/2027,4.35,4.80,4.86,5.00,5.40,5.41\n"


def source(years: dict[int, str | int], today: date) -> tuple[TreasuryYields, list[int]]:
    """years 는 연도 → 본문 또는 HTTP 상태"""
    called: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        year = int(request.url.path.split("/")[-2])
        assert request.url.params["field_tdr_date_value"] == str(year)
        called.append(year)
        answer = years[year]
        return (
            httpx2.Response(answer)
            if isinstance(answer, int)
            else httpx2.Response(200, text=answer)
        )

    return TreasuryYields(http_with(handler), today=lambda: today), called


def test_to_curves_sorts_and_leaves_blank_maturities_out() -> None:
    curves = to_curves(HEADER + DEC_23 + "12/22/2026,4.3,,4.8,5.0,N/A,5.4\n,,,\n" + DEC_24)

    assert [c.day for c in curves] == [date(2026, 12, day) for day in (24, 23, 22)]
    assert curves[0].rates == {0.25: 4.35, 2: 4.85, 10: 5.04, 20: 5.46}
    assert curves[2].rates == {0.25: 4.3, 10: 5.0}


@pytest.mark.parametrize("body", ["<html></html>", "<html>\r점검\r</html>", "x" * 200_000])
def test_to_curves_ignores_bodies_that_are_not_csv(body: str) -> None:
    assert to_curves(body) == []


async def test_latest_two_days_from_this_year() -> None:
    yields, called = source({2026: HEADER + DEC_24 + DEC_23}, date(2026, 12, 27))

    assert [c.day.day for c in await yields.latest()] == [24, 23]
    assert called == [2026]


async def test_blank_day_is_kept_as_previous_but_not_as_latest() -> None:
    blank = "12/{}/2026,,,,,,\n"
    yields, _ = source({2026: HEADER + DEC_24 + blank.format(23) + DEC_22}, date(2026, 12, 27))
    latest, previous = await yields.latest()
    assert (latest.day.day, previous.day.day, previous.rates) == (24, 23, {})

    yields, _ = source({2026: HEADER + blank.format(24) + DEC_23 + DEC_22}, date(2026, 12, 27))
    assert [c.day.day for c in await yields.latest()] == [23, 22]


@pytest.mark.parametrize(
    ("this_year", "days"),
    [
        (404, [date(2026, 12, 24), date(2026, 12, 23)]),  # 첫 거래일이 끝나기 전에는 파일이 없다
        (HEADER, [date(2026, 12, 24), date(2026, 12, 23)]),
        (HEADER + JAN_4, [date(2027, 1, 4), date(2026, 12, 24)]),
    ],
)
async def test_new_year_continues_from_last_year(this_year: str | int, days: list[date]) -> None:
    yields, called = source({2027: this_year, 2026: HEADER + DEC_24 + DEC_23}, date(2027, 1, 5))

    assert [c.day for c in await yields.latest()] == days
    assert called == [2027, 2026]


@pytest.mark.parametrize("body", [503, "<html>점검 중</html>"])
async def test_failure_is_provider_error(body: str | int) -> None:
    yields, _ = source({2026: body, 2025: body}, date(2026, 12, 27))
    with pytest.raises(ProviderError):
        await yields.latest()


async def test_missing_file_after_january_is_failure_not_last_years_value() -> None:
    yields, called = source({2027: 404, 2026: HEADER + DEC_24 + DEC_23}, date(2027, 7, 5))
    with pytest.raises(ProviderError):
        await yields.latest()
    assert called == [2027]


@pytest.mark.live
async def test_live() -> None:
    async with httpx2.AsyncClient(timeout=20) as client:
        from app.market.http import ResilientHttp

        latest, previous = await TreasuryYields(ResilientHttp(client, name="treasury")).latest()
    assert latest.day > previous.day
    assert all(0 < rate < 20 for rate in latest.rates.values())
