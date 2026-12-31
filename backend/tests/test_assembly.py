import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app
from app.market.threaded import ThreadedCaller
from app.services.market.breadth import BreadthService
from app.services.market.etfs import EtfService


def test_everything_made_is_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """실제 조립: 스레드 풀을 빠짐없이 닫고, 뒤에서 도는 작업을 그것이 쓰는 풀보다 먼저 멈춘다"""
    made: list[ThreadedCaller] = []
    closed: list[object] = []
    init, close = ThreadedCaller.__init__, ThreadedCaller.close

    def record_init(self: ThreadedCaller, **options: object) -> None:
        init(self, **options)  # type: ignore[arg-type]
        made.append(self)

    def record_close(self: ThreadedCaller) -> None:
        closed.append(self)
        close(self)

    async def record_stop(self: object) -> None:
        closed.append(type(self))

    monkeypatch.setattr(ThreadedCaller, "__init__", record_init)
    monkeypatch.setattr(ThreadedCaller, "close", record_close)
    for service in (BreadthService, EtfService):
        monkeypatch.setattr(service, "aclose", record_stop)
    # 키가 없으면 국내 목록을 받지 않아 외부를 부르지 않는다
    app = create_app(Settings(_env_file=None, data_go_kr_service_key=SecretStr("")))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert closed == []
    assert [item for item in closed if isinstance(item, ThreadedCaller)]
    assert {id(pool) for pool in made} <= {id(item) for item in closed}
    for service in (app.state.breadth_service, app.state.etf_service):
        assert closed.index(type(service)) < closed.index(service._source._caller)
