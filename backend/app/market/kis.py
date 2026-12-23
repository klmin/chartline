"""한국투자증권 Open API 의 국내 일봉 호출(ADR 0014). 토큰 발급과 일봉 조회 두 주소만 부른다.

같은 앱키로 주문도 되므로 앱키·시크릿·토큰을 로그·예외에 넣지 않는다. 아직 차트에는 연결하지 않았고 실측(kis_measure)만 쓴다."""

import asyncio
from datetime import date
from typing import Any, Literal

from pydantic import SecretStr

from app.market.http import ProviderError, ResilientHttp

KisEnv = Literal["demo", "real"]

BASE_URLS: dict[KisEnv, str] = {
    "demo": "https://openapivts.koreainvestment.com:29443",
    "real": "https://openapi.koreainvestment.com:9443",
}
TOKEN_PATH = "/oauth2/tokenP"
DAILY_PATH = "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice"
DAILY_TR_ID = "FHKST03010100"
MAX_BARS = 100
# 토큰 발급은 error_code, 조회는 msg_cd 에 오류 코드를 준다
ERROR_CODE_FIELDS = ("msg_cd", "error_code")

type KisRow = dict[str, str]


class KisToken:
    """메모리에만 두는 접근 토큰. 동시에 온 요청은 발급 한 번을 함께 기다린다.
    http 는 재시도하지 않는 것을 준다: 발급은 1분에 한 번이고 할 때마다 알림톡이 간다"""

    def __init__(
        self, http: ResilientHttp, *, base_url: str, app_key: SecretStr, app_secret: SecretStr
    ) -> None:
        self._http = http
        self._url = base_url + TOKEN_PATH
        self._key = app_key
        self._secret = app_secret
        self._token: SecretStr | None = None
        self._lock = asyncio.Lock()

    async def headers(self) -> dict[str, str]:
        async with self._lock:
            if self._token is None:
                self._token = await self._issue()
        return {
            "authorization": f"Bearer {self._token.get_secret_value()}",
            "appkey": self._key.get_secret_value(),
            "appsecret": self._secret.get_secret_value(),
            "custtype": "P",
            "content-type": "application/json; charset=utf-8",
        }

    async def _issue(self) -> SecretStr:
        payload = await self._http.post_json(
            self._url,
            {
                "grant_type": "client_credentials",
                "appkey": self._key.get_secret_value(),
                "appsecret": self._secret.get_secret_value(),
            },
        )
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not token:
            raise ProviderError("kis: 토큰이 없는 응답")
        return SecretStr(token)


class KisDaily:
    """KRX 일봉 한 구간(최대 100봉)을 제공처가 준 문자열 그대로, 날짜 오름차순으로 돌려준다"""

    def __init__(self, http: ResilientHttp, token: KisToken, *, base_url: str) -> None:
        self._http = http
        self._token = token
        self._url = base_url + DAILY_PATH

    async def window(self, code: str, start: date, end: date, *, adjusted: bool) -> list[KisRow]:
        """code 는 6자리 단축코드(005930), start·end 는 둘 다 포함"""
        return to_rows(await self.payload(code, start, end, adjusted=adjusted))

    async def payload(self, code: str, start: date, end: date, *, adjusted: bool) -> Any:
        """받은 본문 그대로. 응답 모양을 볼 때만 쓰고, 로그·예외에 통째로 넣지 않는다"""
        return await self._http.get_json(
            self._url,
            params={
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": code,
                "FID_INPUT_DATE_1": f"{start:%Y%m%d}",
                "FID_INPUT_DATE_2": f"{end:%Y%m%d}",
                "FID_PERIOD_DIV_CODE": "D",
                "FID_ORG_ADJ_PRC": "0" if adjusted else "1",
            },
            headers={**await self._token.headers(), "tr_id": DAILY_TR_ID},
        )


def to_rows(payload: Any) -> list[KisRow]:
    """HTTP 200 이어도 rt_cd 가 0 이 아니면 실패다. 봉이 없는 구간은 날짜 없는 빈 행으로 올 수 있어 버린다"""
    if not isinstance(payload, dict):
        raise ProviderError("kis: 예상과 다른 응답")
    if payload.get("rt_cd") != "0":
        code = payload.get("msg_cd")
        code = code if isinstance(code, str) and code.isalnum() and len(code) <= 20 else None
        raise ProviderError(f"kis: 실패 응답 {code or ''}".rstrip(), status=200, code=code)
    rows = payload.get("output2")
    if not isinstance(rows, list):
        raise ProviderError("kis: 일봉이 없는 응답")
    return sorted(
        (row for row in rows if isinstance(row, dict) and row.get("stck_bsop_date")),
        key=lambda row: str(row["stck_bsop_date"]),
    )
