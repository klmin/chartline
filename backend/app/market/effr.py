"""뉴욕 연준의 실효 연방기금금리와 목표 범위(ADR 0040). 거래일마다 다음 날 아침(뉴욕)에 나온다.
화면에 정해진 고지 문구를 함께 보여야 한다: https://www.newyorkfed.org/privacy/termsofuse"""

from collections.abc import Mapping
from datetime import date
from typing import Any

from pydantic import ValidationError

from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import PolicyRate

URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr"


def to_rates(body: Any) -> list[PolicyRate]:
    """값이 모두 있는 날만, 날짜 오름차순"""
    rows = body.get("refRates") if isinstance(body, dict) else None
    rates = []
    for row in rows if isinstance(rows, list) else []:
        try:
            rates.append(
                PolicyRate(
                    day=row["effectiveDate"],
                    low=row["targetRateFrom"],
                    high=row["targetRateTo"],
                    effective=row["percentRate"],
                )
            )
        except (LookupError, TypeError, ValidationError):
            continue
    return sorted(rates, key=lambda rate: rate.day)


class NewYorkFedRate:
    name = "newyorkfed.org"

    def __init__(self, http: ResilientHttp) -> None:
        self._http = http

    async def latest(self) -> PolicyRate:
        return (await self._rates(f"{URL}/last/5.json"))[-1]

    async def since(self, day: date) -> list[PolicyRate]:
        return await self._rates(f"{URL}/search.json", {"startDate": day.isoformat()})

    async def _rates(self, url: str, params: Mapping[str, str] | None = None) -> list[PolicyRate]:
        rates = to_rates(await self._http.get_json(url, params))
        if not rates:
            raise ProviderError(f"{self.name}: 금리를 읽을 수 없다")
        return rates
