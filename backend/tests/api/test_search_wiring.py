import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app
from app.market.http import RetryPolicy


def test_app_wires_and_closes_yahoo_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """실제 조립: 검색 시한 3초, 재시도 2회, 앱이 끝나면 스레드 풀을 닫는다"""
    made: list[tuple[str, object]] = []

    class Source:
        def __init__(self, cache: object, **kwargs: object) -> None:
            made.append(("open", kwargs))

        def close(self) -> None:
            made.append(("close", None))

    monkeypatch.setattr("app.main.YahooSearchSource", Source)
    # 키가 없으면 국내 목록을 받지 않아 외부를 부르지 않는다
    settings = Settings(_env_file=None, data_go_kr_service_key=SecretStr(""))
    app = create_app(settings)
    app.state.chart_service = app.state.backtest_service = app.state.overview_service = None
    with TestClient(app):
        assert made == [("open", {"timeout_seconds": 3.0, "retry": RetryPolicy(attempts=2)})]
    assert made[-1] == ("close", None)
