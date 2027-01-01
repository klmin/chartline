"""백테스트 조회(ADR 0013, 0024): 일봉 → 순수 함수(작업 스레드) → 날짜를 붙인 응답. 결과는 메모리에 캐시한다."""

import asyncio
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict

from app.analysis.backtest import (
    RULES_VERSION,
    BacktestResult,
    ExitReason,
    Performance,
    Rules,
    Trade,
    run_backtest,
)
from app.core.cache import TtlCache
from app.market.calendar import exchange_today
from app.market.schemas import Candle, Symbol
from app.services.chart.chart import (
    ChartService,
    lines_start,
    to_ohlcv,
)
from app.services.chart.schemas import FormulaRef, LineRequest

MAX_CONCURRENCY = 2  # 계산이 몰려도 다른 요청이 밀리지 않게 동시에 도는 수를 묶는다


class PerformanceOut(BaseModel):
    """비율(0.1 = 10%). max_drawdown 은 고점 대비 가장 크게 내린 폭(양수)"""

    total_return: float
    max_drawdown: float


class FillOut(BaseModel):
    t: date
    step: int
    price: float
    weight: float


class TradeOut(BaseModel):
    """묶음 하나. reason: take 익절, stop 손절, time 기간 만료, null 보유 중(end_date 의 종가로 평가)

    return_rate 는 준비한 돈 전체 대비 수익률(비용 포함)이라, 1차만 체결된 묶음은 가격 변동보다 작다"""

    fills: list[FillOut]
    end_date: date
    end_price: float
    reason: ExitReason | None
    return_rate: float
    bars_held: int


class AnyDayOut(BaseModel):
    """매수 규칙 없이 보유하지 않은 날마다 시가에 사고 같은 폭의 손절·목표에 팔았을 때(ADR 0024 5항)"""

    trade_count: int
    average_return: float | None


class BacktestSummary(BaseModel):
    """거래 수·승률·평균은 끝난 묶음만 센다. 해당하는 묶음이 없으면 null"""

    first_date: date
    last_date: date
    bars: int
    strategy: PerformanceOut
    hold: PerformanceOut
    trade_count: int
    win_rate: float | None
    average_return: float | None  # 거래당. any_day 와 견준다
    average_win: float | None
    average_loss: float | None
    average_bars_held: float | None
    exposure: float  # 보유한 봉의 비율
    ambiguous_bars: int  # 하루 안의 순서를 몰라 불리한 쪽으로 본 봉
    any_day: AnyDayOut | None  # 분할매수는 null


class RulesOut(BaseModel):
    version: int
    take: float | None  # 분할매수의 익절. 매매 방식은 목표선에 팔아 null
    max_hold: int
    cost: float


class Backtest(BaseModel):
    """summary 가 null 이면 그 기간에 계산할 봉이 없다"""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    symbol: Symbol
    source: str
    formula: FormulaRef
    rules: RulesOut
    missing: list[date]  # 기간 안에서 제공처가 값 없이 보낸 날(휴장일일 수도 있다)
    summary: BacktestSummary | None = None
    trades: list[TradeOut] = []
    open_trade: TradeOut | None = None


class BacktestService:
    def __init__(
        self,
        chart: ChartService,
        cache: TtlCache[str, BacktestResult],
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._chart = chart
        self._cache = cache
        self._now = now
        self._slots = asyncio.Semaphore(MAX_CONCURRENCY)

    async def run(
        self, code: str, start: date, end: date, request: LineRequest, rules: Rules
    ) -> Backtest:
        daily, symbol = await asyncio.gather(
            self._chart.candles(code, lines_start(start, request), end), self._chart.symbol(code)
        )
        today = exchange_today(code, self._now())
        settled = [c for c in daily.candles if c.t < today]  # 장중인 오늘 봉은 아직 바뀐다
        result = await self._result(code, settled, start, request, rules)
        out = Backtest(
            symbol=symbol,
            source=self._chart.source,
            formula=FormulaRef(
                name=request.formula.name, version=request.formula.version, params=request.params
            ),
            rules=RulesOut(version=RULES_VERSION, **asdict(rules)),
            missing=[day for day in daily.missing if start <= day < today],
        )
        if result is None:
            return out
        return out.model_copy(
            update={
                "summary": to_summary(result, settled),
                "trades": [to_trade(x, settled) for x in result.trades],
                "open_trade": result.open_trade and to_trade(result.open_trade, settled),
            }
        )

    async def _result(
        self,
        code: str,
        candles: Sequence[Candle],
        start: date,
        request: LineRequest,
        rules: Rules,
    ) -> BacktestResult | None:
        first = bisect_left(candles, start, key=lambda c: c.t)
        if first == len(candles):
            return None
        # 결과에는 봉 번호가 들어 있어 봉이 하나라도 다르면 쓸 수 없다 → 봉 내용 전체의 지문을 키에 넣는다.
        # 같은 봉이면 결과도 늘 같으므로 만료는 메모리를 비우는 용도일 뿐이다
        params = ",".join(f"{k}={v!r}" for k, v in sorted(request.params.items()))
        key = (
            f"backtest:{self._chart.source}:{code}:1d:adjusted:{request.formula.name}:"
            f"{request.formula.version}:{params}:{RULES_VERSION}:{rules}:{first}:"
            f"{hash(tuple(candles))}"
        )
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        async with self._slots:
            result = await asyncio.to_thread(
                run_backtest,
                to_ohlcv(list(candles)),
                request.formula,
                request.params,
                rules,
                first,
            )
        if result is not None:
            self._cache.set(key, result)
        return result


def to_trade(trade: Trade, candles: Sequence[Candle]) -> TradeOut:
    return TradeOut(
        fills=[
            FillOut(
                t=candles[f.bar].t,
                step=f.step,
                price=round(f.price, 6),
                weight=round(f.weight, 6),
            )
            for f in trade.fills
        ],
        end_date=candles[trade.end_bar].t,
        end_price=round(trade.end_price, 6),
        reason=trade.reason,
        return_rate=round(trade.return_rate, 6),
        bars_held=trade.bars_held,
    )


def to_summary(result: BacktestResult, candles: Sequence[Candle]) -> BacktestSummary:
    returns = [x.return_rate for x in result.trades]
    wins, losses = [r for r in returns if r > 0], [r for r in returns if r <= 0]
    return BacktestSummary(
        first_date=candles[result.first_bar].t,
        last_date=candles[result.last_bar].t,
        bars=result.bars,
        strategy=_performance(result.strategy),
        hold=_performance(result.hold),
        trade_count=len(returns),
        win_rate=_mean([float(r > 0) for r in returns]),
        average_return=_mean(returns),
        average_win=_mean(wins),
        average_loss=_mean(losses),
        average_bars_held=_mean([x.bars_held for x in result.trades]),
        exposure=round(result.bars_held / result.bars, 6),
        ambiguous_bars=result.ambiguous_bars,
        any_day=result.any_day
        and AnyDayOut(
            trade_count=result.any_day.trade_count,
            average_return=_round(result.any_day.average_return),
        ),
    )


def _performance(value: Performance) -> PerformanceOut:
    return PerformanceOut(
        total_return=round(value.total_return, 6), max_drawdown=round(value.max_drawdown, 6)
    )


def _mean(values: Sequence[float]) -> float | None:
    return _round(sum(values) / len(values)) if values else None


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)
