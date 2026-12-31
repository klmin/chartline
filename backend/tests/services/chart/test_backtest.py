"""백테스트 서비스(ADR 0013): 확정된 봉, 날짜, 캐시, 요약."""

import asyncio
import threading
from datetime import date

import pytest

from app.analysis.backtest import AnyDay, BacktestResult, Fill, Performance, Rules, Trade
from app.analysis.formulas import Formula
from app.analysis.formulas.breakout import BREAKOUT
from app.analysis.formulas.oversold import OVERSOLD
from app.analysis.formulas.pullback import PULLBACK
from app.analysis.formulas.split_buy import SPLIT_BUY
from app.core.cache import TtlCache
from app.market.schemas import DailyCandles
from app.services.chart.backtest import MAX_CONCURRENCY, BacktestService, to_summary
from app.services.chart.chart import lines_start
from app.services.chart.schemas import LineRequest
from tests.services.chart.test_chart import Clock, FakeCandles
from tests.services.chart.test_chart_lines import END, NOW, WaveCandles, service, wave

REQUEST = LineRequest(SPLIT_BUY, SPLIT_BUY.resolve())
START = date(2026, 6, 1)
CODE = "005930.KS"


def backtests(candles: FakeCandles, clock: Clock | None = None) -> BacktestService:
    clock = clock or Clock()
    return BacktestService(
        service(candles, clock),
        TtlCache[str, BacktestResult](ttl_seconds=3600, clock=clock),
        now=lambda: NOW,
    )


async def test_runs_on_settled_bars_with_warmup() -> None:
    candles = WaveCandles()
    out = await backtests(candles).run(CODE, START, END, REQUEST, Rules())

    assert candles.calls == [(CODE, lines_start(START, REQUEST), END)]
    assert (out.symbol.name, out.source) == ("삼성전자", "fake")
    assert out.formula.name == "split_buy"
    assert out.rules.model_dump() == {"version": 1, "take": 2, "max_hold": 60, "cost": 0.0015}
    assert out.summary
    # 12-15 는 장중이라 뺀다
    assert (out.summary.first_date, out.summary.last_date) == (START, date(2026, 12, 14))
    assert out.trades
    assert out.summary.trade_count == len(out.trades)
    dates = [d for t in out.trades for d in (t.fills[0].t, t.end_date)]
    assert dates == sorted(dates)
    assert dates[0] >= START
    assert dates[-1] < END


@pytest.mark.parametrize("formula", [PULLBACK, BREAKOUT, OVERSOLD])
async def test_trade_formula_uses_its_own_history_and_compares_with_any_day(
    formula: Formula,
) -> None:
    request = LineRequest(formula, formula.resolve())
    candles = WaveCandles()
    out = await backtests(candles).run(CODE, START, END, request, Rules(take=None))

    assert candles.calls == [(CODE, lines_start(START, request), END)]
    assert (out.formula.name, out.rules.take) == (formula.name, None)
    assert out.summary
    assert out.summary.first_date == START
    assert out.summary.any_day
    assert out.summary.any_day.trade_count > 0


def test_any_day_without_finished_trades_is_null() -> None:
    flat = Performance(0, 0)
    result = BacktestResult(flat, flat, [], None, 1, 1, 1, 0, 0, AnyDay(0, None))
    any_day = to_summary(result, [wave(date(2026, 12, d), d) for d in (1, 2)]).any_day
    assert any_day
    assert (any_day.trade_count, any_day.average_return) == (0, None)


