"""금융감독원 DART 의 공시 목록(ADR 0050)과 재무제표(ADR 0054). 회사를 DART 의 고유번호로 찾으므로 고유번호 표를 먼저 받아 둔다."""

import asyncio
import contextlib
import io
import logging
import re
import time
import zipfile
import zlib
from collections.abc import Callable
from datetime import date, datetime
from functools import partial
from typing import Any
from xml.etree import ElementTree

from pydantic import SecretStr

from app.market.http import ProviderError, ResilientHttp
from app.market.numbers import finite
from app.market.schemas import Filing, ReportKind, Results, Statement

log = logging.getLogger(__name__)

STATEMENT_URL = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"
LIST_URL = "https://opendart.fss.or.kr/api/list.json"
CODES_URL = "https://opendart.fss.or.kr/api/corpCode.xml"
VIEWER_URL = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="

CODES_TTL_SECONDS = 24 * 3600
RETRY_SECONDS = 600
MAX_CODES_BYTES = 100_000_000  # 풀면 20MB 쯤이다. 깨진 파일이 메모리를 다 쓰지 못하게 한다
OK, EMPTY = "000", "013"
REPORTS: dict[ReportKind, str] = {"q1": "11013", "half": "11012", "q3": "11014", "year": "11011"}


def to_corp_codes(archive: bytes) -> dict[str, str]:
    """상장한 회사의 종목코드 → 고유번호. 키가 틀리면 zip 이 아니라 오류를 적은 XML 이 온다. 그때는 ValueError"""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as file:
            member = file.infolist()[0]
            if member.file_size > MAX_CODES_BYTES:
                raise ValueError("고유번호 파일이 너무 크다")
            codes: dict[str, str] = {}
            with file.open(member) as xml:
                for _, item in ElementTree.iterparse(xml):
                    if item.tag != "list":
                        continue
                    stock = (item.findtext("stock_code") or "").strip()
                    corp = (item.findtext("corp_code") or "").strip()
                    if stock and corp:
                        codes[stock] = corp
                    item.clear()
    # 깨진 압축, 암호, 모르는 압축 방식, 모르는 글자 인코딩
    except (
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        LookupError,
        RuntimeError,
        ElementTree.ParseError,
    ) as error:
        raise ValueError("고유번호 파일이 아니다") from error
    if not codes:
        raise ValueError("고유번호 파일에 상장한 회사가 없다")
    return codes


def to_filings(body: Any) -> list[Filing]:
    """최근 것부터. 모양이 다르면 ValueError"""
    try:
        return [
            Filing(
                day=datetime.strptime(row["rcept_dt"], "%Y%m%d").date(),
                title=" ".join(row["report_nm"].split()),  # 칸을 맞추는 빈칸이 섞여 온다
                filer=row["flr_nm"].strip(),
                url=VIEWER_URL + _digits(row["rcept_no"]),
            )
            for row in body["list"]
        ]
    except (LookupError, TypeError, AttributeError) as error:
        raise ValueError("공시 목록의 모양이 아니다") from error


type Row = dict[str, Any]
type Rule = Callable[[Row], bool]


def _account(ids: set[str], name: str) -> Rule:
    """표준계정이 아니면 이름으로 찾는다"""
    pattern = re.compile(name)
    return lambda row: (
        row["account_id"] in ids
        or (
            not row["account_id"].startswith(("ifrs", "dart"))
            and pattern.fullmatch(re.sub(r"[\s.ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", "", row["account_nm"])) is not None
        )
    )


