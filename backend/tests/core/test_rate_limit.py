from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.rate_limit import RateLimit


class Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


def make_app(clock: Clock) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RateLimit, limit=2, window_seconds=60, clock=clock)

    @app.get("/api/x")
    @app.get("/page")
    def ok() -> str:
        return "ok"

    return app


def test_rejects_over_limit_until_window_ends() -> None:
    clock = Clock()
    client = TestClient(make_app(clock))

    assert [client.get("/api/x").status_code for _ in range(3)] == [200, 200, 429]

    clock.now += 45
    rejected = client.get("/api/x")
    assert rejected.status_code == 429
    assert rejected.headers["retry-after"] == "16"

    clock.now += 15
    assert client.get("/api/x").status_code == 200


def test_counts_each_ip_separately() -> None:
    app = make_app(Clock())
    first, second = (TestClient(app, client=(ip, 1)) for ip in ("203.0.113.1", "203.0.113.2"))

    assert [first.get("/api/x").status_code for _ in range(3)] == [200, 200, 429]
    assert second.get("/api/x").status_code == 200


def test_path_limit_is_separate() -> None:
    app = FastAPI()
    app.add_middleware(RateLimit, limit=5, path_limits={"/api/heavy": 1}, clock=Clock())
    client = TestClient(app)  # 경로가 없어 제한을 넘지 않으면 404 다

    assert [client.get("/api/heavy").status_code for _ in range(2)] == [404, 429]
    assert [client.get("/api/x").status_code for _ in range(4)] == [404, 404, 404, 429]


def test_path_limit_counts_every_symbol_together() -> None:
    app = FastAPI()
    limits = {"/api/symbols/{code}/profile": 2}
    app.add_middleware(RateLimit, limit=9, path_limits=limits, clock=Clock())
    client = TestClient(app)

    paths = ["AAPL/profile", "BRK-B/profile", "AAPL/daily", "005930.KS/profile", "AAPL/daily"]
    codes = [client.get(f"/api/symbols/{path}").status_code for path in paths]
    assert codes == [404, 404, 404, 429, 404]


def test_pages_are_not_limited() -> None:
    client = TestClient(make_app(Clock()))

    assert {client.get("/page").status_code for _ in range(5)} == {200}
