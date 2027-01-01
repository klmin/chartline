from collections.abc import Sequence
from datetime import date, datetime
from typing import Protocol

from app.market.schemas import (
    DailyCandles,
    Filing,
    MinuteBar,
    NewsItem,
    NextEvents,
    PolicyRate,
    PressRelease,
    Quote,
    ReportKind,
    Statement,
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


class DailyClosesSource(Protocol):
    """여러 종목의 2년 일별 종가(ADR 0039). 분할만 반영하고 배당은 반영하지 않는다. 날짜는 거래소 현지 날짜다.
    받지 못한 종목과 날은 빠진다. 제공처 장애면 ProviderError. 한 번에 max_codes 개까지 받는다."""

    name: str
    max_codes: int

    async def daily_closes(self, codes: Sequence[str]) -> dict[str, dict[date, float]]: ...


class ConstituentSource(Protocol):
    """지수에 든 종목의 시세 코드(ADR 0039). 받지 못했거나 목록이 온전하지 않으면 ProviderError."""

    name: str

    async def codes(self) -> list[str]: ...


class MinuteSource(Protocol):
    """최근 분봉(ADR 0055). 없는 종목이면 CandlesNotFoundError, 그동안 거래가 없으면 빈 목록, 장애면 ProviderError."""

    name: str

    async def bars(self, code: str, period: str, minutes: int) -> list[MinuteBar]: ...


class EarningsSource(Protocol):
    """실적 발표일(ADR 0032). 날짜는 거래소 현지 날짜다. 발표일이 없는 종목이면 빈 결과, 제공처 장애면 ProviderError."""

    name: str

    async def days(self, code: str) -> list[date]:
        """오름차순. 앞으로의 날짜도 들어 있다"""
        ...

    async def next_events(self, code: str) -> NextEvents: ...


class FilingSource(Protocol):
    """국내 회사의 공시(ADR 0050). since 부터 최근 것 먼저 limit 개까지. 공시하는 회사가 아니면 빈 목록, 장애면 ProviderError."""

    name: str

    async def filings(self, stock_code: str, since: date, limit: int) -> list[Filing]: ...


class StatementSource(Protocol):
    """국내 회사의 정기보고서 재무제표(ADR 0054). 장애면 ProviderError."""

    name: str

    async def reporter(self, stock_code: str) -> str | None:
        """보고서를 내는 회사의 번호. 우선주도 보통주와 같다. 한 해 단위의 보고서를 내지 않으면(ETF, 리츠) None"""

    async def statement(self, company: str, year: int, kind: ReportKind) -> Statement | None:
        """그 보고서가 없으면 None"""


class NewsSource(Protocol):
    """뉴스 검색(ADR 0050). 제공처가 준 차례 그대로 준다. 장애면 ProviderError."""

    name: str

    async def search(self, query: str, limit: int) -> list[NewsItem]: ...


class YieldSource(Protocol):
    """국채 만기별 금리(ADR 0028). 가장 최근 거래일과 그 앞 거래일을 최근 순으로 준다. 장애면 ProviderError."""

    name: str

    async def latest(self) -> tuple[YieldCurve, YieldCurve]: ...


class PolicyRateSource(Protocol):
    """미국 기준금리의 가장 최근 값(ADR 0040). 장애면 ProviderError."""

    name: str

    async def latest(self) -> PolicyRate: ...


class PolicyRateHistorySource(Protocol):
    """미국 기준금리의 그날부터 지금까지(ADR 0043). 날짜 오름차순이고 비어 있지 않다. 장애면 ProviderError."""

    name: str

    async def since(self, day: date) -> list[PolicyRate]: ...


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


class SeriesSource(Protocol):
    """경제 지표의 값(ADR 0043). 시리즈 코드 → 기준 기간의 첫날 → 제공처가 준 값. 값이 없는 기간은 빠진다.
    하나라도 받지 못한 코드가 있거나 장애면 ProviderError."""

    name: str

    async def series(
        self, codes: Sequence[str], first_year: int, last_year: int
    ) -> dict[str, dict[date, float]]: ...
