"""금융감독원 DART 의 공시 목록(ADR 0050). 회사를 DART 의 고유번호로 찾으므로 고유번호 표를 먼저 받아 둔다."""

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
from typing import Any
from xml.etree import ElementTree

from pydantic import SecretStr

from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import Filing

log = logging.getLogger(__name__)

LIST_URL = "https://opendart.fss.or.kr/api/list.json"
CODES_URL = "https://opendart.fss.or.kr/api/corpCode.xml"
VIEWER_URL = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="

CODES_TTL_SECONDS = 24 * 3600
RETRY_SECONDS = 600
MAX_CODES_BYTES = 100_000_000  # 풀면 20MB 쯤이다. 깨진 파일이 메모리를 다 쓰지 못하게 한다
OK, EMPTY = "000", "013"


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
        codes = await self._corp_codes()
        # 우선주(005935)는 표에 없을 수 있다. 같은 회사의 보통주(005930)로 찾는다
        corp_code = codes.get(stock_code) or codes.get(stock_code[:5] + "0")
        if corp_code is None:
            return []
        body = await self._http.get_json(
            LIST_URL,
            {
                "crtfc_key": self._key.get_secret_value(),
                "corp_code": corp_code,
                "bgn_de": since.strftime("%Y%m%d"),
                "page_count": limit,
            },
        )
        # 키가 틀리거나 한도를 넘어도 HTTP 200 이고 status 로 알린다
        status = body.get("status") if isinstance(body, dict) else None
        if status == EMPTY:
            return []
        if status != OK:
            raise ProviderError(f"{self.name}: 요청을 처리하지 않았다", code=_short(status))
        try:
            return to_filings(body)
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
