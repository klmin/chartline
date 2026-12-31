from collections.abc import Sequence
from datetime import date, datetime
from typing import Protocol

from app.market.schemas import (
    DailyCandles,
    EarningsDates,
    PolicyRate,
    PressRelease,
    Quote,
    Stock,
    Symbol,
    YieldCurve,
)


class SymbolSource(Protocol):
    """종목 검색 소스 하나(국내 종목 마스터, 해외 검색, 고정 목록). 실패하면 예외 대신 빈 목록을 돌려준다(ADR 0007)."""

    async def search(self, query: str, limit: int) -> list[Symbol]: ...


class CandlesNotFoundError(Exception):
    """종목이 없거나 그 기간에 시세가 없다(API 404)."""


class CandleSource(Protocol):
    """일봉 시세 제공처(ADR 0003). start·end 는 거래소 현지 날짜, 둘 다 포함. 수정주가로, 날짜 오름차순으로 돌려준다.

    종목이 없으면 CandlesNotFoundError, 그 기간에 봉이 없으면 빈 결과, 제공처 장애면 ProviderError."""

    name: str

    async def daily(self, code: str, start: date, end: date) -> DailyCandles: ...


class QuoteSource(Protocol):
    """여러 종목의 현재값·등락률(ADR 0012). 받지 못한 종목은 결과에서 빠진다. 제공처 장애면 ProviderError.
    한 번에 max_codes 개까지 받는다. 더 많으면 부르는 쪽이 나눈다."""

    name: str
    max_codes: int

    async def quotes(self, codes: Sequence[str]) -> dict[str, Quote]: ...


class TrendSource(Protocol):
    """여러 종목의 최근 한 달 종가. 작은 추세선에만 쓴다. 받지 못한 종목은 결과에서 빠진다. 제공처 장애면 ProviderError.
    한 번에 max_codes 개까지 받는다."""

    name: str
    max_codes: int

    async def month_closes(self, codes: Sequence[str]) -> dict[str, list[float]]: ...


class EarningsSource(Protocol):
    """실적 발표일(ADR 0032). 날짜는 거래소 현지 날짜다. 발표일이 없는 종목이면 빈 결과, 제공처 장애면 ProviderError."""

    name: str

    async def dates(self, code: str) -> EarningsDates: ...


class YieldSource(Protocol):
    """국채 만기별 금리(ADR 0028). 가장 최근 거래일과 그 앞 거래일을 최근 순으로 준다. 장애면 ProviderError."""

    name: str

    async def latest(self) -> tuple[YieldCurve, YieldCurve]: ...


class PolicyRateSource(Protocol):
    """미국 기준금리의 가장 최근 값(ADR 0040). 장애면 ProviderError."""

    name: str

    async def latest(self) -> PolicyRate: ...


class ReleaseDateSource(Protocol):
    """경제 지표 이름 → 발표 시각(ADR 0040). 지난 것도 있고 순서는 정해지지 않았다. 장애면 ProviderError."""

    name: str

    async def dates(self) -> dict[str, list[datetime]]: ...


class PressSource(Protocol):
    """중앙은행 보도자료(ADR 0040). 최근 순. 장애면 ProviderError."""

    name: str

    async def releases(self) -> list[PressRelease]: ...


class StockListSource(Protocol):
    """한 시장의 모든 주식을 한 번에 준다(ADR 0042). 장애면 ProviderError."""

    name: str

    async def all(self) -> list[Stock]: ...


class StockScreenSource(Protocol):
    """조건에 맞는 주식만 골라 준다(ADR 0042). 순서는 정해지지 않았다. 장애면 ProviderError."""

    name: str

    async def largest(self) -> list[Stock]:
        """시가총액 상위 100개 회사가 모두 든 목록"""
        ...

    async def busiest(self) -> list[Stock]:
        """거래량과 거래대금 상위 100개가 모두 든 목록"""
        ...

    async def stock(self, code: str) -> Stock | None:
        """없는 종목이면 None"""
        ...
