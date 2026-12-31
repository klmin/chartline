import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.core.cache import TtlCache
from app.main import create_app
from app.services.market.quotes import QuoteService
from tests.services.market.test_quotes import Source, names


def get(codes: str | None, source: Source | None = None) -> Response:
    app = create_app()
    app.state.quote_service = QuoteService(source or Source(), TtlCache(ttl_seconds=60))
    # lifespan 을 켜지 않아 외부를 부르지 않는다
    return TestClient(app).get("/api/market/quotes", params={"codes": codes} if codes else {})


def test_quotes() -> None:
    response = get("005930.KS,AAPL,NOPE", Source(gone={"NOPE"}))
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "fake"
    assert body["items"][0] == {
        "code": "005930.KS",
        "unit": "price",
        "quote": {
            "price": 110.0,
            "change": 10.0,
            "change_rate": 0.1,
            "at": "2026-12-23T11:05:40Z",
            "session": None,
            "extended": None,
        },
        "day": "2026-12-23",
    }
    assert [(i["code"], i["quote"] is None) for i in body["items"][1:]] == [
        ("AAPL", False),
        ("NOPE", True),
    ]


def test_upper_case_and_duplicates() -> None:
    source = Source()
    assert [i["code"] for i in get("aapl,^gspc,AAPL", source).json()["items"]] == ["AAPL", "^GSPC"]
    assert source.calls == [("AAPL", "^GSPC")]


def test_counts_after_removing_duplicates() -> None:
    assert get(",".join(names(40) + names(40))).status_code == 200


@pytest.mark.parametrize(
    "codes",
    [
        None,
        ",",
        "AAPL,",
        "AAPL,,MSFT",
        "AAPL, MSFT",
        "A&B",
        "A" * 21,
        "삼성전자",
        "AAPL\n",
        ",".join(names(41)),
    ],
)
def test_rejects_bad_codes(codes: str | None) -> None:
    source = Source()
    assert get(codes, source).status_code == 422
    assert source.calls == []


def test_provider_failure_is_502_without_details() -> None:
    response = get("AAPL", Source(down={"AAPL"}))
    assert response.status_code == 502
    assert "fake" not in response.text
