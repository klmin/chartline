"""연준의 통화정책 보도자료 제목(ADR 0040). 퍼블릭 도메인이다."""

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import PressRelease

URL = "https://www.federalreserve.gov/feeds/press_monetary.xml"
SITE = "https://www.federalreserve.gov/"


def to_releases(text: str) -> list[PressRelease]:
    """최근 순. 읽을 수 없는 항목과 연준 밖으로 가는 링크는 뺀다. XML 이 아니면 빈 목록.
    문서 형식 선언(DOCTYPE)이 있으면 읽지 않는다 — 엔티티를 부풀려 메모리를 채우는 공격이 이것으로 온다"""
    if "<!DOCTYPE" in text:
        return []
    try:
        items = list(ET.fromstring(text.removeprefix("\ufeff")).iter("item"))
    except ET.ParseError:
        return []
    releases = []
    for item in items:
        title = " ".join((item.findtext("title") or "").split())
        url = (item.findtext("link") or "").strip()
        try:
            at = parsedate_to_datetime(item.findtext("pubDate") or "")
        except ValueError:
            continue
        if title and url.startswith(SITE) and at.tzinfo is not None:
            releases.append(PressRelease(title=title, url=url, at=at))
    return sorted(releases, key=lambda release: release.at, reverse=True)


class FedPress:
    name = "federalreserve.gov"

    def __init__(self, http: ResilientHttp) -> None:
        self._http = http

    async def releases(self) -> list[PressRelease]:
        releases = to_releases(await self._http.get_text(URL))
        if not releases:
            raise ProviderError(f"{self.name}: 보도자료를 읽을 수 없다")
        return releases
