"""뉴욕 연준의 실효 연방기금금리와 목표 범위(ADR 0040). 거래일마다 다음 날 아침(뉴욕)에 나온다.
화면에 정해진 고지 문구를 함께 보여야 한다: https://www.newyorkfed.org/privacy/termsofuse"""

from typing import Any

from pydantic import ValidationError

from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import PolicyRate

URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/5.json"


def to_rate(body: Any) -> PolicyRate | None:
    """값이 모두 있는 가장 최근 날. 없으면 None"""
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
    return max(rates, key=lambda rate: rate.day, default=None)


class NewYorkFedRate:
    name = "newyorkfed.org"

    def __init__(self, http: ResilientHttp) -> None:
        self._http = http

    async def latest(self) -> PolicyRate:
        rate = to_rate(await self._http.get_json(URL))
        if rate is None:
            raise ProviderError(f"{self.name}: 금리를 읽을 수 없다")
        return rate
