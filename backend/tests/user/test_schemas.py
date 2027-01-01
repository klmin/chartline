"""화면이 만드는 모양은 모두 받고, 그 밖의 것은 받지 않는다."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

from app.user.schemas import Kind, clean

WATCH = {"code": "005930.KS", "name": "삼성전자"}
HOLDING = {"code": "BTC-USD", "name": "비트코인", "quantity": 0.1, "price": 1e-12}
SALE = {
    "id": "mjtq3k5z-4fzyo82m",
    "code": "AAPL",
    "name": "애플",
    "date": "2028-02-29",
    "quantity": 3,
    "cost": 180.25,
    "price": 201,
}
FROM_SCREEN: list[tuple[Kind, Any]] = [
    (Kind.WATCHLIST, []),
    (Kind.WATCHLIST, [WATCH, {"code": "^GSPC", "name": ""}, {"code": "KRW=X", "name": "환율"}]),
    (Kind.WATCHLIST, [WATCH] * 40),
    (Kind.MY_PRICES, {}),
    (
        Kind.MY_PRICES,
        {
            "005930.KS": [
                {"price": 80000, "memo": "목표", "from": 71200, "alert": "open"},
                {"price": 70000.5, "memo": ""},
            ],
            "CL=F": [{"price": 0.000001, "memo": "가" * 20, "from": -37.63, "alert": "closed"}],
        },
    ),
    (Kind.HOLDINGS, [HOLDING, {**HOLDING, "code": "AAPL", "quantity": 1e21}]),
    (Kind.NOTES, {"AAPL": "실적\n발표", "7203.T": "가" * 500}),
    (Kind.NOTES, {f"A{i}": "메모" for i in range(200)}),
    (Kind.SALES, [SALE] * 1000),
]


@pytest.mark.parametrize(("kind", "value"), FROM_SCREEN)
def test_keeps_what_the_screen_saves(kind: Kind, value: Any) -> None:
    assert clean(kind, json.loads(json.dumps(value))) == value


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        (Kind.WATCHLIST, None),
        (Kind.WATCHLIST, {}),
        (Kind.WATCHLIST, [WATCH] * 41),
        (Kind.WATCHLIST, [{**WATCH, "code": "aapl"}]),
        (Kind.WATCHLIST, [{**WATCH, "code": "AAPL\n"}]),
        (Kind.WATCHLIST, [{**WATCH, "name": "가" * 201}]),
        (Kind.WATCHLIST, [{**WATCH, "extra": 1}]),
        (Kind.WATCHLIST, [{"code": "AAPL"}]),
        (Kind.MY_PRICES, {"AAPL": [{"price": 1, "memo": ""}] * 11}),
        (Kind.MY_PRICES, {f"A{i}": [] for i in range(1001)}),
        (Kind.MY_PRICES, {"AAPL": [{"price": 1, "memo": "가" * 21}]}),
        (Kind.MY_PRICES, {"AAPL": [{"price": 1, "memo": "", "alert": "other"}]}),
        (Kind.MY_PRICES, {"AAPL": [{"price": 1, "memo": "", "from_": 1}]}),
        (Kind.MY_PRICES, {"\0": []}),
        (Kind.MY_PRICES, {"\ud83d": []}),
        *[
            (Kind.HOLDINGS, [{**HOLDING, "price": price}])
            for price in (0, -1, "1", True, None, float("nan"), float("inf"), 10**400)
        ],
        (Kind.HOLDINGS, [HOLDING] * 41),
        (Kind.NOTES, {"AAPL": "가" * 501}),
        (Kind.NOTES, {f"A{i}": "메모" for i in range(201)}),
        (Kind.SALES, [SALE] * 1001),
        (Kind.SALES, [{**SALE, "id": ""}]),
        *[
            (Kind.SALES, [{**SALE, "date": day}])
            for day in ("2027-02-29", "20270201", "2027-02-01T00:00:00", "٢٠٢٧-02-01")
        ],
    ],
)
def test_rejects_other_shapes(kind: Kind, value: Any) -> None:
    with pytest.raises(ValidationError):
        clean(kind, value)


def test_replaces_text_that_jsonb_cannot_hold() -> None:
    """화면은 UTF-16 의 글자 수로 잘라 이모지가 반만 남을 수 있다"""
    note = json.loads(r'"a\u0000 \ud83d\ude00 \ud83d"')

    assert clean(Kind.NOTES, {"AAPL": note}) == {"AAPL": "a\ufffd 😀 \ufffd"}
