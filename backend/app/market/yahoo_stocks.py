"""야후의 종목 고르기(screener)와 현재값(quote)으로 받는 미국 주식의 순위 재료와 회사 값(ADR 0042).

두 주소 모두 인증값(crumb)이 필요하다. 회사 정보 주소(quoteSummary)는 401 로 막는다."""

import asyncio
import re
from collections.abc import Callable
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from app.market.http import DEFAULT_RETRY, RetryPolicy
from app.market.schemas import Stock
from app.market.threaded import ThreadedCaller
from app.market.yahoo_quotes import _number
from app.market.yahoo_session import (
    YahooResponseError,
    get_authorized,
    post_authorized,
    read_json,
    retryable,
)

SCREEN_URL = "https://query1.finance.yahoo.com/v1/finance/screener"
QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
SIZE = 250  # 251 부터 400 으로 거절한다
EXCHANGES = ("NMS", "NGM", "NCM", "NYQ", "ASE")  # 나스닥 세 시장, 뉴욕, 아메리칸
MIN_PRICE = 1
# 거래대금으로는 정렬할 수 없어 가격대마다 거래량 상위를 받아 합친다. 거래량만으로 고르면 비싼 종목이 빠진다
PRICE_BANDS = (MIN_PRICE, 20, 100, 400, None)
MIN_PBR = 0.01  # BRK-B 처럼 다른 종류주의 순자산으로 나눈 값은 0.001 로 온다

Query = dict[str, Any]
Screen = Callable[[Query, float], Any]  # 요청 본문, 시한
Fetch = Callable[[str, float], Any]  # 종목, 시한


def screen(body: Query, timeout: float) -> Any:
    params = {"formatted": "false", "lang": "en-US", "region": "US"}
    return read_json(post_authorized(SCREEN_URL, params, body, timeout))


def fetch_quote(code: str, timeout: float) -> Any:
    return read_json(get_authorized(QUOTE_URL, {"symbols": code}, timeout))


def query(sort: str, low: float, high: float | None = None) -> Query:
    """low 이상 high 미만인 가격의 미국 주식을 sort 가 큰 순서로"""

    def where(operator: str, *operands: Any) -> Query:
        return {"operator": operator, "operands": list(operands)}

    conditions = [
        where("EQ", "region", "us"),
        where("OR", *(where("EQ", "exchange", exchange) for exchange in EXCHANGES)),
        where("GTE", "intradayprice", low),
    ]
    if high is not None:
        conditions.append(where("LT", "intradayprice", high))
    return {
        "offset": 0,
        "size": SIZE,
        "sortField": sort,
        "sortType": "DESC",
        "quoteType": "EQUITY",
        "query": where("AND", *conditions),
    }


def _positive(value: Any) -> float | None:
    number = _number(value)
    return number if number is not None and number > 0 else None


def to_stock(row: Any) -> Stock | None:
    """주식이 아니거나(ETF 가 섞여 온다) 달러가 아니거나 현재값·시각이 없으면 None"""
    if (
        not isinstance(row, dict)
        or row.get("quoteType") != "EQUITY"
        or row.get("currency") != "USD"
    ):
        return None
    code, price = row.get("symbol"), _positive(row.get("regularMarketPrice"))
    time = _number(row.get("regularMarketTime"))
    if not isinstance(code, str) or price is None or time is None:
        return None
    volume = _positive(row.get("regularMarketVolume")) or 0
    high = _positive(row.get("regularMarketDayHigh")) or price
    low = _positive(row.get("regularMarketDayLow")) or price
    percent = _number(row.get("regularMarketChangePercent"))
    # 순자산을 다른 통화로 적는 회사(TSMC 등)는 주가와 단위가 달라 PBR 이 틀리다
    pbr = _positive(row.get("priceToBook")) if row.get("financialCurrency") == "USD" else None
    company = row.get("longName") or row.get("shortName")
    return Stock(
        code=code,
        name=short_name(company) if company else code,
        company=company,
        price=price,
        change_rate=None if percent is None else percent / 100,
        volume=volume,
        turnover=(high + low + price) / 3 * volume,  # 차트의 거래대금 막대와 같은 어림
        market_cap=_positive(row.get("marketCap")),
        shares=_positive(row.get("sharesOutstanding")),
        per=_positive(row.get("trailingPE")),
        pbr=pbr if pbr is not None and pbr >= MIN_PBR else None,
        at=datetime.fromtimestamp(time, UTC),
    )


