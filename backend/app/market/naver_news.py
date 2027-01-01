"""네이버 뉴스 검색(NAVER API HUB, ADR 0050). 약관이 허락 없는 저장과 결과의 변경을 막으므로 받은 차례대로 바로 내보낸다."""

import html
import re
from email.utils import parsedate_to_datetime
from typing import Any

from pydantic import SecretStr

from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import NewsItem

URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"
HIGHLIGHT = re.compile(r"</?b>")  # 검색어를 굵게 하는 표시


def to_news(body: Any) -> list[NewsItem]:
    """모양이 다르면 ValueError"""
    try:
        return [
            NewsItem(
                title=_text(html.unescape(HIGHLIGHT.sub("", item["title"]))),
                url=_web(item["link"]),
                at=parsedate_to_datetime(item["pubDate"]),
            )
            for item in body["items"]
        ]
    except (LookupError, TypeError, AttributeError) as error:
        raise ValueError("뉴스 검색의 모양이 아니다") from error


def _text(title: str) -> str:
    title.encode()  # 짝이 없는 서로게이트는 응답에 넣을 수 없다. UnicodeEncodeError 는 ValueError 다
    return title


def _web(url: str) -> str:
    if not url.startswith(("https://", "http://")):
        raise ValueError("웹 주소가 아니다")
    return url


class NaverNews:
    name = "네이버 뉴스 검색"

    def __init__(self, http: ResilientHttp, client_id: SecretStr, client_secret: SecretStr) -> None:
        self._http = http
        self._headers = {
            "X-NCP-APIGW-API-KEY-ID": client_id,
            "X-NCP-APIGW-API-KEY": client_secret,
        }

    async def search(self, query: str, limit: int) -> list[NewsItem]:
        # 날짜순 정렬은 2027-01-25 에 없어진다고 해 처음부터 쓰지 않는다
        body = await self._http.get_json(
            URL,
            {"query": query, "display": limit},
            {name: value.get_secret_value() for name, value in self._headers.items()},
        )
        try:
            return to_news(body)
        except ValueError as error:
            raise ProviderError(f"{self.name}: {error}") from None
