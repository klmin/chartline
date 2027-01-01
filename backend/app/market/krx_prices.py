"""국내 주식의 하루 시세와 시가총액: 금융위원회 주식시세정보(공공데이터포털) API(ADR 0042).

영업일마다 한 번, 다음 영업일 오후 1시 뒤에 나온다. 종목 목록(krx_listing)과 같은 인증키를 쓰지만 활용신청은 따로 한다."""

import math
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from app.market.data_go_kr import SUFFIX, Item, latest_day, to_code
from app.market.http import ProviderError, ResilientHttp
from app.market.schemas import Stock

URL = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3"


def _number(value: Any) -> float | None:
    """값은 문자열로 온다: "-.52", "1234567" """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def to_stock(item: Item) -> Stock | None:
    """KOSPI·KOSDAQ 종목이 아니거나 종가·날짜를 읽을 수 없으면 None. 시총과 주식 수는 종류주마다 따로다"""
    price, rate = _number(item.get("clpr")), _number(item.get("fltRt"))
    if item.get("mrktCtg") not in SUFFIX or not item.get("srtnCd") or not price:
        return None
    try:
        day = datetime.strptime(str(item.get("basDt")), "%Y%m%d").date()
    except ValueError:
        return None
    return Stock(
        code=to_code(item),
        name=str(item.get("itmsNm") or item["srtnCd"]).strip(),
        price=price,
        change_rate=None if rate is None else rate / 100,
        volume=_number(item.get("trqu")) or 0,
        turnover=_number(item.get("trPrc")) or 0,
        market_cap=_number(item.get("mrktTotAmt")) or None,
        shares=_number(item.get("lstgStCnt")) or None,
        at=day,
    )


class KrxPrices:
    """한 번에 모든 종목이 와서 순위도 종목 하나도 같은 응답에서 고른다. 부르는 쪽이 캐시한다"""

    name = "금융위원회 주식시세정보"

    def __init__(
        self, http: ResilientHttp, service_key: str, *, today: Callable[[], date] = date.today
    ) -> None:
        self._http = http
        self._key = service_key
        self._today = today

    async def all(self) -> list[Stock]:
        try:
            items = await latest_day(self._http, URL, self._key, self._today)
        except ValueError as error:  # 메시지에 키나 본문은 없다
            raise ProviderError(f"{self.name}: {error}") from None
        stocks = [stock for item in items if (stock := to_stock(item))]
        if not stocks:
            raise ProviderError(f"{self.name}: 읽을 수 있는 종목이 없다")
        return stocks
