import asyncio
import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.market.data_go_kr import parse_items
from app.market.http import ResilientHttp
from app.market.krx_listing import KrxListingSource, to_symbols

from .fakes import NO_WAIT, http_with

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "krx_item_info.json").read_text("utf-8"))


def test_parse_and_convert_keeps_latest_kospi_kosdaq() -> None:
    total, items = parse_items(FIXTURE)
    symbols = to_symbols(items)

    assert total == 6
    assert [(s.code, s.name, s.market) for s in symbols] == [
        ("005930.KS", "삼성전자", "KOSPI"),
        ("005935.KS", "삼성전자우", "KOSPI"),
        ("247540.KQ", "에코프로비엠", "KOSDAQ"),
    ]


def test_single_item_comes_as_object() -> None:
    payload = {
        "response": {
            "header": {"resultCode": "00"},
            "body": {
                "totalCount": 1,
                "items": {
                    "item": {
                        "basDt": "20261211",
                        "srtnCd": "A000660",
                        "mrktCtg": "KOSPI",
                        "itmsNm": "SK하이닉스",
                    }
                },
            },
        }
    }
    assert [s.code for s in to_symbols(parse_items(payload)[1])] == ["000660.KS"]


@pytest.mark.parametrize(
    "payload",
    [
        {"response": {"header": {"resultCode": "30"}, "body": {}}},  # 등록되지 않은 키
        {"unexpected": True},
        [],
    ],
)
def test_parse_rejects_error_and_unknown_shape(payload: Any) -> None:
    with pytest.raises(ValueError, match="KRX 응답"):
        parse_items(payload)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def source(handler: Any, clock: Clock, key: str | None = "KEY") -> KrxListingSource:
    return KrxListingSource(
        http_with(handler),
        key,
        ttl_seconds=100,
        failure_backoff_seconds=10,
        clock=clock,
        today=lambda: date(2026, 12, 15),
    )


def empty_day() -> httpx2.Response:
    return httpx2.Response(
        200,
        json={"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 0, "items": ""}}},
    )


async def search_settled(krx: KrxListingSource, query: str) -> list[str]:
    """검색은 갱신을 기다리지 않는다 — 갱신을 띄우고 끝난 뒤 다시 찾는다"""
    await krx.search(query, 10)
    await krx.wait_idle()
    return [s.code for s in await krx.search(query, 10)]


async def test_finds_latest_business_day_and_ranks_exact_name_first() -> None:
    days: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        days.append(request.url.params["basDt"])
        return (
            empty_day()
            if request.url.params["basDt"] in ("20261215", "20261214")
            else httpx2.Response(200, json=FIXTURE)
        )

    clock = Clock()
    krx = source(handler, clock)

    assert await search_settled(krx, "삼성전자") == ["005930.KS", "005935.KS"]
    assert [s.code for s in await krx.search("247540", 10)] == ["247540.KQ"]
    assert days == ["20261215", "20261214", "20261213"]  # 오늘부터 거슬러 자료가 있는 첫 날

    clock.now = 100
    await search_settled(krx, "삼성")
    assert len(days) == 6  # TTL 이 지나면 다시 받는다


async def test_search_does_not_wait_for_refresh() -> None:
    release = asyncio.Event()

    async def slow(request: httpx2.Request) -> httpx2.Response:
        await release.wait()
        return httpx2.Response(200, json=FIXTURE)

    krx = KrxListingSource(
        ResilientHttp(
            httpx2.AsyncClient(transport=httpx2.MockTransport(slow)), name="t", retry=NO_WAIT
        ),
        "KEY",
    )

    assert (
        await asyncio.wait_for(krx.search("삼성", 10), 0.5) == []
    )  # 첫 목록 전에는 빈 결과로 바로 답한다
    release.set()
    await krx.wait_idle()
    assert await krx.search("삼성전자", 1) != []


async def test_concurrent_searches_fetch_once() -> None:
    calls: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(200, json=FIXTURE)

    krx = source(handler, Clock())
    await asyncio.gather(*(krx.search("삼성", 10) for _ in range(5)))
    await krx.wait_idle()

    assert len(calls) == 1


async def test_failure_keeps_old_list_and_backs_off() -> None:
    responses = [
        httpx2.Response(200, json=FIXTURE),
        httpx2.Response(401),
        httpx2.Response(200, json=FIXTURE),
    ]
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return responses[len(requests) - 1]

    clock = Clock()
    krx = source(handler, clock)
    await search_settled(krx, "삼성")

    clock.now = 100
    assert await search_settled(krx, "에코프로") == ["247540.KQ"]  # 실패해도 예전 목록
    clock.now = 105
    await search_settled(krx, "에코프로")
    assert len(requests) == 2  # 백오프 동안 다시 부르지 않는다
    clock.now = 110
    await search_settled(krx, "에코프로")
    assert len(requests) == 3


async def test_unexpected_error_also_backs_off_and_logs_no_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, headers={"Content-Encoding": "gzip"}, content=b"not gzip")

    clock = Clock()
    krx = KrxListingSource(
        http_with(handler), "SECRET-KEY", failure_backoff_seconds=10, clock=clock
    )
    with caplog.at_level(logging.DEBUG):
        for _ in range(3):
            await search_settled(krx, "삼성")

    assert len(requests) == 1
    assert "SECRET-KEY" not in caplog.text
    assert "갱신 실패" in caplog.text


async def test_without_key_returns_empty_without_calling() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("호출하면 안 된다")

    krx = source(handler, Clock(), key=None)
    assert await krx.search("삼성", 10) == []
    await krx.wait_idle()


def page(n: int, total: int) -> dict[str, Any]:
    item = {"basDt": "20261215", "srtnCd": f"A00000{n}", "mrktCtg": "KOSPI", "itmsNm": f"종목{n}"}
    return {
        "response": {
            "header": {"resultCode": "00"},
            "body": {"totalCount": total, "items": {"item": [item]}},
        }
    }


async def test_pages_until_total() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=page(int(request.url.params["pageNo"]), 2))

    assert await search_settled(source(handler, Clock()), "종목") == ["000001.KS", "000002.KS"]


async def test_partial_list_is_rejected() -> None:
    """페이지 상한에 걸려 일부만 받으면 쓰지 않는다(12시간 동안 종목이 빠지지 않게)"""

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=page(int(request.url.params["pageNo"]), 999))

    assert await search_settled(source(handler, Clock()), "종목") == []
