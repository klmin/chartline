import json
from datetime import datetime
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.market.http import ProviderError
from app.market.naver_news import NaverNews
from app.market.schemas import NewsItem

from .fakes import http_with

ITEM = {
    "title": "<b>삼성전자</b> &quot;HBM4&quot; 양산 &amp; 1 < 2",
    "originallink": "https://news.example.com/1",
    "link": "https://n.news.naver.com/1",
    "description": "요약",
    "pubDate": "Thu, 11 Jun 2026 18:34:00 +0900",
}


async def search(response: httpx2.Response, sent: list[httpx2.Request]) -> list[NewsItem]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return response

    return await NaverNews(http_with(handler), SecretStr("id"), SecretStr("hidden")).search(
        "삼성전자 주가", 10
    )


async def test_keeps_what_naver_gave() -> None:
    sent: list[httpx2.Request] = []
    other = ITEM | {"title": "둘째", "pubDate": "Fri, 12 Jun 2026 09:00:00 +0900"}

    found = await search(httpx2.Response(200, json={"items": [ITEM, other]}), sent)

    assert found[0] == NewsItem(
        title='삼성전자 "HBM4" 양산 & 1 < 2',
        url="https://n.news.naver.com/1",
        at=datetime.fromisoformat("2026-06-11T18:34:00+09:00"),
    )
    assert found[1].title == "둘째"  # 더 새것이지만 받은 차례대로
    assert dict(sent[0].url.params) == {"query": "삼성전자 주가", "display": "10"}
    assert sent[0].headers["X-NCP-APIGW-API-KEY-ID"] == "id"
    assert sent[0].headers["X-NCP-APIGW-API-KEY"] == "hidden"


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(401, json={"error": {"errorCode": "200"}}),
        httpx2.Response(429),
        httpx2.Response(200, json=[]),
        httpx2.Response(200, json={"items": [{}]}),
        httpx2.Response(200, json={"items": [ITEM | {"link": "javascript:alert(1)"}]}),
        httpx2.Response(200, json={"items": [ITEM | {"pubDate": "어제"}]}),
        httpx2.Response(200, content=json.dumps({"items": [ITEM | {"title": "\ud83d"}]})),
    ],
)
async def test_other_answers_are_failures(response: Any) -> None:
    with pytest.raises(ProviderError) as error:
        await search(response, [])
    assert "hidden" not in str(error.value)
