import pytest

from app.market.fixed import FixedSymbolSource


@pytest.mark.parametrize(
    ("query", "code"),
    [("wti", "CL=F"), ("원유", "CL=F"), ("금", "GC=F"), ("silver", "SI=F"), ("CL=F", "CL=F")],
)
async def test_finds_by_alias_and_code(query: str, code: str) -> None:
    result = await FixedSymbolSource().search(query, 10)

    assert [s.code for s in result][:1] == [code]
    assert result[0].kind == "future"


async def test_no_match() -> None:
    assert await FixedSymbolSource().search("삼성", 10) == []
