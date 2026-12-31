"""미국 노동통계국(BLS)의 지표 값(ADR 0043). 등록한 키로 하루 500번까지 부를 수 있다.
화면에 받은 날짜와 정해진 문구를 함께 보여야 한다: https://www.bls.gov/developers/termsOfService.htm"""

from collections.abc import Sequence
from datetime import date
from typing import Any

from pydantic import SecretStr

from app.market.http import ProviderError, ResilientHttp
from app.market.numbers import finite

URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
MONTHS = {f"M{month:02}": month for month in range(1, 13)}  # M13 은 한 해 평균이다


def to_series(body: Any) -> dict[str, dict[date, float]]:
    """값이 "-" 인 달(정부 셧다운으로 조사하지 못한 달 등)은 뺀다. 모양이 다르면 빈 결과"""
    try:
        return {
            series["seriesID"]: {
                date(int(row["year"]), MONTHS[row["period"]], 1): value
                for row in series["data"]
                if row["period"] in MONTHS and (value := finite(row["value"])) is not None
            }
            for series in body["Results"]["series"]
        }
    except (LookupError, TypeError, ValueError, AttributeError):
        return {}


class BlsSeries:
    name = "bls.gov"

    def __init__(self, http: ResilientHttp, key: SecretStr) -> None:
        self._http = http
        self._key = key

    async def series(
        self, codes: Sequence[str], first_year: int, last_year: int
    ) -> dict[str, dict[date, float]]:
        body = await self._http.post_json(
            URL,
            {
                "seriesid": list(codes),
                "startyear": str(first_year),
                "endyear": str(last_year),
                "registrationkey": self._key.get_secret_value(),
            },
        )
        # 한도를 넘거나 키가 틀려도 HTTP 200 이다. 까닭을 적은 message 에는 키가 들어 있을 수 있어 남기지 않는다
        if not isinstance(body, dict) or body.get("status") != "REQUEST_SUCCEEDED":
            raise ProviderError(f"{self.name}: 요청을 처리하지 않았다")
        found = to_series(body)
        if not all(found.get(code) for code in codes):
            raise ProviderError(f"{self.name}: 값이 없는 시리즈가 있다")
        return found
