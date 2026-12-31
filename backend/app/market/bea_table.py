"""미국 경제분석국(BEA)의 국민계정(NIPA) 표 하나(ADR 0043).
화면에 정해진 문구를 함께 보여야 한다: https://apps.bea.gov/API/_pdf/bea_api_tos.pdf"""

import re
from collections.abc import Sequence
from datetime import date
from typing import Any, Literal

from pydantic import SecretStr

from app.market.http import ProviderError, ResilientHttp
from app.market.numbers import finite

URL = "https://apps.bea.gov/api/data"
PERIOD = re.compile(r"(\d{4})([MQ])(\d{1,2})")  # 2026M11, 2026Q3


def _first_day(period: str) -> date:
    match = PERIOD.fullmatch(period)
    if match is None:
        raise ValueError(period)
    year, unit, number = match.groups()
    return date(int(year), int(number) if unit == "M" else int(number) * 3 - 2, 1)


def to_series(body: Any) -> dict[str, dict[date, float]]:
    """모양이 다르거나 오류 응답이면 빈 결과"""
    found: dict[str, dict[date, float]] = {}
    try:
        for row in body["BEAAPI"]["Results"]["Data"]:
            if (value := finite(row["DataValue"])) is not None:
                found.setdefault(row["SeriesCode"], {})[_first_day(row["TimePeriod"])] = value
    except (LookupError, TypeError, ValueError, AttributeError):
        return {}
    return found


class BeaTable:
    def __init__(
        self, http: ResilientHttp, key: SecretStr, table: str, frequency: Literal["M", "Q"]
    ) -> None:
        self.name = f"bea.gov {table}"
        self._http = http
        self._key = key
        self._table = table
        self._frequency = frequency

    async def series(
        self, codes: Sequence[str], first_year: int, last_year: int
    ) -> dict[str, dict[date, float]]:
        found = to_series(
            await self._http.get_json(
                URL,
                {
                    "UserID": self._key.get_secret_value(),
                    "method": "GetData",
                    "datasetname": "NIPA",
                    "TableName": self._table,
                    "Frequency": self._frequency,
                    "Year": ",".join(map(str, range(first_year, last_year + 1))),
                    "ResultFormat": "JSON",
                },
            )
        )
        # 오류도 HTTP 200 으로 온다. 응답이 요청을 그대로 되돌려 주어 키가 들어 있으므로 내용을 남기지 않는다
        if not all(found.get(code) for code in codes):
            raise ProviderError(f"{self.name}: 값을 읽을 수 없다")
        return {code: found[code] for code in codes}
