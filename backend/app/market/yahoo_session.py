"""야후 주소 직접 호출. 야후는 일반 HTTP 클라이언트를 자주 429 로 거절해 yfinance 의 세션(내부 클래스 YfData)으로
부른다(ADR 0012) — 이 파일에서만 쓴다. 2026-12-25 실측: 검색 16번 중 httpx2 는 9번 거절, 이 세션은 0번.

YfData.get 은 쓰지 않는다. 인증값(crumb)을 먼저 받고 오류면 다시 받아 한 번 더 부르는데, 그동안 일봉과 함께 쓰는
락을 시한 없이 잡는다. 여기서 부르는 주소(검색·spark)는 인증값이 필요 없다."""

from typing import Any

from yfinance.data import YfData

from app.market.http import ProviderError


class YahooResponseError(Exception):
    """응답이 오류이거나 모양이 다르다. 일시적일 수 있어 재시도한다"""


def get(url: str, params: dict[str, Any], timeout: float) -> Any:
    """응답 객체. 오류 응답도 그대로 돌려준다"""
    return YfData()._session.get(url, params=params, timeout=timeout)


def read_json(response: Any) -> Any:
    """다시 해도 같은 오류(429 를 뺀 4xx)는 ProviderError"""
    status = response.status_code
    if 400 <= status < 500 and status != 429:
        raise ProviderError(f"yahoo: HTTP {status}", status=status)
    if status != 200:
        raise YahooResponseError(f"HTTP {status}")
    return response.json()


def retryable(error: Exception) -> bool:
    return not isinstance(error, ProviderError)
