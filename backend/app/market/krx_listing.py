"""국내 종목 마스터: 금융위원회 KRX상장종목정보(공공데이터포털) API(ADR 0007).

하루 두 번 최근 영업일의 KOSPI·KOSDAQ 전체 목록을 받아 메모리에 두고, 한글 이름·코드로 찾는다.
갱신은 백그라운드에서 돈다: 검색은 갱신을 기다리지 않고 지금 있는 목록으로 바로 답한다(첫 목록이 오기 전에는 빈 결과).
인증키가 없거나 받기에 실패하면 예전 목록을 그대로 쓰고(앱은 계속 뜬다), 실패 후에는 잠시 다시 시도하지 않는다.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from app.market.http import ProviderError, ResilientHttp
from app.market.matching import normalize, score
from app.market.schemas import Symbol

log = logging.getLogger(__name__)

URL = "https://apis.data.go.kr/1160100/service/GetKrxListedInfoService/getItemInfo"
SUFFIX = {
    "KOSPI": ".KS",
    "KOSDAQ": ".KQ",
}  # yfinance 코드 접미사. KONEX 는 yfinance 가 다루지 않아 뺀다
PAGE_SIZE = 5000
MAX_PAGES = 5  # 하루치는 KOSPI·KOSDAQ·KONEX 합쳐 3천 건 남짓
LOOKBACK_DAYS = 10  # 연휴가 길어도 최근 영업일을 찾도록


def parse_items(payload: Any) -> tuple[int, list[Mapping[str, Any]]]:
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


def to_symbols(items: Iterable[Mapping[str, Any]]) -> list[Symbol]:
    """가장 최근 기준일(basDt)의 KOSPI·KOSDAQ 항목만 Symbol 로"""
    rows = [i for i in items if i.get("mrktCtg") in SUFFIX and i.get("srtnCd") and i.get("itmsNm")]
    if not rows:
        return []
    latest = max(str(i.get("basDt", "")) for i in rows)
    symbols: dict[str, Symbol] = {}
    for i in rows:
        if str(i.get("basDt", "")) != latest:
            continue
        short = str(i["srtnCd"]).strip().removeprefix("A")
        code = short + SUFFIX[str(i["mrktCtg"])]
        symbols[code] = Symbol(
            code=code, name=str(i["itmsNm"]).strip(), market=str(i["mrktCtg"]), kind="stock"
        )
    return sorted(symbols.values(), key=lambda s: s.code)


class KrxListingSource:
    def __init__(
        self,
        http: ResilientHttp,
        service_key: str | None,
        *,
        ttl_seconds: float = 12 * 3600,
        failure_backoff_seconds: float = 300,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._http = http
        self._key = service_key
        self._ttl = ttl_seconds
        self._backoff = failure_backoff_seconds
        self._clock = clock
        self._today = today
        self._symbols: list[Symbol] = []
        self._next_refresh = 0.0
        self._task: asyncio.Task[None] | None = None
        if not service_key:
            log.warning(
                "DATA_GO_KR_SERVICE_KEY 가 없어 국내 전체 종목 검색을 끈다. 자주 찾는 종목만 찾는다(ADR 0025)"
            )

    async def search(self, query: str, limit: int) -> list[Symbol]:
        if not self._key:
            return []
        self.refresh_in_background()
        q = normalize(query)
        ranked = [(s, sym) for sym in self._symbols if (s := score(q, sym.code, (sym.name,))) > 0]
        ranked.sort(key=lambda item: (-item[0], len(item[1].name), item[1].code))
        return [sym for _, sym in ranked[:limit]]

    def refresh_in_background(self) -> None:
        """목록이 낡았고 갱신 중이 아니면 갱신을 띄운다. 앱 시작 때도 불러 첫 목록을 미리 받는다"""
        if not self._key or self._clock() < self._next_refresh:
            return
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._refresh(), name="krx-listing-refresh")

    async def wait_idle(self) -> None:
        """진행 중인 갱신이 끝날 때까지 기다린다(테스트용)"""
        if self._task is not None:
            await asyncio.shield(self._task)

    async def aclose(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _refresh(self) -> None:
        try:
            self._symbols = await self._fetch()
            self._next_refresh = self._clock() + self._ttl
            log.info("국내 종목 마스터 %d건 갱신", len(self._symbols))
        except Exception as error:  # 어떤 실패든 예전 목록을 쓰고 잠시 뒤 다시 시도한다(검색마다 제공처를 두드리지 않게)
            self._next_refresh = self._clock() + self._backoff
            log.warning(
                "국내 종목 마스터 갱신 실패: %s",
                error if isinstance(error, (ProviderError, ValueError)) else type(error).__name__,
            )

    async def _fetch(self) -> list[Symbol]:
        """오늘부터 하루씩 거슬러 기준일(basDt)에 자료가 있는 첫 날 하나만 받는다"""
        for back in range(LOOKBACK_DAYS + 1):
            day = (self._today() - timedelta(days=back)).strftime("%Y%m%d")
            items = await self._fetch_day(day)
            if items:
                symbols = to_symbols(items)
                if not symbols:
                    raise ValueError("KRX 응답에 KOSPI·KOSDAQ 종목이 없다")
                return symbols
        raise ValueError(f"최근 {LOOKBACK_DAYS}일 KRX 상장종목 자료가 없다")

    async def _fetch_day(self, day: str) -> list[Mapping[str, Any]]:
        assert self._key
        items: list[Mapping[str, Any]] = []
        total = 0
        for page in range(1, MAX_PAGES + 1):
            payload = await self._http.get_json(
                URL,
                params={
                    "serviceKey": self._key,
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
        if len(items) < total:  # 일부만 받은 목록으로 12시간을 버티지 않는다
            raise ValueError(f"KRX 목록을 다 받지 못했다({len(items)}/{total})")
        return items
