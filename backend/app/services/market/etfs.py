"""대표 ETF 의 오늘 등락과 최근 흐름(ADR 0039)."""

import asyncio
import contextlib
import logging
import math
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

from app.analysis.breadth import RSI_BARS
from app.analysis.indicators import to_nullable
from app.analysis.strength import strength
from app.market.calendar import exchange_today
from app.market.http import ProviderError
from app.market.port import CandlesNotFoundError, CandleSource
from app.services.chart.chart import to_calendar_days
from app.services.market.breadth import HOLIDAY_RETRY_SECONDS, last_weekday
from app.services.market.quotes import QuoteService

log = logging.getLogger(__name__)

SPY, KODEX_200 = "SPY", "069500.KS"
CONCURRENCY = 2
RETRY_SECONDS = 300.0  # 실패한 ETF 는 이만큼 다시 부르지 않는다

GroupKey = Literal[
    "index",
    "sector",
    "industry",
    "theme",
    "dividend",
    "bond",
    "commodity",
    "country",
    "domestic",
]


@dataclass(frozen=True)
class Group:
    """base 가 있으면 수익률에서 base 의 수익률을 뺀다. 주식과 다른 자산은 견주지 않고 수익률을 그대로 보인다"""

    base: str | None
    names: dict[str, str]


def _names(rows: str) -> dict[str, str]:
    return dict(row.strip().split(" ", 1) for row in rows.strip().splitlines())


# 한 줄이 ETF 하나다(코드 이름). 뜻이 같은 것이 둘이면 운용사로 구분한다. 이름과 추종 대상은 운용사 자료로 확인해 넣는다
GROUPS: dict[GroupKey, Group] = {
    "index": Group(
        None,
        _names("""
            SPY S&P 500
            RSP S&P 500 동일가중
            QQQ 나스닥 100
            DIA 다우존스 30
            MDY 중형주 (S&P 400)
            IWM 중소형주 (러셀 2000)
            VTI 미국 전체
        """),
    ),
    "sector": Group(
        SPY,
        _names("""
            XLK 기술
            XLC 커뮤니케이션
            XLY 경기소비재
            XLP 필수소비재
            XLE 에너지
            XLF 금융
            XLV 헬스케어
            XLI 산업재
            XLB 소재
            XLRE 부동산
            XLU 유틸리티
        """),
    ),
    "industry": Group(
        SPY,
        _names("""
            SOXX 반도체
            IGV 소프트웨어
            XBI 바이오
            PPH 제약
            IHI 의료기기
            KRE 지역은행
            KIE 보험
            XOP 석유·가스 개발
            OIH 석유 서비스
            XRT 소매
            XHB 주택건설
            IYT 운송
            JETS 항공사
        """),
    ),
    "theme": Group(
        SPY,
        _names("""
            AIQ AI
            MAGS 매그니피센트7
            SKYY 클라우드
            DTCR 데이터센터
            CIBR 사이버보안
            QTUM 양자컴퓨터
            BOTZ 로봇
            ESPO 게임
            BLOK 블록체인
            NASA 우주 (Tema)
            UFO 우주 (Procure)
            ARKX 우주·방산 (ARK)
            ITA 항공우주·방산 (iShares)
            SHLD 방산 기술 (Global X)
            PAVE 인프라
            GRID 전력망
            URA 원자력·우라늄
            LIT 2차전지
            TAN 태양광
            ICLN 청정에너지
        """),
    ),
    "dividend": Group(
        SPY,
        _names("""
            SCHD 고배당 (Schwab)
            VYM 고배당 (Vanguard)
            VIG 배당성장
            JEPI 월배당 커버드콜
        """),
    ),
    "bond": Group(
        None,
        _names("""
            AGG 미국 종합채권
            SGOV 초단기 국채 (0~3개월)
            SHY 단기 국채 (1~3년)
            IEF 중기 국채 (7~10년)
            TLT 장기 국채 (20년 이상)
            TIP 물가연동 국채
            LQD 우량 회사채
            HYG 하이일드 회사채
        """),
    ),
    "commodity": Group(
        None,
        _names("""
            GLD 금
            SLV 은
            PPLT 백금
            CPER 구리
            USO 원유 (WTI)
            UNG 천연가스
            DBA 농산물
            GDX 금광 회사
            COPX 구리광산 회사
        """),
    ),
    "country": Group(
        None,
        _names("""
            EWY 한국
            EWJ 일본
            FXI 중국 대형주
            KWEB 중국 인터넷
            EWT 대만
            INDA 인도
            VNM 베트남
            VGK 유럽
            EWG 독일
            EWZ 브라질
            EEM 신흥국 전체
        """),
    ),
    "domestic": Group(
        KODEX_200,
        _names("""
            091160.KS KODEX 반도체
            305720.KS KODEX 2차전지산업
            244580.KS KODEX 바이오
            091180.KS KODEX 자동차
            091170.KS KODEX 은행
            102970.KS KODEX 증권
            117700.KS KODEX 건설
            449450.KS PLUS K방산
            421320.KS PLUS 우주항공
            466920.KS SOL 조선TOP3플러스
        """),
    ),
}


class Etf(BaseModel):
    """비율은 0.01 = 1%. change_rate 말고는 as_of 까지의 수정주가(분할·배당 반영) 종가로 계산한다.
    아직 받지 못했거나 봉이 모자라면 null"""

    code: str
    name: str
    change_rate: float | None = Field(description="지금 값의 전 거래일 종가 대비")
    as_of: date | None = Field(description="묶음의 as_of 와 다르면 이 ETF 만 늦은 것이다")
    return_20: float | None = Field(description="20거래일 수익률. base 가 있으면 그 수익률을 뺀 것")
    return_60: float | None
    rsi: float | None = Field(description="RSI(14)")
    from_average: float | None = Field(description="50일 이동평균에서 떨어진 비율")


