"""미국 경제분석국(BEA)의 지표 발표 일정(ADR 0040). 퍼블릭 도메인이다."""

from datetime import datetime
from typing import Any

from app.market.http import ProviderError, ResilientHttp

URL = "https://apps.bea.gov/API/signup/release_dates.json"
# 파일의 이름 → 화면의 이름
RELEASES = {
    "Gross Domestic Product": "GDP(국내총생산)",
    "Personal Income and Outlays": "PCE(개인소비지출) 물가",
}


def to_dates(body: Any) -> dict[str, list[datetime]] | None:
    """화면의 이름 → 발표 시각(지난 것도 있다). 모양이 다르면 None"""
    try:
        dates = {
            name: [datetime.fromisoformat(text) for text in body[key]["release_dates"]]
            for key, name in RELEASES.items()
        }
    except (LookupError, TypeError, ValueError):
        return None
    aware = all(at.tzinfo is not None for days in dates.values() for at in days)
    return dates if aware else None


class BeaReleases:
    name = "bea.gov"

    def __init__(self, http: ResilientHttp) -> None:
        self._http = http

    async def dates(self) -> dict[str, list[datetime]]:
        dates = to_dates(await self._http.get_json(URL))
        if dates is None:
            raise ProviderError(f"{self.name}: 발표 일정을 읽을 수 없다")
        return dates