_LOSS = r"(\(손실\))?"
REVENUE = _account({"ifrs-full_Revenue"}, r"매출액?|수익\(매출액\)|영업수익")
OPERATING = _account({"dart_OperatingIncomeLoss"}, rf"영업이익{_LOSS}")
NET = _account({"ifrs-full_ProfitLoss"}, rf"(당기|분기|반기)순이익{_LOSS}")
OWNERS_NET = _account(
    {"ifrs-full_ProfitLossAttributableToOwnersOfParent"}, r"지배(기업|회사).*(순이익|소유주지분).*"
)
OTHERS_NET = _account({"ifrs-full_ProfitLossAttributableToNoncontrollingInterests"}, r"비지배.*")
EQUITY = _account({"ifrs-full_Equity"}, "자본총계")
OWNERS_EQUITY = _account(
    {"ifrs-full_EquityAttributableToOwnersOfParent"}, r"지배(기업|회사).*(지분|자본).*"
)
OTHERS_EQUITY = _account({"ifrs-full_NoncontrollingInterests"}, r"비지배.*")
LIABILITIES = _account({"ifrs-full_Liabilities"}, "부채총계")

# 당기, 1년 전, 2년 전의 칸. 분기 보고서의 amount 는 석 달 값이라 누적(add)을 쓴다
type _Fields = tuple[list[str], list[str], list[str]]
_SUMS: _Fields = (["thstrm_add_amount"], ["frmtrm_add_amount"], [])
FIELDS: dict[ReportKind, _Fields] = {
    # 1분기에는 석 달 값이 누적과 같아 누적을 비워 두기도 한다
    "q1": (["thstrm_add_amount", "thstrm_amount"], ["frmtrm_add_amount", "frmtrm_q_amount"], []),
    "half": _SUMS,
    "q3": _SUMS,
    "year": (["thstrm_amount"], ["frmtrm_amount"], ["bfefrmtrm_amount"]),
}


def to_statement(body: Any, year: int, kind: ReportKind, consolidated: bool) -> Statement:
    """모양이 다르면 ValueError"""
    try:
        rows: list[Row] = body["list"]
        # 손익계산서를 따로 내지 않고 포괄손익계산서에 함께 적는 회사가 있다
        income = [r for r in rows if r["sj_div"] == "IS"] or [
            r for r in rows if r["sj_div"] == "CIS"
        ]
        balance = [r for r in rows if r["sj_div"] == "BS"]

        def results(fields: list[str]) -> Results:
            return Results(
                revenue=_amount(income, REVENUE, fields),
                operating=_amount(income, OPERATING, fields),
                net=_owners(income, NET, OWNERS_NET, OTHERS_NET, fields),
            )

        this, year_ago, two_years_ago = map(results, FIELDS[kind])
        return Statement(
            year=year,
            kind=kind,
            consolidated=consolidated,
            currency=rows[0]["currency"],
            url=VIEWER_URL + _digits(rows[0]["rcept_no"]),
            results=this,
            year_ago=year_ago,
            two_years_ago=two_years_ago,
            equity=_owners(balance, EQUITY, OWNERS_EQUITY, OTHERS_EQUITY, ["thstrm_amount"]),
            total_equity=_amount(balance, EQUITY, ["thstrm_amount"]),
            liabilities=_amount(balance, LIABILITIES, ["thstrm_amount"]),
        )
    except (LookupError, TypeError, AttributeError) as error:
        raise ValueError("재무제표의 모양이 아니다") from error


def _amount(rows: list[Row], rule: Rule, fields: list[str]) -> float | None:
    """제목만 적은 줄이 섞여 있어 값이 있는 첫 줄을 쓴다"""
    found = (finite(row.get(field)) for row in rows if rule(row) for field in fields)
    return next((value for value in found if value is not None), None)


def _owners(
    rows: list[Row], whole: Rule, owners: Rule, others: Rule, fields: list[str]
) -> float | None:
    """지배주주의 몫. 나눠 적지 않았으면 전체가 그 몫이다. 다른 주주의 몫만 보이면 알 수 없다"""
    if any(map(owners, rows)):
        return _amount(rows, owners, fields)
    return None if any(map(others, rows)) else _amount(rows, whole, fields)


