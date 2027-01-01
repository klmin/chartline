"""DART 전체 재무제표에서 실적에 쓸 계정만 꺼낸다(ADR 0054)."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.market.numbers import finite
from app.market.schemas import ReportKind, Results, Statement

type Row = dict[str, Any]
type Value = Callable[[list[str]], float | None]  # 칸을 앞에서부터 보고 처음 있는 값

VIEWER_URL = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="
# "1. 매출액", "(1) 매출액". 로마 숫자 글자(U+2160~217F)는 점이 없어도 번호다
NUMBERING = re.compile(r"^\s*(?:[\u2160-\u217f]+[.)]?|\(?(?:[IVX]+|\d+)[.)])\s*")
# 나눠 적었다는 표시. 소수주주는 비지배주주의 옛 이름이다
SPLIT_NAME = re.compile(r"(지배(기업|회사|주주)|비지배|소수주주).*")
SPLIT_ID = "NoncontrollingInterests"
ABOUT_SHARE = "주당"  # 지배기업 소유주지분에 대한 기본주당순이익


@dataclass(frozen=True)
class Account:
    """앞의 것을 먼저 쓴다. 표준계정 ID 로 찾지 못할 때만 이름으로 찾는다"""

    ids: tuple[str, ...]
    name: re.Pattern[str]

    def find(self, rows: list[Row], fields: list[str]) -> Value | None:
        """한 줄을 골라 모든 기간을 그 줄에서 읽는다. 제목만 적은 줄은 건너뛴다"""
        filled = [
            row for row in rows if any(finite(row.get(field)) is not None for field in fields)
        ]
        found = [row for id_ in self.ids for row in filled if row["account_id"] == id_]
        found += [row for row in filled if self.name.fullmatch(_name(row))]
        return _reader(found[0]) if found else None


def _name(row: Row) -> str:
    return re.sub(r"\s", "", NUMBERING.sub("", row["account_nm"] or ""))


def _reader(row: Row) -> Value:
    def value(fields: list[str]) -> float | None:
        return next((v for field in fields if (v := finite(row.get(field))) is not None), None)

    return value


def _nothing(fields: list[str]) -> float | None:
    return None


def _account(name: str, *ids: str) -> Account:
    return Account(ids, re.compile(name))


# "영업손실"처럼 손실만 적은 이름은 쓰지 않는다. 잃은 돈을 양수로 적는 회사가 있어 부호를 알 수 없다
_GAIN = r"(이익|손익)(\(손실\))?"
REVENUE = _account(
    r"매출액?|수익\(매출액\)|매출액\(영업수익\)|영업수익",
    "ifrs-full_Revenue",  # RevenueFromContractsWithCustomers 는 매출의 일부일 수 있어 쓰지 않는다
)
OPERATING = _account(
    rf"영업{_GAIN}", "dart_OperatingIncomeLoss", "ifrs-full_ProfitLossFromOperatingActivities"
)
NET = _account(rf"(연결)?(당기|분기|반기|당분기|당반기)순{_GAIN}", "ifrs-full_ProfitLoss")
# 포괄손익도 "지배기업 소유주지분"으로 나눠 적으므로 순이익이라고 적은 것만 이름으로 찾는다
OWNERS_NET = _account(
    rf"지배(기업|회사|주주)(?!.*({ABOUT_SHARE}|포괄|계속영업|중단영업)).*순{_GAIN}.*",
    "ifrs-full_ProfitLossAttributableToOwnersOfParent",
)
EQUITY = _account("자본총계", "ifrs-full_Equity")
OWNERS_EQUITY = _account(
    r"지배(기업|회사|주주).*(지분|자본|합계|총계)", "ifrs-full_EquityAttributableToOwnersOfParent"
)
LIABILITIES = _account("부채총계", "ifrs-full_Liabilities")

# 당기, 1년 전, 2년 전의 칸. 분기 보고서의 amount 는 석 달 값이라 누적(add)을 쓴다
type Fields = tuple[list[str], list[str], list[str]]
_SUMS: Fields = (["thstrm_add_amount"], ["frmtrm_add_amount"], [])
FIELDS: dict[ReportKind, Fields] = {
    # 1분기에는 석 달 값이 누적과 같아 누적을 비워 두기도 한다
    "q1": (["thstrm_add_amount", "thstrm_amount"], ["frmtrm_add_amount", "frmtrm_q_amount"], []),
    "half": _SUMS,
    "q3": _SUMS,
    "year": (["thstrm_amount"], ["frmtrm_amount"], ["bfefrmtrm_amount"]),
}
NOW = ["thstrm_amount"]


def to_statement(body: Any, year: int, kind: ReportKind, consolidated: bool) -> Statement:
    """모양이 다르면 ValueError"""
    try:
        rows: list[Row] = body["list"]
        sheets = {name: [r for r in rows if r["sj_div"] == name] for name in ("IS", "CIS", "BS")}
        # 손익계산서를 따로 내지 않고 포괄손익계산서에 함께 적는 회사가 있다
        income, balance = sheets["IS"] or sheets["CIS"], sheets["BS"]
        periods = FIELDS[kind]
        fields = [field for period in periods for field in period]
        revenue = REVENUE.find(income, fields) or _nothing
        operating = OPERATING.find(income, fields) or _nothing
        net = _owners(income, NET, OWNERS_NET, fields)
        this, year_ago, two_years_ago = (
            Results(revenue=revenue(p), operating=operating(p), net=net(p)) for p in periods
        )
        return Statement(
            year=year,
            kind=kind,
            consolidated=consolidated,
            currency=rows[0]["currency"],
            url=viewer_url(rows[0]["rcept_no"]),
            results=this,
            year_ago=year_ago,
            two_years_ago=two_years_ago,
            equity=_owners(balance, EQUITY, OWNERS_EQUITY, NOW)(NOW),
            total_equity=(EQUITY.find(balance, NOW) or _nothing)(NOW),
            liabilities=(LIABILITIES.find(balance, NOW) or _nothing)(NOW),
        )
    except (LookupError, TypeError, AttributeError) as error:
        raise ValueError("재무제표의 모양이 아니다") from error


def _owners(rows: list[Row], whole: Account, owners: Account, fields: list[str]) -> Value:
    """지배주주의 몫. 나눠 적지 않았으면 전체가 그 몫이다. 나눴는데 그 몫을 찾지 못하면 알 수 없다"""
    if found := owners.find(rows, fields):
        return found
    if any(map(_is_split, rows)):
        return _nothing
    return whole.find(rows, fields) or _nothing


def _is_split(row: Row) -> bool:
    name = _name(row)
    named = SPLIT_NAME.fullmatch(name) and ABOUT_SHARE not in name
    return bool(named) or SPLIT_ID in (row["account_id"] or "")


def viewer_url(receipt: str) -> str:
    """주소에 넣을 값이라 열네 자리 숫자만 받는다. 아니면 ValueError"""
    if not re.fullmatch(r"[0-9]{14}", receipt):
        raise ValueError("접수번호가 아니다")
    return VIEWER_URL + receipt
