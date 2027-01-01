import pytest

from app.market.fixed import FIXED_SYMBOLS, PRICE_SCALE, FixedSymbolSource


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
        ("나스닥", "^IXIC"),
        ("나스닥100", "^NDX"),
        ("나스닥 선물", "NQ=F"),
        ("나스닥100 선물", "NQ=F"),
        ("s&p 500 선물", "ES=F"),
        ("es=f", "ES=F"),
        ("필라델피아", "^SOX"),
        ("상해", "000001.SS"),
        ("000001.ss", "000001.SS"),
        ("유로스톡스", "^STOXX50E"),
        ("엔화", "JPYKRW=X"),
        ("엔/달러", "JPY=X"),
        ("유로", "EURKRW=X"),
        ("달러/유로", "EURUSD=X"),
    ],
)
async def test_finds_by_alias_and_code(query: str, code: str) -> None:
    result = await FixedSymbolSource().search(query, 10)

    assert [s.code for s in result][:1] == [code]


def test_scaled_price_says_its_unit_in_the_name() -> None:
    """검색·차트·관심종목·시황판이 이 이름을 쓴다"""
    assert {code: FIXED_SYMBOLS[code].name for code in PRICE_SCALE} == {"JPYKRW=X": "원/엔 (100엔)"}


async def test_no_match() -> None:
    assert await FixedSymbolSource().search("삼성", 10) == []
