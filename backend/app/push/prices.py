"""내 가격에 닿았는지와 알림의 글. 화면(frontend/src/lib/my-prices.ts, price-alerts.ts)과 같은 뜻이다."""

from collections.abc import Iterable, Mapping, Set
from decimal import Decimal
from itertools import accumulate
from typing import Any

from app.push.store import Person

CODES_MAX = 40  # 화면도 여기까지 본다
BODY_BYTES = 2000  # 푸시 하나는 4KB 까지다. 제목과 암호화에 쓸 자리를 남긴다

type Item = dict[str, Any]


def key_of(code: str, item: Item) -> str:
    return f"{code} {item['price']!r}"


def is_waiting(item: Item) -> bool:
    return item.get("from") is not None and item.get("alert") is None


def watched(person: Person) -> dict[str, list[Item]]:
    """지켜볼 종목과 아직 닿지 않은 가격. 관심종목이 먼저다"""
    first = {item["code"] for item in person.watchlist}
    waiting = {code: list(filter(is_waiting, items)) for code, items in person.prices.items()}
    codes = sorted((code for code in waiting if waiting[code]), key=lambda code: code not in first)
    return {code: waiting[code] for code in codes[:CODES_MAX]}


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= abs(b) * 1e-6  # 시세는 float32 다


def is_reached(item: Item, current: float) -> bool:
    """적을 때의 종가에서 그 가격까지 왔거나 지나쳤다"""
    price, start = item["price"], item.get("from")
    if start is None or _same(start, price):
        return False
    return _same(current, price) or (start < price) == (current > price)


def mark_reached(
    person: Person, known: Set[str], current: Mapping[str, float]
) -> dict[str, Any] | None:
    """닿은 가격에 표시를 한 새 값. 닿은 것이 없으면 None. known 에 없는 가격은 아직 보지 않는다"""
    reached = {
        key_of(code, item)
        for code, items in watched(person).items()
        for item in items
        if code in current and key_of(code, item) in known and is_reached(item, current[code])
    }
    if not reached:
        return None
    return {
        code: [
            {**item, "alert": "open"} if key_of(code, item) in reached else item for item in items
        ]
        for code, items in person.prices.items()
    }


def price_text(code: str, price: float) -> str:
    """적은 대로. 국내 주식은 정수, 나머지는 적어도 소수 둘째 자리까지"""
    whole, _, decimals = f"{Decimal(repr(price)):,f}".partition(".")
    least = 0 if code.endswith((".KS", ".KQ")) else 2
    decimals = decimals.rstrip("0").ljust(least, "0")
    return f"{whole}.{decimals}" if decimals else whole


def _shorten(lines: list[str]) -> str:
    """앞에서부터 들어가는 데까지"""
    sizes = accumulate(len(line.encode()) + 1 for line in lines)
    shown = lines[: sum(size <= BODY_BYTES for size in sizes)]
    rest = len(lines) - len(shown)
    return "\n".join([*shown, f"외 {rest}개"] if rest else shown)


def message(person: Person, hits: Iterable[tuple[str, Item]]) -> dict[str, str]:
    """ "삼성전자 목표 80,000 도달". 한꺼번에 닿은 것은 하나로 모은다"""
    names = {item["code"]: item["name"] for item in [*person.holdings, *person.watchlist]}
    found = list(hits)
    lines = [
        f"{names.get(code, code)} {item.get('memo') or '내 가격'} {price_text(code, item['price'])} 도달"
        for code, item in found
    ]
    alone = len(lines) == 1
    first = min(f"{code} {price_text(code, item['price'])}" for code, item in found)
    return {
        "title": lines[0] if alone else f"내 가격 {len(lines)}개 도달",
        "body": "" if alone else _shorten(lines),
        "code": found[0][0],
        "tag": f"{first} {len(lines)}",  # 화면도 같은 값으로 띄워 하나로 합쳐진다
    }
