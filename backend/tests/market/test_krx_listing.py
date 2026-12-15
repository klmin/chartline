import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.market.krx_listing import KrxListingSource, parse_items, to_symbols

from .fakes import http_with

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


async def test_search_ranks_exact_name_first_and_caches() -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json=FIXTURE)

    clock = Clock()
    krx = source(handler, clock)

    assert [s.code for s in await krx.search("삼성전자", 10)] == ["005930.KS", "005935.KS"]
    assert [s.code for s in await krx.search("247540", 10)] == ["247540.KQ"]
    assert len(requests) == 1
    assert requests[0].url.params["beginBasDt"] == "20261205"

    clock.now = 100
    await krx.search("삼성", 10)
    assert len(requests) == 2  # TTL 이 지나면 다시 받는다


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
    await krx.search("삼성", 10)

    clock.now = 100
    assert [s.code for s in await krx.search("에코프로", 10)] == ["247540.KQ"]  # 실패해도 예전 목록
    clock.now = 105
    await krx.search("에코프로", 10)
    assert len(requests) == 2  # 백오프 동안 다시 부르지 않는다
    clock.now = 110
    await krx.search("에코프로", 10)
    assert len(requests) == 3


async def test_without_key_returns_empty_without_calling() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("호출하면 안 된다")

    assert await source(handler, Clock(), key=None).search("삼성", 10) == []


async def test_pages_until_total() -> None:
    def page(n: int) -> dict[str, Any]:
        item = {
            "basDt": "20261211",
            "srtnCd": f"A00000{n}",
            "mrktCtg": "KOSPI",
            "itmsNm": f"종목{n}",
        }
        return {
            "response": {
                "header": {"resultCode": "00"},
                "body": {"totalCount": 2, "items": {"item": [item]}},
            }
        }

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=page(int(request.url.params["pageNo"])))

    assert [s.code for s in await source(handler, Clock()).search("종목", 10)] == [
        "000001.KS",
        "000002.KS",
    ]
