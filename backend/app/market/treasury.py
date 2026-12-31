"""미 재무부의 국채 금리(ADR 0028). 거래일마다 한 번, 뉴욕 장이 끝난 뒤 나온다. 연도마다 CSV 파일 하나다."""

import csv
import io
import math
from collections.abc import Callable
from datetime import date, datetime
from itertools import dropwhile

from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import YieldCurve

URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates"
    "/daily-treasury-rates.csv/{year}/all"
)
COLUMNS = {0.25: "3 Mo", 2: "2 Yr", 10: "10 Yr", 20: "20 Yr"}


def _rate(text: str | None) -> float | None:
    try:
        value = float(text or "")
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def to_curves(text: str) -> list[YieldCurve]:
    """날짜 내림차순. 날짜를 읽을 수 없는 줄은 뺀다. 빈 만기는 rates 에 넣지 않는다.
    값이 모두 빈 거래일도 남긴다 — 빼면 그 앞날과의 차이가 하루 등락으로 보인다"""
    try:
        rows = list(csv.DictReader(io.StringIO(text)))
    except csv.Error:  # CSV 가 아닌 본문(점검 화면 등)
        return []
    curves = []
    for row in rows:
        try:
            day = datetime.strptime(row.get("Date") or "", "%m/%d/%Y").date()
        except ValueError:
            continue
        rates = {years: _rate(row.get(column)) for years, column in COLUMNS.items()}
        known = {years: rate for years, rate in rates.items() if rate is not None}
        curves.append(YieldCurve(day=day, rates=known))
    return sorted(curves, key=lambda curve: curve.day, reverse=True)


def since_known(curves: list[YieldCurve]) -> list[YieldCurve]:
    """값이 하나라도 있는 가장 최근 날부터"""
    return list(dropwhile(lambda curve: not curve.rates, curves))


class TreasuryYields:
    name = "treasury.gov"

    def __init__(self, http: ResilientHttp, *, today: Callable[[], date] = date.today) -> None:
        self._http = http
        self._today = today

    async def latest(self) -> tuple[YieldCurve, YieldCurve]:
        """새해 파일은 첫 거래일이 끝나야 생긴다. 그때까지, 그리고 하루치뿐일 때는 지난해 파일을 잇는다.
        1월이 지났는데 올해 값이 없으면 장애다. 지난해 값을 최신이라고 주지 않는다"""
        today = self._today()
        curves = since_known(await self._year(today.year))
        if len(curves) < 2 and today.month == 1:
            curves = since_known(curves + await self._year(today.year - 1))
        if len(curves) < 2:
            raise ProviderError(f"{self.name}: 금리를 읽을 수 없다")
        return curves[0], curves[1]

    async def _year(self, year: int) -> list[YieldCurve]:
        params: dict[str, str | int] = {
            "type": "daily_treasury_yield_curve",
            "field_tdr_date_value": year,
            "_format": "csv",
        }
        try:
            return to_curves(await self._http.get_text(URL.format(year=year), params))
        except ProviderError as error:
            if error.status == 404:
                return []
            raise
