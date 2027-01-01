import json
from uuid import uuid4

import pytest

from app.push.prices import (
    CODES_MAX,
    Item,
    is_reached,
    key_of,
    mark_reached,
    message,
    price_text,
    watched,
)
from app.push.store import Person


def item(price: float, start: float | None = 100.0, **more: str) -> Item:
    return {"price": price, "memo": "", "from": start, **more}


@pytest.mark.parametrize(
    ("price", "start", "current", "expected"),
    [
        (110, 100, 109.9, False),
        (110, 100, 110, True),
        (110, 100, 120, True),  # 지나쳤다
        (90, 100, 91, False),
        (90, 100, 89, True),
        (342.43, 300, 342.429993, True),  # 시세는 float32 다
        (100, 100, 100, False),  # 적을 때 이미 그 가격이다
        (110, None, 120, False),  # 방향을 모른다
    ],
)
def test_reached_like_the_screen(
    price: float, start: float | None, current: float, expected: bool
) -> None:
    assert is_reached(item(price, start), current) is expected


def test_marks_only_prices_it_already_waited_for() -> None:
    prices = {"AAPL": [item(110), item(105), item(120, alert="closed")], "NVDA": [item(90)]}
    person = Person(uuid4(), prices=prices)
    known = {key_of("AAPL", item(110)), key_of("NVDA", item(90))}

    assert mark_reached(person, known, {"AAPL": 130.0}) == {
        "AAPL": [item(110, alert="open"), item(105), item(120, alert="closed")],
        "NVDA": [item(90)],
    }
    assert mark_reached(person, known, {"AAPL": 100.0, "NVDA": 95.0}) is None


def test_watches_the_watchlist_first() -> None:
    codes = [f"A{n}" for n in range(CODES_MAX + 5)]
    person = Person(uuid4(), prices={code: [item(1)] for code in codes})
    person.watchlist = [{"code": codes[-1], "name": "끝"}]
    assert list(watched(person))[:2] == [codes[-1], codes[0]]
    assert len(watched(person)) == CODES_MAX


@pytest.mark.parametrize(
    ("code", "price", "expected"),
    [
        ("005930.KS", 80000.0, "80,000"),
        ("AAPL", 342.5, "342.50"),
        ("AAPL", 1234567.0, "1,234,567.00"),
        ("DOGE-USD", 0.000001, "0.000001"),
        ("KRW=X", 1380.125, "1,380.125"),
    ],
)
def test_price_text(code: str, price: float, expected: str) -> None:
    assert price_text(code, price) == expected


def test_message_names_the_stock_and_gathers_many() -> None:
    person = Person(uuid4(), watchlist=[{"code": "005930.KS", "name": "삼성전자"}])
    target = ("005930.KS", {**item(80000), "memo": "목표"})
    assert message(person, [target]) == {
        "title": "삼성전자 목표 80,000 도달",
        "body": "",
        "code": "005930.KS",
        "tag": "005930.KS 80,000 1",
    }
    many = message(person, [target, ("AAPL", item(300))])
    assert many["tag"] == "005930.KS 80,000 2"
    assert many["title"] == "내 가격 2개 도달"
    assert many["body"].splitlines()[1] == "AAPL 내 가격 300.00 도달"


def test_message_fits_in_one_push() -> None:
    names = [{"code": f"{n}.KS", "name": "가" * 200} for n in range(40)]
    person = Person(uuid4(), watchlist=names)
    hits = [(name["code"], item(100) | {"memo": "나" * 20}) for name in names]
    sent = message(person, hits)
    assert len(json.dumps(sent, ensure_ascii=False).encode()) < 3000
    assert sent["body"].endswith("\n외 38개")
