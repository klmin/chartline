from types import SimpleNamespace
from typing import Any

import pytest

from app.market import yahoo_session
from app.market.http import ProviderError
from app.market.yahoo_session import YahooUnauthorizedError, read_json, retryable


@pytest.mark.parametrize("call", ["get", "post"])
def test_missing_crumb_is_retried(monkeypatch: pytest.MonkeyPatch, call: str) -> None:
    def answer(status: int) -> Any:
        response = SimpleNamespace(status_code=status)
        return lambda: SimpleNamespace(
            get=lambda *_, **__: response, post=lambda *_, **__: response
        )

    def ask() -> Any:
        if call == "get":
            return yahoo_session.get_authorized("https://x", {}, 1)
        return yahoo_session.post_authorized("https://x", {}, {}, 1)

    monkeypatch.setattr(yahoo_session, "YfData", answer(401))
    with pytest.raises(YahooUnauthorizedError) as error:
        ask()
    assert retryable(error.value)
    monkeypatch.setattr(yahoo_session, "YfData", answer(404))  # 없는 종목은 다시 묻지 않는다
    with pytest.raises(ProviderError) as missing:
        read_json(ask())
    assert missing.value.status == 404
