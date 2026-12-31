import httpx2
import pytest

from app.market.http import ProviderError
from app.market.sp500 import SIZE, Sp500List, to_codes

from .fakes import http_with


def table(count: int) -> str:
    letters = "ABCDEFGHIJ"
    tickers = [f"{letters[n // 100]}{letters[n // 10 % 10]}{letters[n % 10]}" for n in range(count)]
    return "Symbol,Security\n" + "\n".join(f'{t},"Name, Inc."' for t in tickers)


def test_uses_yahoo_codes_and_drops_other_lines() -> None:
    text = 'Symbol,Security\nBRK.B,"Berkshire, B"\nAAPL,Apple\nAAPL,Apple\n^GSPC,x\n,\nA/../B,x\n'
    assert to_codes(text) == ["BRK-B", "AAPL"]
    assert to_codes("<html>점검</html>") == []


async def test_list() -> None:
    source = Sp500List(http_with(lambda _: httpx2.Response(200, text=table(503))))
    assert len(await source.codes()) == 503


@pytest.mark.parametrize("count", [0, SIZE.start - 1, SIZE.stop])
async def test_incomplete_list_is_an_error(count: int) -> None:
    source = Sp500List(http_with(lambda _: httpx2.Response(200, text=table(count))))
    with pytest.raises(ProviderError):
        await source.codes()
