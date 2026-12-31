"""공공데이터포털(data.go.kr)의 금융위원회 자료: 하루치 전체를 여러 쪽으로 나눠 받는다. 종목 목록과 주식 시세가 함께 쓴다."""

from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import Any

from app.market.http import ResilientHttp

PAGE_SIZE = 5000
MAX_PAGES = 5  # 하루치는 KOSPI·KOSDAQ·KONEX 합쳐 3천 건 남짓
LOOKBACK_DAYS = 10  # 연휴가 길어도 최근 영업일을 찾도록
# 시장 구분 → yfinance 코드 접미사. KONEX 는 yfinance 가 다루지 않아 뺀다
SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}

Item = Mapping[str, Any]


def parse_items(payload: Any) -> tuple[int, list[Item]]:
    """응답에서 (전체 건수, 항목 목록). 형식이 다르면 ValueError"""
    try:
        body = payload["response"]["body"]
        code = payload["response"]["header"]["resultCode"]
    except (KeyError, TypeError) as error:
        raise ValueError("KRX 응답 형식이 아니다") from error
    if code != "00":
        raise ValueError(f"KRX 응답 오류 코드 {code}")
    items = (body.get("items") or {}).get("item") or []
    if isinstance(items, Mapping):  # 한 건이면 목록이 아니라 객체로 온다
        items = [items]
    return int(body.get("totalCount") or 0), list(items)


def to_code(item: Item) -> str:
    """단축코드(A005930 또는 005930)를 yfinance 코드로"""
    return str(item["srtnCd"]).strip().removeprefix("A") + SUFFIX[str(item["mrktCtg"])]


async def latest_day(
    http: ResilientHttp, url: str, key: str, today: Callable[[], date] = date.today
) -> list[Item]:
    """오늘부터 하루씩 거슬러 기준일(basDt)에 자료가 있는 첫 날 하나만 받는다"""
    for back in range(LOOKBACK_DAYS + 1):
        day = (today() - timedelta(days=back)).strftime("%Y%m%d")
        if items := await _day(http, url, key, day):
            return items
    raise ValueError(f"최근 {LOOKBACK_DAYS}일 KRX 자료가 없다")


async def _day(http: ResilientHttp, url: str, key: str, day: str) -> list[Item]:
    items: list[Item] = []
    total = 0
    for page in range(1, MAX_PAGES + 1):
        payload = await http.get_json(
            url,
            params={
                "serviceKey": key,
                "resultType": "json",
                "numOfRows": PAGE_SIZE,
                "pageNo": page,
                "basDt": day,
            },
        )
        total, page_items = parse_items(payload)
        items.extend(page_items)
        if not page_items or len(items) >= total:
            break
    if len(items) < total:  # 일부만 받은 목록으로 몇 시간을 버티지 않는다
        raise ValueError(f"KRX 자료를 다 받지 못했다({len(items)}/{total})")
    return items