def _digits(value: str) -> str:
    if not re.fullmatch(r"[0-9]{14}", value):
        raise ValueError("접수번호가 아니다")
    return value


class DartFilings:
    name = "금융감독원 DART"

    def __init__(
        self, http: ResilientHttp, key: SecretStr, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._http = http
        self._key = key
        self._clock = clock
        self._codes: dict[str, str] = {}
        self._next_refresh = 0.0
        self._refreshing: asyncio.Task[None] | None = None

    async def filings(self, stock_code: str, since: date, limit: int) -> list[Filing]:
        """stock_code 는 여섯 자리. 공시하는 회사가 아니면(ETF 등) 빈 목록, 장애면 ProviderError"""
        params = {"bgn_de": since.strftime("%Y%m%d"), "page_count": limit}
        return await self._ask(LIST_URL, stock_code, params, to_filings) or []

    async def statement(self, stock_code: str, year: int, kind: ReportKind) -> Statement | None:
        """자회사를 합친 것(연결)을 먼저 찾고, 없으면 그 회사만의 것(별도)을 쓴다"""
        for consolidated in (True, False):
            params = {
                "bsns_year": str(year),
                "reprt_code": REPORTS[kind],
                "fs_div": "CFS" if consolidated else "OFS",
            }
            read = partial(to_statement, year=year, kind=kind, consolidated=consolidated)
            if found := await self._ask(STATEMENT_URL, stock_code, params, read):
                return found
        return None

    async def _ask[T](
        self, url: str, stock_code: str, params: dict[str, Any], read: Callable[[Any], T]
    ) -> T | None:
        """공시하는 회사가 아니거나 자료가 없으면 None"""
        codes = await self._corp_codes()
        # 우선주(005935)는 표에 없을 수 있다. 같은 회사의 보통주(005930)로 찾는다
        corp_code = codes.get(stock_code) or codes.get(stock_code[:5] + "0")
        if corp_code is None:
            return None
        key = {"crtfc_key": self._key.get_secret_value(), "corp_code": corp_code}
        body = await self._http.get_json(url, key | params)
        # 키가 틀리거나 한도를 넘어도 HTTP 200 이고 status 로 알린다
        status = body.get("status") if isinstance(body, dict) else None
        if status == EMPTY:
            return None
        if status != OK:
            raise ProviderError(f"{self.name}: 요청을 처리하지 않았다", code=_short(status))
        try:
            return read(body)
        except ValueError as error:
            raise ProviderError(f"{self.name}: {error}") from None

    async def _corp_codes(self) -> dict[str, str]:
        """옛 표가 있으면 바로 쓰고 새 표는 뒤에서 받는다. 받지 못하면 잠시 다시 부르지 않는다"""
        if self._refreshing is None and self._clock() >= self._next_refresh:
            self._refreshing = asyncio.create_task(self._refresh(), name="dart-corp-codes")
        if not self._codes and self._refreshing is not None:
            await asyncio.shield(self._refreshing)  # 함께 온 요청은 한 번의 결과를 나눈다
        if not self._codes:
            raise ProviderError(f"{self.name}: 고유번호를 받지 못했다")
        return self._codes

    async def _refresh(self) -> None:
        wait = RETRY_SECONDS
        try:
            archive = await self._http.get_bytes(
                CODES_URL, {"crtfc_key": self._key.get_secret_value()}
            )
            self._codes = await asyncio.to_thread(to_corp_codes, archive)
            wait = CODES_TTL_SECONDS
        except (ProviderError, ValueError) as error:
            log.warning("DART 고유번호를 받지 못했다: %s", error)
        finally:
            self._next_refresh = self._clock() + wait
            self._refreshing = None

    async def aclose(self) -> None:
        if self._refreshing is not None:
            self._refreshing.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._refreshing


def _short(status: object) -> str | None:
    return status if isinstance(status, str) and re.fullmatch(r"[0-9]{3}", status) else None