class EtfGroup(BaseModel):
    """매매 신호가 아닌 참고값이다. return_20 이 높은 순"""

    source: str
    base: str | None = Field(description="수익률을 견준 ETF")
    base_change_rate: float | None
    as_of: date | None = Field(description="가장 많은 ETF 의 as_of")
    quoted_at: datetime | None = Field(description="change_rate 가운데 가장 최근 시각")
    pending: bool = Field(description="뒤에서 일봉을 받는 중이다. 곧 다시 물으면 채워진다")
    items: list[Etf]


Closes = dict[date, float]


class EtfService:
    """요청은 일봉을 기다리지 않는다. 고른 묶음만, ETF 마다 거래일에 한 번 뒤에서 받는다"""

    def __init__(
        self,
        source: CandleSource,
        quotes: QuoteService,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._source = source
        self._quotes = quotes
        self._now = now
        self._clock = clock
        self._closes: dict[str, Closes] = {}  # 실패해도 앞서 받은 것을 둔다
        self._tried: dict[str, tuple[date, float]] = {}  # 받으려던 거래일, 다시 받아도 되는 때
        self._tasks: dict[str, asyncio.Task[None]] = {}
        # 제공처의 스레드 풀에서 기다리는 시간은 시한에 든다. 차례가 온 것만 넘긴다
        self._slots = asyncio.Semaphore(CONCURRENCY)

    async def group(self, key: GroupKey) -> EtfGroup:
        group = GROUPS[key]
        codes = list(dict.fromkeys([*group.names, *([group.base] if group.base else [])]))
        for code in codes:
            if code not in self._tasks and self._due(code):
                self._tasks[code] = asyncio.create_task(self._refresh(code), name=f"etf-{code}")
        changes = await self._changes(codes)
        rates = {code: rate for code, (rate, _) in changes.items()}
        items = [self._etf(c, name, group.base, rates.get(c)) for c, name in group.names.items()]
        items.sort(key=lambda i: -2.0 if i.return_20 is None else i.return_20, reverse=True)
        days = Counter(item.as_of for item in items if item.as_of)
        return EtfGroup(
            source=self._source.name,
            base=group.base,
            base_change_rate=rates.get(group.base) if group.base else None,
            as_of=max(days, key=lambda day: (days[day], day), default=None),
            quoted_at=max((at for _, at in changes.values()), default=None),
            pending=any(code in self._tasks for code in codes),
            items=items,
        )

    async def wait_idle(self) -> None:
        """진행 중인 받기가 끝날 때까지 기다린다(테스트용)"""
        await asyncio.gather(*self._tasks.values())

    async def aclose(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _changes(self, codes: list[str]) -> dict[str, tuple[float | None, datetime]]:
        try:
            quotes = await self._quotes.quotes(codes)
        except ProviderError:
            return {}
        return {
            item.code: (item.quote.change_rate, item.quote.at)
            for item in quotes.items
            if item.quote and isinstance(item.quote.at, datetime)
        }

    def _due(self, code: str) -> bool:
        target = last_weekday(exchange_today(code, self._now()))
        if max(self._closes.get(code, ()), default=date.min) >= target:
            return False
        tried = self._tried.get(code)
        return tried is None or tried[0] != target or self._clock() >= tried[1]

    async def _refresh(self, code: str) -> None:
        try:
            async with self._slots:
                today = exchange_today(code, self._now())
                try:
                    daily = await self._source.daily(
                        code, today - to_calendar_days(RSI_BARS), today
                    )
                    closes = {candle.t: candle.c for candle in daily.candles if candle.t < today}
                    if not closes:
                        raise ProviderError("확정된 봉이 없다")
                    self._closes[code] = closes
                    wait = HOLIDAY_RETRY_SECONDS  # 새 거래일이 없으면 휴장일이거나 제공처가 늦는 것이다
                except (
                    Exception
                ) as error:  # 뒤에서 도는 작업이라 여기서 남기지 않으면 아무도 모른다
                    known = isinstance(error, ProviderError | CandlesNotFoundError)
                    detail = error if known else type(error).__name__
                    log.warning("ETF %s 의 일봉을 받지 못했다: %s", code, detail)
                    wait = RETRY_SECONDS
                self._tried[code] = (last_weekday(today), self._clock() + wait)
        finally:
            self._tasks.pop(code, None)

    def _etf(self, code: str, name: str, base: str | None, change_rate: float | None) -> Etf:
        closes = self._closes.get(code, {})
        base_closes = self._closes.get(base, {}) if base else {}
        days = sorted(closes)
        if not days:
            return Etf(
                code=code,
                name=name,
                change_rate=change_rate,
                as_of=None,
                return_20=None,
                return_60=None,
                rsi=None,
                from_average=None,
            )
        own = strength(_prices(closes, days))
        returns = own.return_20, own.return_60
        if base:
            # 같은 날끼리 견준다. 기준 ETF 에 이 ETF 의 마지막 날이 없으면 이 두 칸만 비운다
            returns = math.nan, math.nan
            if days[-1] in base_closes:
                shared = [day for day in days if day in base_closes]
                relative = strength(_prices(closes, shared), _prices(base_closes, shared))
                returns = relative.return_20, relative.return_60
        return_20, return_60, rsi, from_average = to_nullable(
            np.array([*returns, own.rsi, own.from_average])
        )
        return Etf(
            code=code,
            name=name,
            change_rate=change_rate,
            as_of=days[-1],
            return_20=return_20,
            return_60=return_60,
            rsi=rsi,
            from_average=from_average,
        )


def _prices(closes: Closes, days: list[date]) -> np.ndarray:
    return np.array([closes[day] for day in days], dtype=np.float64)
