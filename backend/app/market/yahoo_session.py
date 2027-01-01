"""야후 주소 직접 호출. 야후는 일반 HTTP 클라이언트를 자주 429 로 거절해 yfinance 의 세션(내부 클래스 YfData)으로
부른다(ADR 0012) — 이 파일에서만 쓴다. 2026-12-25 실측: 검색 16번 중 httpx2 는 9번 거절, 이 세션은 0번.

YfData.get 은 인증값(crumb)이 있어야 하는 주소에만 쓴다(get_authorized, post_authorized). 인증값을 먼저 받고 오류면 다시 받아 한 번
더 부르는데, 그동안 일봉과 함께 쓰는 락을 잡는다. 검색·spark·실적 달력은 인증값이 필요 없다."""

from typing import Any

from yfinance.data import YfData

from app.market.http import ProviderError


class YahooResponseError(Exception):
    """응답이 오류이거나 모양이 다르다. 일시적일 수 있어 재시도한다"""


class YahooUnauthorizedError(YahooResponseError):
    """인증값(crumb)이 없거나 낡았다"""


def get(url: str, params: dict[str, Any], timeout: float) -> Any:
    """응답 객체. 오류 응답도 그대로 돌려준다"""
    return YfData()._session.get(url, params=params, timeout=timeout)


def get_authorized(url: str, params: dict[str, Any], timeout: float) -> Any:
    """인증값을 붙여 부른다. timeout 은 요청 하나의 시한이고, 인증값을 받느라 여러 번 요청할 수 있다"""
    return _authorized(YfData().get(url, params=params, timeout=timeout))


def post_authorized(url: str, params: dict[str, Any], body: dict[str, Any], timeout: float) -> Any:
    """get_authorized 와 같고 body 를 JSON 으로 보낸다"""
    return _authorized(YfData().post(url, body=body, params=params, timeout=timeout))


def _authorized(response: Any) -> Any:
    """인증값을 받는 주소가 429 로 거절하면 yfinance 는 인증값 없이 불러 401 을 받는다. 다시 부르면 새로 받는다
    (2027-01-01 실측: 막 켠 서버의 첫 요청들에서 잦다)"""
    if response.status_code == 401:
        raise YahooUnauthorizedError("HTTP 401")
    return response


def _check(response: Any) -> None:
    """다시 해도 같은 오류(429 를 뺀 4xx)는 ProviderError"""
    status = response.status_code
    if 400 <= status < 500 and status != 429:
        raise ProviderError(f"yahoo: HTTP {status}", status=status)
    if status != 200:
        raise YahooResponseError(f"HTTP {status}")


def read_json(response: Any) -> Any:
    _check(response)
    return response.json()


def read_text(response: Any) -> str:
    _check(response)
    return str(response.text)


def retryable(error: Exception) -> bool:
    return not isinstance(error, ProviderError)
