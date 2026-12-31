from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.cache import TtlCache
from app.main import create_app
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError
from app.market.schemas import DailyCandles
from app.market.search import SymbolSearch
from app.services.chart.chart import ChartService
from tests.market.fakes import FakeSource, stock
from tests.services.chart.test_chart import CANDLE, FakeCandles
from tests.services.chart.test_chart_lines import WaveCandles


@pytest.fixture
def candles() -> FakeCandles:
    return FakeCandles()


@pytest.fixture
def client(candles: FakeCandles) -> Iterator[TestClient]:
    app = create_app()
    app.state.symbol_search = SymbolSearch([FakeSource([stock("005930.KS", "삼성전자")])])
    app.state.chart_service = ChartService(
        candles, app.state.symbol_search, TtlCache[str, DailyCandles](ttl_seconds=60)
    )
    with TestClient(app) as client:
        yield client


def test_chart(client: TestClient, candles: FakeCandles) -> None:
    candles.missing = [date(2026, 12, 11)]
    response = client.get(
        "/api/symbols/005930.ks/chart", params={"from": "2026-01-02", "to": "2026-12-14"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "symbol": {"code": "005930.KS", "name": "삼성전자", "market": "KOSPI", "kind": "stock"},
        "interval": "1d",
        "adjusted": True,
        "source": "fake",
        "candles": [{"t": "2026-12-14", "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 10.0}],
        "missing": ["2026-12-11"],
        "turnover": None,
        "dividends": [],
        "year_range": None,
        "indicators": {
            "ma": {},
            "ema": {},
            "bb": None,
            "volume_ma": {},
            "rsi": None,
            "macd": None,
            "stoch": None,
            "ichimoku": None,
            "atr": None,
        },
        "lines": [],
    }
    assert candles.calls == [("005930.KS", date(2026, 1, 2), date(2026, 12, 14))]
    assert CANDLE.t.isoformat() == "2026-12-14"


def test_interval(client: TestClient) -> None:
    def interval(**params: str) -> object:
        body = client.get("/api/symbols/005930.KS/chart", params=params).json()
        return body.get("interval")

    assert interval() == "1d"
    assert interval(interval="1w") == "1w"
    assert interval(interval="1mo") == "1mo"
    assert interval(interval="1y") == "1y"
    assert client.get("/api/symbols/A/chart", params={"interval": "1m"}).status_code == 422


def test_default_range_is_one_year_to_today(client: TestClient, candles: FakeCandles) -> None:
    client.get("/api/symbols/CL=F/chart")

    _, start, end = candles.calls[0]
    assert end == date.today()
    assert end - start == timedelta(days=365)


def test_full_history(client: TestClient, candles: FakeCandles) -> None:
    params = {"from": "1970-01-01", "to": "2026-12-14"}
    assert client.get("/api/symbols/AAPL/chart", params=params).status_code == 200
    assert candles.calls[0][1] == date(1900, 1, 1)


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/symbols/AAPL/chart", {"from": "2026-12-15", "to": "2026-12-01"}),  # 거꾸로
        ("/api/symbols/AAPL/chart", {"from": "1969-12-31", "to": "2026-12-01"}),
        ("/api/symbols/AAPL/chart", {"from": "not-a-date"}),
        ("/api/symbols/AA!PL/chart", {}),  # 코드에 허용하지 않는 문자
        ("/api/symbols/" + "A" * 21 + "/chart", {}),
    ],
)
def test_rejects_invalid_params(client: TestClient, path: str, params: dict[str, str]) -> None:
    """형식이 틀린 입력은 422. 404 는 형식은 맞는데 제공처에 없는 코드다"""
    assert client.get(path, params=params).status_code == 422


def test_disallowed_code_is_422(client: TestClient) -> None:
    assert client.get("/api/symbols/A B/chart").status_code == 422


@pytest.mark.parametrize(
    ("error", "status"),
    [(CandlesNotFoundError("X"), 404), (ProviderError("yfinance: timeout"), 502)],
)
def test_provider_errors(
    client: TestClient, candles: FakeCandles, error: Exception, status: int
) -> None:
    candles.error = error

    response = client.get("/api/symbols/ZZZZ/chart")

    assert response.status_code == status
    assert "yfinance" not in response.text  # 제공처 내부 메시지를 그대로 내보내지 않는다


def test_chart_with_indicators(client: TestClient, candles: FakeCandles) -> None:
    response = client.get(
        "/api/symbols/AAPL/chart",
        params={
            "from": "2026-12-01",
            "to": "2026-12-14",
            "ma": "20,5",
            "bb": "20,2",
            "rsi": 14,
            "macd": "12,26,9",
            "volume_ma": 20,
            "stoch": "14,3,2",
            "ichimoku": "2,3,4",
            "atr": 14,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body["indicators"]["ma"]) == {"5", "20"}
    assert body["indicators"]["bb"]["period"] == 20
    assert body["indicators"]["macd"]["slow"] == 26
    # 봉이 하나뿐이라 값은 null 이고, 배열 길이는 캔들과 같다
    assert body["indicators"]["stoch"] == {
        "period": 14,
        "smooth": 3,
        "signal": 2,
        "k": [None],
        "d": [None],
    }
    assert body["indicators"]["atr"] == {"period": 14, "values": [None]}
    assert body["indicators"]["ichimoku"] == {
        "periods": [2, 3, 4],
        "displacement": 2,
        **{name: [None] for name in ("conversion", "base", "span_a", "span_b")},
        "ahead_a": [None, None],
        "ahead_b": [None, None],
    }
    _, start, _ = candles.calls[0]
    assert start < date(2026, 12, 1) - timedelta(days=250)  # 워밍업 봉을 더 받는다


@pytest.mark.parametrize(
    "params",
    [
        {"ma": "1"},
        {"ma": "251"},
        {"ma": "5,10,20,30,40,50,60"},
        {"ma": "a,b"},
        {"bb": "20"},
        {"bb": "20,9"},
        {"rsi": 1},
        {"rsi": 101},
        {"atr": 1},
        {"atr": 101},
        {"ema": "20,101"},
        {"macd": "12,101,9"},
        {"macd": "26,12,9"},
        {"macd": "12,26"},
        {"volume_ma": 999},
        {"stoch": "14,3"},
        {"stoch": "1,3,3"},
        {"stoch": "251,3,3"},
        {"stoch": "14,3,x"},
        {"ichimoku": "9,26"},
        {"ichimoku": "26,9,52"},
        {"ichimoku": "9,52,52"},
        {"ichimoku": "9,26,251"},
    ],
)
def test_rejects_invalid_indicator_params(client: TestClient, params: dict[str, str | int]) -> None:
    assert client.get("/api/symbols/AAPL/chart", params=params).status_code == 422


@pytest.fixture
def wave_client() -> Iterator[TestClient]:
    app = create_app()
    app.state.symbol_search = SymbolSearch([FakeSource([stock("005930.KS", "삼성전자")])])
    app.state.chart_service = ChartService(
        WaveCandles(), app.state.symbol_search, TtlCache[str, DailyCandles](ttl_seconds=60)
    )
    with TestClient(app) as client:
        yield client


def test_chart_with_support_resistance(wave_client: TestClient) -> None:
    response = wave_client.get(
        "/api/symbols/005930.KS/chart",
        params={"from": "2026-06-01", "to": "2026-12-14", "sr": "true", "sr_params": "tol:0.4"},
    )

    assert response.status_code == 200
    lines = response.json()["lines"]
    assert lines
    first = lines[0]
    assert set(first) == {
        "price",
        "kind",
        "touches",
        "first_touch",
        "last_touch",
        "valid_from",
        "as_of",
        "close",
        "formula",
        "buy",
        "entry",
        "loss_rate",
        "gain_rate",
        "quantity_per_loss",
        "swing",
        "pivot",
        "profile",
    }
    extras = ("buy", "entry", "loss_rate", "gain_rate", "quantity_per_loss", "swing", "pivot")
    assert [first[k] for k in (*extras, "profile")] == [None] * 8
    assert first["formula"]["name"] == "support_resistance"
    assert first["formula"]["params"]["tol"] == 0.4


@pytest.mark.parametrize(
    "params",
    [
        {"sr": "true", "sr_params": "tol:99"},  # 범위 밖
        {"sr": "true", "sr_params": "nope:1"},  # 모르는 이름
        {"sr": "true", "sr_params": "left"},  # 형식
        {"sr": "true", "sr_params": "tol:0.4,tol:1.9"},  # 중복 이름
        {"sr_params": "tol:0.4"},  # sr 없이 파라미터만
        {"sr": "true", "buy_params": "steps:2"},  # buy 없이 파라미터만
        {"buy": "true", "buy_params": "steps:9"},  # 범위 밖
        {"buy": "true", "buy_params": "max_lines:3"},  # 다른 계산식의 이름
        {"sr": "true", "sr_params": "a" * 201},  # 길이 상한
        {"fib": "true", "fib_params": "lookback:501"},  # 범위 밖
        {"fib_params": "lookback:60"},  # fib 없이 파라미터만
        {"vp": "true", "vp_params": "lookback:19"},  # 범위 밖
        {"vp_params": "lookback:60"},  # vp 없이 파라미터만
        {"pullback": "true", "pullback_params": "slow:241"},  # 범위 밖
        {"breakout": "true", "breakout_params": "lookback:251"},  # 범위 밖
        {"oversold": "true", "oversold_params": "level:41"},  # 범위 밖
        {"pullback_params": "fast:10"},  # pullback 없이 파라미터만
    ],
)
def test_rejects_invalid_line_params(wave_client: TestClient, params: dict[str, str]) -> None:
    assert wave_client.get("/api/symbols/005930.KS/chart", params=params).status_code == 422


def test_chart_with_split_buy_after_support_resistance(wave_client: TestClient) -> None:
    query = {
        "from": "2026-06-01",
        "to": "2026-12-14",
        "buy": "true",
        "buy_params": "steps:2,ramp:1",
    }
    only_buy = wave_client.get("/api/symbols/005930.KS/chart", params=query).json()["lines"]
    assert [x["kind"] for x in only_buy] == ["buy", "buy", "stop"]
    first, second, stop = only_buy
    assert (first["buy"]["step"], first["buy"]["average_price"]) == (1, first["price"])
    assert [x["buy"]["weight"] for x in (first, second)] == [0.333333, 0.666667]
    assert second["price"] < second["buy"]["average_price"] < first["price"]
    assert stop["buy"] is stop["touches"] is stop["first_touch"] is None
    assert 0 < stop["loss_rate"] < 1
    lost = [x["quantity_per_loss"] * (x["price"] - stop["price"]) for x in (first, second)]
    assert sum(lost) == pytest.approx(1, abs=1e-4)
    assert stop["quantity_per_loss"] is None
    assert stop["valid_from"] == stop["as_of"]
    assert stop["formula"]["name"] == "split_buy"

    both = wave_client.get("/api/symbols/005930.KS/chart", params={**query, "sr": "true"}).json()
    names = [x["formula"]["name"] for x in both["lines"]]
    assert names == sorted(names, reverse=True)  # support_resistance 다음 split_buy
    assert set(names) == {"support_resistance", "split_buy"}
    assert both["lines"][-3:] == only_buy


def test_chart_with_fibonacci_after_others(wave_client: TestClient) -> None:
    query = {"from": "2026-06-01", "to": "2026-12-14", "fib": "true", "fib_params": "lookback:60"}
    only = wave_client.get("/api/symbols/005930.KS/chart", params=query).json()["lines"]
    assert [x["swing"]["ratio"] for x in only] == [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]
    first, last = only[0], only[-1]
    assert (first["kind"], first["touches"], first["buy"]) == ("fibonacci", None, None)
    assert first["price"] == first["swing"]["end_price"]
    assert last["price"] == first["swing"]["start_price"]
    assert first["valid_from"] == first["swing"]["end_date"]
    assert first["formula"] == {"name": "fibonacci", "version": 1, "params": {"lookback": 60}}

    both = wave_client.get("/api/symbols/005930.KS/chart", params={**query, "buy": "true"}).json()
    assert [x["formula"]["name"] for x in both["lines"][:-7]] == ["split_buy"] * 4
    assert both["lines"][-7:] == only


def test_chart_with_pivot_points(wave_client: TestClient) -> None:
    query = {"from": "2026-12-01", "to": "2026-12-14", "pivot_week": "true", "pivot_month": "true"}
    lines = wave_client.get("/api/symbols/005930.KS/chart", params=query).json()["lines"]
    levels = ["R2", "R1", "P", "S1", "S2"]
    assert [(x["formula"]["name"], x["pivot"]["level"]) for x in lines] == [
        (name, level) for name in ("pivot_week", "pivot_month") for level in levels
    ]
    first = lines[0]
    assert (first["kind"], first["touches"], first["swing"]) == ("pivot_point", None, None)
    assert first["formula"] == {"name": "pivot_week", "version": 1, "params": {}}
    assert set(first["pivot"]) == {
        "level",
        "start_date",
        "end_date",
        "bars",
        "high",
        "low",
        "close",
    }


def test_chart_with_volume_profile(wave_client: TestClient) -> None:
    query = {"from": "2026-12-01", "to": "2026-12-14", "vp": "true", "vp_params": "lookback:60"}
    lines, cached = (
        wave_client.get("/api/symbols/005930.KS/chart", params=query).json()["lines"]
        for _ in range(2)
    )
    assert lines == cached
    assert [x["profile"]["level"] for x in lines] == ["VAH", "POC", "VAL"]
    first = lines[0]
    assert (first["kind"], first["touches"], first["pivot"]) == ("volume_profile", None, None)
    assert first["formula"] == {"name": "volume_profile", "version": 1, "params": {"lookback": 60}}
    levels = {x["profile"].pop("level"): x["price"] for x in lines}
    profile = first["profile"]
    assert all(x["profile"] == profile for x in lines)  # 단계 말고는 같은 값이다
    assert set(profile) == {"start_date", "value_area_share", "low", "high", "shares"}
    # 90~110 을 오가는 시계열의 저가 89, 고가 111. 낮은 가격부터 50칸
    assert (profile["low"], profile["high"]) == (89, 111)
    assert len(profile["shares"]) == 50
    assert sum(profile["shares"]) == pytest.approx(1, abs=5e-5)
    longest = profile["shares"].index(max(profile["shares"]))
    assert levels["POC"] == pytest.approx(89 + (longest + 0.5) * 22 / 50)


def test_chart_with_pullback(wave_client: TestClient) -> None:
    # 20봉 주기로 90~110 을 오가는 시계열이라, 짧은 이동평균이면 오르는 구간에서 상승 추세가 된다
    query = {
        "from": "2026-12-01",
        "to": "2026-12-14",
        "pullback": "true",
        "pullback_params": "fast:5,slow:20,slope:1",
    }
    found = []
    for day in range(1, 15):
        params = query | {"to": f"2026-12-{day:02}"}
        found += wave_client.get("/api/symbols/005930.KS/chart", params=params).json()["lines"]
    buy, stop, target = found[:3]
    assert [x["kind"] for x in (buy, stop, target)] == ["buy", "stop", "target"]
    assert buy["entry"]["basis"] == "ma"
    assert buy["entry"]["period"] in (5, 20)
    assert buy["buy"] is buy["touches"] is stop["entry"] is None
    assert stop["loss_rate"] == pytest.approx(1 - stop["price"] / buy["price"], abs=1e-5)
    assert target["gain_rate"] == pytest.approx(target["price"] / buy["price"] - 1, abs=1e-5)
    assert target["gain_rate"] == pytest.approx(2 * stop["loss_rate"], abs=1e-5)
    assert buy["valid_from"] == buy["as_of"]
    assert buy["formula"]["name"] == "pullback"


def test_chart_with_breakout(wave_client: TestClient) -> None:
    query = {
        "from": "2026-12-01",
        "to": "2026-12-14",
        "breakout": "true",
        "breakout_params": "lookback:10",
    }
    body = wave_client.get("/api/symbols/005930.KS/chart", params=query).json()
    buy, stop, target = body["lines"]
    assert [x["kind"] for x in (buy, stop, target)] == ["buy", "stop", "target"]
    assert buy["entry"] == {"basis": "high", "period": 10}
    assert buy["price"] == pytest.approx(max(c["h"] for c in body["candles"][-10:]), abs=1e-6)
    assert stop["price"] < buy["price"] < target["price"]
    assert buy["formula"]["name"] == "breakout"


def test_chart_with_oversold(wave_client: TestClient) -> None:
    # 20봉 주기로 90~110 을 오가는 시계열이라, 짧은 RSI 는 내리는 구간에서 과매도가 된다
    query = {"from": "2026-11-01", "oversold": "true", "oversold_params": "period:5,level:30"}
    found = []
    for day in range(1, 15):
        params = query | {"to": f"2026-12-{day:02}"}
        found += wave_client.get("/api/symbols/005930.KS/chart", params=params).json()["lines"]
    buy, stop, target = found[:3]
    assert [x["kind"] for x in (buy, stop, target)] == ["buy", "stop", "target"]
    assert buy["entry"] == {"basis": "rsi", "period": 5}
    assert stop["price"] < buy["price"] < target["price"]
    assert (buy["formula"]["name"], buy["formula"]["params"]["level"]) == ("oversold", 30)


def test_list_formulas(client: TestClient) -> None:
    response = client.get("/api/formulas")

    assert response.status_code == 200
    formula, split_buy, fibonacci, *pivots, profile, pullback, breakout, oversold = response.json()
    assert (pullback["name"], pullback["title"]) == ("pullback", "눌림목 매수")
    assert (breakout["name"], breakout["title"]) == ("breakout", "돌파 매수")
    assert (oversold["name"], oversold["title"]) == ("oversold", "과매도 반등 매수")
    assert (profile["name"], profile["title"]) == ("volume_profile", "매물대")
    assert [(p["name"], p["title"], p["params"]) for p in pivots] == [
        ("pivot_week", "피벗 포인트(주)", []),
        ("pivot_month", "피벗 포인트(월)", []),
    ]
    assert (fibonacci["name"], fibonacci["title"]) == ("fibonacci", "피보나치 되돌림")
    assert (split_buy["name"], split_buy["title"]) == ("split_buy", "분할매수 가격")
    assert (formula["name"], formula["version"], formula["title"]) == (
        "support_resistance",
        1,
        "지지선·저항선",
    )
    left = next(p for p in formula["params"] if p["name"] == "left")
    assert left == {
        "name": "left",
        "default": 5.0,
        "min": 2.0,
        "max": 20.0,
        "integer": True,
        "description": "피벗 왼쪽 창(봉)",
    }


@pytest.mark.parametrize(
    "params", [{"to": "0003-01-05", "buy": "true"}, {"from": "0001-01-01", "to": "0001-01-05"}]
)
def test_too_early_dates_are_422(
    client: TestClient, candles: FakeCandles, params: dict[str, str]
) -> None:
    assert client.get("/api/symbols/AAPL/chart", params=params).status_code == 422
    assert candles.calls == []
