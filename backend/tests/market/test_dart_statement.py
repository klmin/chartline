"""필드 이름은 DART 개발가이드(단일회사 전체 재무제표)에 적힌 것이다. 값은 지어냈다."""

from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.market.dart import DartFilings
from app.market.dart_statement import to_statement
from app.market.http import ProviderError
from app.market.schemas import Results

from .fakes import http_with
from .test_dart import CODES, KEY, archive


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
    assert net_of(*rows[:3], rows[3]) is None


def net_of(*rows: dict[str, str]) -> float | None:
    return to_statement({"list": list(rows)}, 2025, "year", True).results.net


NET = row("IS", "ifrs-full_ProfitLoss", "당기순이익", "1,000")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("지배기업 소유주지분에 대한 기본주당순이익", 1000),
        ("지배기업의 소유주에게 귀속되는 주당순이익(손실)", 1000),
        ("지배기업의 소유주에게 귀속되는 총포괄이익", None),  # 나눴다는 것만 안다
    ],
)
def test_per_share_and_comprehensive_income_are_not_the_net_income(
    name: str, expected: float | None
) -> None:
    assert net_of(NET, row("IS", CUSTOM, name, "7")) == expected
    assert net_of(*INCOME, row("IS", CUSTOM, name, "7")) == 2


def test_comprehensive_split_alone_leaves_the_net_share_unknown() -> None:
    assert net_of(NET, row("IS", CUSTOM, "지배기업 소유주지분", "777")) is None


@pytest.mark.parametrize(
    "name", ["지배주주지분 당기순이익", "지배기업의 소유주에게 귀속되는 당기순이익(손실)"]
)
def test_owners_share_by_name(name: str) -> None:
    assert (
        net_of(NET, row("IS", CUSTOM, name, "900"), row("IS", CUSTOM, "소수주주지분", "100")) == 900
    )


def test_old_name_of_other_owners_is_also_a_split() -> None:
    assert net_of(NET, row("IS", CUSTOM, "소수주주지분", "100")) is None


def test_every_period_comes_from_one_row() -> None:
    rows = [
        row("IS", CUSTOM, "매출액", "9", "", "9", "", "9"),
        row("IS", "ifrs-full_Revenue", "영업수익", "30", "", "20"),
    ]
    found = to_statement({"list": rows}, 2025, "year", True)
    assert [r.revenue for r in (found.results, found.year_ago, found.two_years_ago)] == [
        30,
        20,
        None,
    ]


@pytest.mark.parametrize(
    ("account_id", "name", "expected"),
    [
        (CUSTOM, "영업손익", -5),
        (CUSTOM, "I. 영업이익 (손실)", -5),
        (CUSTOM, "2) 영업이익", -5),
        (CUSTOM, "(2) 영업이익", -5),
        (CUSTOM, "\u216a.영업이익", -5),
        (CUSTOM, "\u2160 영업이익", -5),
        ("ifrs-full_ProfitLossFromOperatingActivities", "영업활동", -5),
        (CUSTOM, "영업손실", None),  # 부호를 알 수 없다
        (CUSTOM, "영업외이익", None),
    ],
)
def test_operating_income_names(account_id: str, name: str, expected: float | None) -> None:
    found = to_statement({"list": [row("IS", account_id, name, "-5")]}, 2025, "year", True)
    assert found.results.operating == expected


@pytest.mark.parametrize("body", [{}, {"list": []}, {"list": [{"sj_div": "IS"}]}, {"list": None}])
def test_rejects_other_shapes(body: Any) -> None:
    with pytest.raises(ValueError, match="모양"):
        to_statement(body, 2026, "q3", True)


class Server:
    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.codes = CODES
        self.asked: list[dict[str, str]] = []
        self.source = DartFilings(http_with(self.handle), SecretStr(KEY))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("corpCode.xml"):
            return httpx2.Response(200, content=self.codes)
        params = dict(request.url.params)
        self.asked.append(params)
        return httpx2.Response(200, json=self.answers[params["fs_div"]])


async def test_falls_back_to_the_company_alone() -> None:
    server = Server({"CFS": {"status": "013"}, "OFS": {"status": "000", "list": INCOME}})
    found = await server.source.statement("00126380", 2026, "q3")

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


async def test_no_report() -> None:
    server = Server({"CFS": {"status": "013"}, "OFS": {"status": "013"}})
    assert await server.source.statement("00126380", 2026, "q3") is None
    assert len(server.asked) == 2


async def test_who_reports_by_the_year() -> None:
    server = Server({})
    server.codes = archive(
        ("00126380", "005930"),
        ("00000002", "330590", "롯데위탁관리부동산투자회사"),
        ("00000003", "395400", "SK리츠"),
        ("00000004", "138040", "메리츠금융지주"),
    )
    reporters = [
        await server.source.reporter(code)
        for code in ("005930", "005935", "138040", "069500", "330590", "395400")
    ]
    assert reporters == ["00126380", "00126380", "00000004", None, None, None]
    assert server.asked == []


async def test_provider_failure_does_not_show_the_key() -> None:
    server = Server({"CFS": {"status": "020", "message": KEY}})
    with pytest.raises(ProviderError) as caught:
        await server.source.statement("00126380", 2026, "q3")
    assert KEY not in str(caught.value)


def test_part_of_the_revenue_is_not_the_revenue() -> None:
    part = row(
        "IS", "ifrs-full_RevenueFromContractsWithCustomers", "고객과의 계약에서 생기는 수익", "600"
    )
    for name, expected in (("매출액", 1000), ("매출 및 지분법손익", None)):
        rows = [row("IS", CUSTOM, name, "1,000"), part]
        assert to_statement({"list": rows}, 2025, "year", True).results.revenue == expected


def test_others_share_is_known_by_its_standard_id() -> None:
    others = "ifrs-full_ProfitLossAttributableToNoncontrollingInterests"
    assert net_of(NET, row("IS", others, "외부주주지분", "100")) is None
    assert net_of(NET, row("IS", CUSTOM, "지배력상실이익", "100")) == 1000


def test_owners_share_is_of_the_whole_income() -> None:
    parts = [("계속영업순이익", "1,300"), ("중단영업순이익", "-400"), ("당기순이익", "900")]
    rows = [row("IS", CUSTOM, f"지배기업 소유주지분 {name}", value) for name, value in parts]
    assert net_of(NET, *rows) == 900
