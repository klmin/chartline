import httpx2
import pytest

from app.market.http import ProviderError

from .fakes import http_with


async def test_retries_retryable_status_then_succeeds() -> None:
    calls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(503) if len(calls) < 3 else httpx2.Response(200, json={"ok": True})

    assert await http_with(handler).get_json("https://p.example/x") == {"ok": True}
    assert len(calls) == 3


async def test_gives_up_after_attempts_on_timeout() -> None:
    calls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        raise httpx2.ReadTimeout("slow", request=request)

    with pytest.raises(ProviderError, match="timeout"):
        await http_with(handler).get_json("https://p.example/x")
    assert len(calls) == 3


async def test_does_not_retry_client_error() -> None:
    calls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(404)

    with pytest.raises(ProviderError, match="HTTP 404"):
        await http_with(handler).get_json("https://p.example/x")
    assert len(calls) == 1


async def test_error_message_has_no_query_string() -> None:
    """인증키가 쿼리에 들어가므로 예외 메시지에 URL 을 넣지 않는다"""

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(401)

    with pytest.raises(ProviderError) as error:
        await http_with(handler, name="data.go.kr").get_json(
            "https://p.example/x", params={"serviceKey": "SECRET"}
        )
    assert "SECRET" not in str(error.value)


async def test_non_json_response_is_provider_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            text="<OpenAPI_ServiceResponse>SERVICE KEY IS NOT REGISTERED</OpenAPI_ServiceResponse>",
        )

    with pytest.raises(ProviderError, match="JSON"):
        await http_with(handler).get_json("https://p.example/x")


async def test_decoding_error_is_provider_error() -> None:
    calls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(200, headers={"Content-Encoding": "gzip"}, content=b"not gzip")

    with pytest.raises(ProviderError, match="DecodingError"):
        await http_with(handler).get_json("https://p.example/x")
    assert len(calls) == 1
