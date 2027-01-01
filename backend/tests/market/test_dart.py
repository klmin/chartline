import asyncio
import io
import zipfile
from datetime import date
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.market.dart import CODES_TTL_SECONDS, RETRY_SECONDS, DartFilings, to_corps
from app.market.http import ProviderError
from app.market.schemas import Filing

from .fakes import http_with

KEY = "secret-key"
SINCE = date(2026, 1, 1)


def archive(*companies: tuple[str, ...]) -> bytes:
    rows = "".join(
        f"<list><corp_code>{corp}</corp_code><corp_name>{name[0] if name else '회사'}</corp_name>"
        f"<stock_code>{stock}</stock_code><modify_date>20260101</modify_date></list>"
        for corp, stock, *name in companies
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr(
            "CORPCODE.xml", f'<?xml version="1.0" encoding="UTF-8"?><result>{rows}</result>'
        )
    return buffer.getvalue()


def damaged(content: bytes) -> bytes:
    """압축한 내용의 앞부분만 깨뜨린다"""
    start = content.index(b"CORPCODE.xml") + len("CORPCODE.xml")
    return content[:start] + b"\xff" * 8 + content[start + 8 :]


CODES = archive(("00126380", "005930"), ("00000001", " "))
ROW = {
    "corp_code": "00126380",
    "report_nm": "[기재정정]주요사항보고서(자기주식취득결정)           ",
    "rcept_no": "20261230000123",
    "flr_nm": "삼성전자",
    "rcept_dt": "20261230",
    "rm": "",
}


class Dart:
    """고유번호 파일과 목록을 차례로 준다"""

    def __init__(self, listing: Any, codes: httpx2.Response | None = None) -> None:
        self.listing = listing
        self.codes = codes or httpx2.Response(200, content=CODES)
        self.sent: list[httpx2.URL] = []
        self.now = 0.0
        self.source = DartFilings(http_with(self.handle), SecretStr(KEY), clock=lambda: self.now)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.sent.append(request.url)
        if request.url.path.endswith("corpCode.xml"):
            return self.codes
        return httpx2.Response(200, json=self.listing)

    def paths(self) -> list[str]:
        return [url.path.rpartition("/")[2] for url in self.sent]


async def test_finds_the_company_and_lists_its_filings() -> None:
    dart = Dart({"status": "000", "list": [ROW]})

    assert await dart.source.filings("005930", SINCE, 10) == [
        Filing(
            day=date(2026, 12, 30),
            title="[기재정정]주요사항보고서(자기주식취득결정)",
            filer="삼성전자",
            url="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261230000123",
        )
    ]
    assert dict(dart.sent[1].params) == {
        "crtfc_key": KEY,
        "corp_code": "00126380",
        "bgn_de": "20260101",
        "page_count": "10",
    }


async def test_what_does_not_file_has_none() -> None:
    dart = Dart({"status": "000", "list": [ROW]})
    assert await dart.source.filings("069500", SINCE, 10) == []  # ETF
    assert dart.paths() == ["corpCode.xml"]


async def test_no_filing_in_the_period() -> None:
    assert await Dart({"status": "013"}).source.filings("005930", SINCE, 10) == []


@pytest.mark.parametrize(
    "listing",
    [
        [],
        {"status": "010", "message": f"{KEY} 는 등록되지 않은 인증키입니다."},
        {"status": "020"},
        {"status": "000"},
        {"status": "000", "list": [{}]},
        {"status": "000", "list": [ROW | {"rcept_no": "1&x=javascript:"}]},
        {"status": "000", "list": [ROW | {"rcept_dt": "어제"}]},
    ],
)
async def test_other_answers_are_failures(listing: Any) -> None:
    with pytest.raises(ProviderError) as error:
        await Dart(listing).source.filings("005930", SINCE, 10)
    assert KEY not in str(error.value)


async def test_codes_are_fetched_once_a_day() -> None:
    dart = Dart({"status": "013"})
    await dart.source.filings("005930", SINCE, 10)
    await dart.source.filings("005930", SINCE, 10)
    assert dart.paths().count("corpCode.xml") == 1

    dart.now = CODES_TTL_SECONDS
    dart.codes = httpx2.Response(200, content=damaged(CODES))
    await dart.source.filings("005930", SINCE, 10)  # 어제 것을 바로 쓰고 새것은 뒤에서 받는다
    await asyncio.sleep(0.05)
    await dart.source.filings("005930", SINCE, 10)
    assert dart.paths().count("corpCode.xml") == 2


async def test_without_codes_all_fail_at_once_and_wait_before_asking_again() -> None:
    dart = Dart({"status": "013"}, httpx2.Response(200, content=b"<result/>"))
    ask = [dart.source.filings("005930", SINCE, 10) for _ in range(5)]
    assert {type(it) for it in await asyncio.gather(*ask, return_exceptions=True)} == {
        ProviderError
    }
    with pytest.raises(ProviderError):
        await dart.source.filings("005930", SINCE, 10)
    assert dart.paths() == ["corpCode.xml"]

    dart.now = RETRY_SECONDS
    dart.codes = httpx2.Response(200, content=CODES)
    assert await dart.source.filings("005930", SINCE, 10) == []


async def test_preferred_stock_uses_the_same_company() -> None:
    dart = Dart({"status": "000", "list": [ROW]})
    assert len(await dart.source.filings("005935", SINCE, 10)) == 1


@pytest.mark.parametrize(
    "content", [b"", b"PK", archive(), archive(("00000001", " ")), damaged(CODES)]
)
def test_broken_codes(content: bytes) -> None:
    with pytest.raises(ValueError, match="고유번호"):
        to_corps(content)
