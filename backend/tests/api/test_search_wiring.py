import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app
from app.market.http import RetryPolicy
from app.market.krx_listing import KrxListingSource
from app.market.schemas import Symbol


def test_app_wires_and_closes_yahoo_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """실제 조립: 검색 시한 3초, 재시도 2회, 앱이 끝나면 스레드 풀을 닫는다"""
    made: list[tuple[str, object]] = []

    class Source:
        def __init__(self, cache: object, **kwargs: object) -> None:
            made.append(("open", kwargs))

        def close(self) -> None:
            made.append(("close", None))

    monkeypatch.setattr("app.services.chart.assembly.YahooSearchSource", Source)
    # 키가 없으면 국내 목록을 받지 않아 외부를 부르지 않는다
    settings = Settings(_env_file=None, data_go_kr_service_key=SecretStr(""))
    app = create_app(settings)
    app.state.chart_service = app.state.backtest_service = app.state.overview_service = None
    with TestClient(app):
        assert made == [("open", {"timeout_seconds": 3.0, "retry": RetryPolicy(attempts=2)})]
    assert made[-1] == ("close", None)


def test_finds_korean_names_without_key() -> None:
    """인증키가 없어도 자주 찾는 종목은 한글로 찾는다. 한글은 야후로 보내지 않아 외부를 부르지 않는다"""
    app = create_app(Settings(_env_file=None, data_go_kr_service_key=SecretStr("")))
    app.state.chart_service = app.state.backtest_service = app.state.overview_service = None
    with TestClient(app) as client:
        found = {
            q: client.get("/api/symbols", params={"q": q}).json()[0]["code"]
            for q in ("삼성전자", "엔비디아", "원유")
        }
    assert found == {"삼성전자": "005930.KS", "엔비디아": "NVDA", "원유": "CL=F"}


def test_krx_name_wins_over_popular_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """회사 이름이 바뀌면 코드에 적어 둔 이름이 아니라 국내 전체 목록의 이름을 보인다"""

    async def search(self: KrxListingSource, query: str, limit: int) -> list[Symbol]:
        return [Symbol(code="005930.KS", name="새 이름", market="KOSPI", kind="stock")]

    monkeypatch.setattr(KrxListingSource, "search", search)
    app = create_app(Settings(_env_file=None, data_go_kr_service_key=SecretStr("")))
    app.state.chart_service = app.state.backtest_service = app.state.overview_service = None
    with TestClient(app) as client:
        found = client.get("/api/symbols", params={"q": "삼성전자"}).json()
    assert {s["code"]: s["name"] for s in found}["005930.KS"] == "새 이름"
