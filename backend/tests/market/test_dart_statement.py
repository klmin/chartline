"""필드 이름은 DART 개발가이드(단일회사 전체 재무제표)에 적힌 것이다. 값은 지어냈다."""

from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.market.dart import DartFilings, to_statement
from app.market.http import ProviderError
from app.market.schemas import Results

from .fakes import http_with
from .test_dart import CODES, KEY


def row(division: str, account_id: str, name: str, *amounts: str) -> dict[str, str]:
    """amounts: 당기, 당기누적, 전기, 전기누적, 전전기"""
    keys = (
        "thstrm_amount",
        "thstrm_add_amount",
        "frmtrm_amount",
        "frmtrm_add_amount",
        "bfefrmtrm_amount",
    )
    return {
        "rcept_no": "20261114000001",
        "currency": "KRW",
        "sj_div": division,
        "account_id": account_id,
        "account_nm": name,
    } | dict(zip(keys, amounts, strict=False))


CUSTOM = "-표준계정코드 미사용-"
BALANCE = [
    row("BS", "ifrs-full_Liabilities", "부채총계", "300"),
    row("BS", "ifrs-full_EquityAttributableToOwnersOfParent", "지배기업 소유주지분", "500"),
    row("BS", "ifrs-full_NoncontrollingInterests", "비지배지분", "100"),
    row("BS", "ifrs-full_Equity", "자본총계", "600"),
]
INCOME = [
    row("IS", "ifrs-full_Revenue", "매출액", "30", "1,000", "20", "900", "700"),
    row("IS", "dart_OperatingIncomeLoss", "영업이익", "3", "100", "2", "-90", "70"),
    row("IS", "ifrs-full_ProfitLoss", "당기순이익", "2", "80", "1", "60", "50"),
    row("IS", "ifrs-full_ProfitLossAttributableToOwnersOfParent", "지배", "2", "70", "1", "55", ""),
    row("IS", "ifrs-full_ProfitLossAttributableToNoncontrollingInterests", "비지배", "0", "10"),
]


def test_interim_report_uses_the_sum_since_january() -> None:
    found = to_statement({"list": [*BALANCE, *INCOME]}, 2026, "q3", True)
    assert found.results == Results(revenue=1000, operating=100, net=70)
    assert found.year_ago == Results(revenue=900, operating=-90, net=55)
    assert found.two_years_ago == Results()
    assert (found.equity, found.total_equity, found.liabilities) == (500, 600, 300)
    assert found.url.endswith("rcpNo=20261114000001")


def test_annual_report_has_three_years() -> None:
    found = to_statement({"list": [*BALANCE, *INCOME]}, 2025, "year", True)
    assert found.results == Results(revenue=30, operating=3, net=2)
    assert found.year_ago == Results(revenue=20, operating=2, net=1)
    # 2년 전 지배주주의 몫이 비었다고 전체를 그 몫으로 쓰지 않는다
    assert found.two_years_ago == Results(revenue=700, operating=70, net=None)


def test_first_quarter_may_leave_the_sum_empty() -> None:
    sales = row("IS", "ifrs-full_Revenue", "매출액", "30", "") | {"frmtrm_q_amount": "20"}
    found = to_statement({"list": [sales]}, 2026, "q1", True)
    assert (found.results.revenue, found.year_ago.revenue) == (30, 20)
    half = to_statement({"list": [sales]}, 2026, "half", True)
    assert (half.results.revenue, half.year_ago.revenue) == (None, None)


def test_single_statement_with_its_own_account_names() -> None:
    rows = [
        row("CIS", CUSTOM, "Ⅰ. 영업수익", "40"),  # noqa: RUF001
        row("CIS", CUSTOM, "Ⅴ. 영업이익(손실)", "-4"),  # noqa: RUF001
        row("CIS", CUSTOM, "당기순이익(손실)", ""),  # 제목만 적은 줄
        row("CIS", CUSTOM, "당기순이익(손실)", "-5"),
        row("CIS", "ifrs-full_ComprehensiveIncome", "총포괄손익", "-9"),
        row("CF", "ifrs-full_ProfitLoss", "당기순이익", "1"),
    ]
    found = to_statement({"list": rows}, 2025, "year", False)
    assert found.results == Results(revenue=40, operating=-4, net=-5)
    assert found.equity is None


def test_unknown_owner_share_is_not_guessed() -> None:
    rows = [r for r in INCOME if "OwnersOfParent" not in r["account_id"]]
    assert to_statement({"list": rows}, 2025, "year", True).results.net is None


@pytest.mark.parametrize("body", [{}, {"list": []}, {"list": [{"sj_div": "IS"}]}, {"list": None}])
def test_rejects_other_shapes(body: Any) -> None:
    with pytest.raises(ValueError, match="모양"):
        to_statement(body, 2026, "q3", True)


class Server:
    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.asked: list[dict[str, str]] = []
        self.source = DartFilings(http_with(self.handle), SecretStr(KEY))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("corpCode.xml"):
            return httpx2.Response(200, content=CODES)
        params = dict(request.url.params)
        self.asked.append(params)
        return httpx2.Response(200, json=self.answers[params["fs_div"]])


async def test_falls_back_to_the_company_alone() -> None:
    server = Server({"CFS": {"status": "013"}, "OFS": {"status": "000", "list": INCOME}})
    found = await server.source.statement("005930", 2026, "q3")

    assert found is not None
    assert not found.consolidated
    assert [params["fs_div"] for params in server.asked] == ["CFS", "OFS"]
    assert server.asked[0] == {
        "crtfc_key": KEY,
        "corp_code": "00126380",
        "bsns_year": "2026",
        "reprt_code": "11014",
        "fs_div": "CFS",
    }


async def test_no_report_and_not_a_company() -> None:
    server = Server({"CFS": {"status": "013"}, "OFS": {"status": "013"}})
    assert await server.source.statement("005930", 2026, "q3") is None
    assert await server.source.statement("069500", 2026, "q3") is None
    assert len(server.asked) == 2


async def test_provider_failure_does_not_show_the_key() -> None:
    server = Server({"CFS": {"status": "020", "message": KEY}})
    with pytest.raises(ProviderError) as caught:
        await server.source.statement("005930", 2026, "q3")
    assert KEY not in str(caught.value)