_CLASS = re.compile(r",? (Class [A-Z] )?(Common|Ordinary) (Stock|Shares?)$", re.IGNORECASE)
_LEGAL = re.compile(
    r"(?<!&)(?<!^News),? (Inc|Incorporated|Corp|Corporation|Co|Limited|Ltd|plc|PBC|N\.V|S\.A)\.?$",
    re.IGNORECASE,
)


def short_name(company: str) -> str:
    """화면에 적을 이름. 뜻을 더하지 않고 자리만 차지하는 법인 표기와 주식 종류를 뗀다.
    "& Co." 와 News Corporation 은 떼면 이름이 깨져 둔다"""
    return _LEGAL.sub("", _CLASS.sub("", company)) or company


def _rows(body: Any, *path: str | int) -> list[Any]:
    try:
        for key in path:
            body = body[key]
    except (LookupError, TypeError) as error:
        raise YahooResponseError("응답 모양이 다르다") from error
    if not isinstance(body, list):
        raise YahooResponseError("응답 모양이 다르다")
    return body


def to_stocks(body: Any) -> list[Stock]:
    """갓 나온 ETF 는 주식이라고 오기도 하고 시험용 코드(PTEST)도 섞여 있다. 둘 다 시총이 없어 그것으로 거른다"""
    rows = _rows(body, "finance", "result", 0, "quotes")
    stocks = [stock for row in rows if (stock := to_stock(row)) and stock.market_cap]
    if not stocks:  # 늘 있어야 하는 목록이다. 빈 순위로 마지막 값을 덮지 않는다
        raise YahooResponseError("읽을 수 있는 종목이 없다")
    return stocks


class YahooStocks:
    name = "Yahoo Finance"

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_concurrency: int = 2,
        retry: RetryPolicy = DEFAULT_RETRY,
        screen: Screen = screen,
        quote: Fetch = fetch_quote,
    ) -> None:
        self._timeout = timeout_seconds

        def caller(name: str) -> ThreadedCaller:
            return ThreadedCaller(
                name=name,
                timeout_seconds=timeout_seconds * 2,  # 풀이 차서 기다리는 시간까지
                max_concurrency=max_concurrency,
                retry=retry,
                retryable=retryable,
            )

        # 종목을 많이 물어도 순위가 밀리지 않게 나눈다
        self._screens, self._quotes = caller("yahoo-screens"), caller("yahoo-stocks")
        self._screen = screen
        self._quote = quote

    async def largest(self) -> list[Stock]:
        return await self._top("intradaymarketcap", MIN_PRICE)

    async def busiest(self) -> list[Stock]:
        """가격대가 하나라도 실패하면 순위에 구멍이 나므로 모두 실패로 본다"""
        bands = await asyncio.gather(
            *(self._top("dayvolume", low, high) for low, high in pairwise(PRICE_BANDS) if low)
        )
        return list({stock.code: stock for band in bands for stock in band}.values())

    async def stock(self, code: str) -> Stock | None:
        def load() -> Stock | None:
            rows = _rows(self._quote(code, self._timeout), "quoteResponse", "result")
            return next((s for row in rows if (s := to_stock(row)) and s.code == code), None)

        return await self._quotes.run(load)

    async def _top(self, sort: str, low: float, high: float | None = None) -> list[Stock]:
        return await self._screens.run(
            lambda: to_stocks(self._screen(query(sort, low, high), self._timeout))
        )

    def close(self) -> None:
        self._screens.close()
        self._quotes.close()
