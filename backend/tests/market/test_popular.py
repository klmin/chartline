import re
from collections import Counter

import pytest

from app.market.fixed import FIXED_SYMBOLS, FixedSymbolSource
from app.market.matching import normalize
from app.market.popular import POPULAR_ENTRIES
from app.market.yahoo_quotes import MAX_CODES, fetch_quotes
from app.services.chart.chart_router import CODE_PATTERN

CODES = [entry.symbol.code for entry in POPULAR_ENTRIES]


@pytest.mark.parametrize(
    ("query", "codes"),
    [
        ("삼성전자", ["005930.KS", "005935.KS"]),
        ("엔비디아", ["NVDA"]),
        ("네이버", ["035420.KS"]),
        ("구글", ["GOOGL", "GOOG"]),
        ("버크셔", ["BRK-B"]),
        ("코덱스 200", ["069500.KS"]),
        ("에코프로", ["086520.KQ", "247540.KQ"]),
        ("247540", ["247540.KQ"]),
    ],
)
async def test_finds_by_korean_name(query: str, codes: list[str]) -> None:
    result = await FixedSymbolSource(POPULAR_ENTRIES).search(query, 10)

    assert [s.code for s in result] == codes


def test_table_is_well_formed() -> None:
    assert [code for code, n in Counter(CODES).items() if n > 1] == []
    assert not set(CODES) & set(FIXED_SYMBOLS)
    assert [code for code in CODES if not re.fullmatch(CODE_PATTERN, code)] == []
    for entry in POPULAR_ENTRIES:
        names = [entry.symbol.name, *entry.aliases]
        assert all(name and name == name.strip() for name in names), names
        assert len({normalize(name) for name in names}) == len(names), names


@pytest.mark.live
def test_codes_exist_in_yahoo() -> None:
    """상장폐지·시장 이동·티커 변경을 찾는다. 이름은 사람이 견준다(-s 로 출력)"""
    metas = {}
    for i in range(0, len(CODES), MAX_CODES):
        body = fetch_quotes(tuple(CODES[i : i + MAX_CODES]), 10, "1d")
        metas |= {r["symbol"]: r["response"][0]["meta"] for r in body["spark"]["result"]}
    for entry in POPULAR_ENTRIES:
        meta = metas.get(entry.symbol.code, {})
        print(entry.symbol.code, entry.symbol.name, "=", meta.get("longName"))
    assert [c for c in CODES if not metas.get(c, {}).get("regularMarketPrice")] == []
    kinds = {"EQUITY": "stock", "ETF": "etf"}
    wrong = [
        e.symbol.code
        for e in POPULAR_ENTRIES
        if kinds.get(metas[e.symbol.code]["instrumentType"]) != e.symbol.kind
    ]
    assert wrong == []
