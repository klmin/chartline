import pytest

from app.market.fixed import FixedSymbolSource


@pytest.mark.parametrize(
    ("query", "code"),
    [
        ("wti", "CL=F"),
        ("원유", "CL=F"),
        ("금", "GC=F"),
        ("silver", "SI=F"),
        ("CL=F", "CL=F"),
        ("코스피", "^KS11"),
        ("환율", "KRW=X"),
        ("krw=x", "KRW=X"),
        ("s&p", "^GSPC"),
        ("구리", "HG=F"),
        ("비트코인", "BTC-USD"),
        ("btc", "BTC-USD"),
        ("30년물", "^TYX"),
        ("니케이", "^N225"),
    ],
)
async def test_finds_by_alias_and_code(query: str, code: str) -> None:
    result = await FixedSymbolSource().search(query, 10)

    assert [s.code for s in result][:1] == [code]


async def test_no_match() -> None:
    assert await FixedSymbolSource().search("삼성", 10) == []