async def test_missing_days_are_cut_to_range() -> None:
    class Missing(WaveCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            daily = await super().daily(code, start, end)
            days = [date(2026, 5, 29), date(2026, 6, 1), date(2026, 12, 15)]
            return daily.model_copy(update={"missing": days})

    out = await backtests(Missing()).run(CODE, START, END, REQUEST, Rules())
    assert out.missing == [date(2026, 6, 1)]


async def test_no_bars_in_range_has_no_summary() -> None:
    class Old(FakeCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            return DailyCandles(candles=[wave(date(2026, 5, 28), 0), wave(date(2026, 5, 29), 1)])

    out = await backtests(Old()).run(CODE, START, END, REQUEST, Rules())
    assert (out.summary, out.trades, out.open_trade) == (None, [], None)


async def test_result_is_cached_per_rules_params_and_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[Rules] = []

    def fake(
        ohlcv: object, formula: object, params: object, rules: Rules, start: int
    ) -> BacktestResult:
        calls.append(rules)
        flat = Performance(0, 0)
        return BacktestResult(flat, flat, [], None, start, start, 1, 0, 0)

    monkeypatch.setattr("app.services.chart.backtest.run_backtest", fake)
    svc = backtests(WaveCandles())
    other = LineRequest(SPLIT_BUY, SPLIT_BUY.resolve({"gap": 2}))
    for _ in range(2):
        await svc.run(CODE, START, END, REQUEST, Rules())
        await svc.run(CODE, START, END, REQUEST, Rules(cost=0))
        await svc.run(CODE, START, END, other, Rules())
        await svc.run(CODE, date(2026, 7, 1), END, REQUEST, Rules())
        await svc.run(CODE, START, END, LineRequest(BREAKOUT, BREAKOUT.resolve()), Rules())
    assert len(calls) == 5


@pytest.mark.parametrize("change", ["fill", "drop", "adjust"])
async def test_changed_bars_do_not_reuse_old_result(change: str) -> None:
    """마지막 봉 날짜가 같아도 중간 봉이 채워지거나 빠지거나 수정주가가 바뀌면 다시 계산한다"""

    class Revised(WaveCandles):
        revised = False

        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            bars = (await super().daily(code, start, end)).candles
            gap = date(2026, 5, 27)
            if change == "adjust" and self.revised:
                bars = [
                    c.model_copy(update={"o": c.o / 2, "h": c.h / 2, "l": c.l / 2, "c": c.c / 2})
                    for c in bars
                ]
            elif change != "adjust" and self.revised == (change == "drop"):
                bars = [c for c in bars if c.t != gap]
            return DailyCandles(candles=bars)

    clock, candles = Clock(), Revised()
    svc = backtests(candles, clock)
    before = await svc.run(CODE, START, END, REQUEST, Rules())
    candles.revised = True
    clock.now = 61  # 캔들 캐시만 만료된다
    after = await svc.run(CODE, START, END, REQUEST, Rules())
    fresh = await backtests(candles).run(CODE, START, END, REQUEST, Rules())

    assert after == fresh
    assert after.summary
    assert after.summary.first_date == START
    if change == "adjust":
        assert before.trades[0].end_price == pytest.approx(after.trades[0].end_price * 2)


async def test_start_is_part_of_the_key_when_bars_are_the_same() -> None:
    """상장한 지 짧은 종목은 시작일이 달라도 받는 봉이 같다"""

    class Listed(WaveCandles):
        async def daily(self, code: str, start: date, end: date) -> DailyCandles:
            return await super().daily(code, date(2026, 3, 2), end)

    svc = backtests(Listed())
    for start in (START, date(2026, 7, 1)):
        out = await svc.run(CODE, start, END, REQUEST, Rules())
        assert out.summary
        assert out.summary.first_date == start


async def test_calculation_runs_off_the_event_loop_with_a_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, full, lock = threading.Event(), threading.Event(), threading.Lock()
    running = peak = 0

    def slow(ohlcv: object, formula: object, params: object, rules: Rules, start: int) -> None:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
            if running == MAX_CONCURRENCY:
                full.set()
        gate.wait(5)
        with lock:
            running -= 1

    monkeypatch.setattr("app.services.chart.backtest.run_backtest", slow)
    svc = backtests(WaveCandles())
    tasks = [
        asyncio.create_task(svc.run(CODE, START, END, REQUEST, Rules(cost=i / 1000)))
        for i in range(MAX_CONCURRENCY + 2)
    ]
    assert await asyncio.to_thread(full.wait, 3)  # 이벤트 루프를 막으면 하나씩만 돈다
    await asyncio.sleep(0.05)
    gate.set()
    await asyncio.gather(*tasks)
    assert peak == MAX_CONCURRENCY


def test_summary_counts_only_finished_trades() -> None:
    def trade(rate: float, end: int) -> Trade:
        return Trade((Fill(1, 1, 98, 1),), end, 100, "take", rate)

    candles = [wave(date(2026, 12, d), d) for d in range(1, 12)]
    result = BacktestResult(
        strategy=Performance(0.1, 0.05),
        hold=Performance(0.2, 0.3),
        trades=[trade(0.04, 2), trade(0.02, 4), trade(-0.03, 6), trade(0.0, 8)],
        open_trade=trade(0.5, 10),
        first_bar=1,
        last_bar=10,
        bars=10,
        bars_held=6,
        ambiguous_bars=1,
    )
    s = to_summary(result, candles)

    assert (s.trade_count, s.win_rate, s.average_win, s.average_loss) == (4, 0.5, 0.03, -0.015)
    assert (s.average_return, s.any_day) == (0.0075, None)
    assert (s.average_bars_held, s.exposure, s.ambiguous_bars) == (5, 0.6, 1)
    assert (s.first_date, s.last_date) == (date(2026, 12, 2), date(2026, 12, 11))

    empty = to_summary(
        BacktestResult(result.strategy, result.hold, [], None, 1, 10, 10, 0, 0), candles
    )
    assert (empty.trade_count, empty.win_rate, empty.average_win, empty.average_loss) == (
        0,
        None,
        None,
        None,
    )
