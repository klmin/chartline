import httpx2
import pytest

from app.market.fed import SITE, FedPress, to_releases
from app.market.http import ProviderError, ResilientHttp

from .fakes import http_with


def item(title: str, day: int, link: str = f"{SITE}newsevents/a.htm") -> str:
    return (
        f"<item><title>{title}</title><link><![CDATA[{link}]]></link>"
        f"<pubDate><![CDATA[Wed, {day} Dec 2026 19:00:00 GMT]]></pubDate></item>"
    )


def feed(*items: str) -> str:
    head = '\ufeff<?xml version="1.0" encoding="utf-8" ?>\n<rss version="2.0"><channel>'
    return f"{head}<title>FRB</title>{''.join(items)}</channel></rss>"


def test_newest_first_with_plain_titles() -> None:
    releases = to_releases(feed(item("Statement ", 9), item("Board&#39;s\n minutes", 30)))
    assert [(r.title, r.at.isoformat()) for r in releases] == [
        ("Board's minutes", "2026-12-30T19:00:00+00:00"),
        ("Statement", "2026-12-09T19:00:00+00:00"),
    ]


def test_drops_broken_items_and_links_to_other_sites() -> None:
    bad = [
        item("다른 곳", 9, "https://example.com/"),
        item("스크립트", 9, "javascript:alert(1)"),
        item("비슷한 주소", 9, "https://www.federalreserve.gov.example.com/"),
        item("", 9),
        "<item><title>날짜 없음</title></item>",
    ]
    assert [r.title for r in to_releases(feed(*bad, item("정상", 9)))] == ["정상"]


BOMB = '<!DOCTYPE x [<!ENTITY a "aa"><!ENTITY b "&a;&a;">]>'


@pytest.mark.parametrize(
    "body",
    ["<html>점검<br></html>", "", feed(), feed(item("&b;", 9)).replace("<rss", BOMB + "<rss")],
)
async def test_unreadable_body_is_provider_error(body: str) -> None:
    press = FedPress(http_with(lambda _: httpx2.Response(200, text=body)))
    with pytest.raises(ProviderError):
        await press.releases()


@pytest.mark.live
async def test_live() -> None:
    async with httpx2.AsyncClient(timeout=20) as client:
        releases = await FedPress(ResilientHttp(client, name="fed")).releases()
    assert len(releases) >= 3
