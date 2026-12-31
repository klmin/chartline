import pytest

from app.market.http import ProviderError
from app.market.schemas import Quote
from app.services.market.etfs import GROUPS
from app.services.market.sectors import LEVERAGE, SECTOR_INDEXES, leverage, sector_indexes
from tests.services.market.test_etfs import NOW, Market


async def test_sector_indexes_are_sorted_by_change() -> None:
    class Moving(Market):
        async def quotes(self, codes):  # type: ignore[no-untyped-def]
            rates = {"^SP500-45": -0.02, "^GSPE": 0.03, "^SP500-55": 0.0}
            return {c: Quote(code=c, price=1, change_rate=r, at=NOW) for c, r in rates.items()}

    result = await sector_indexes(Moving().quote_service())
    assert len(result.items) == 11
    assert [i.name for i in result.items[:3]] == ["에너지", "유틸리티", "기술"]
    assert {i.change_rate for i in result.items[3:]} == {None}
    assert result.quoted_at == NOW


def test_same_sectors_as_etfs() -> None:
    assert set(SECTOR_INDEXES.values()) == set(GROUPS["sector"].names.values())


async def test_leverage_leaves_missing_products_empty() -> None:
    result = await leverage(Market().quote_service())
    rows = {row.name: row for row in result.rows}
    codes = [etf and etf.code for etf in rows["반도체"].etfs]
    assert codes == ["SOXX", "USD", "SOXL", None, "SSG", "SOXS"]
    assert rows["반도체"].note
    rates = {etf.code: etf.change_rate for row in result.rows for etf in row.etfs if etf}
    assert rates.pop("XLB") is None  # 받지 못한 칸만 비운다
    assert set(rates.values()) == {0.01}


def test_leverage_table() -> None:
    assert all(len(codes) == 6 and codes[0] for _, codes, _ in LEVERAGE)
    codes = [code for _, row, _ in LEVERAGE for code in row if code]
    assert len(codes) == len(set(codes))


@pytest.mark.parametrize("load", [sector_indexes, leverage])
async def test_failure_is_an_error(load) -> None:  # type: ignore[no-untyped-def]
    market = Market()
    market.quote_error = ProviderError("down")
    with pytest.raises(ProviderError):
        await load(market.quote_service())
