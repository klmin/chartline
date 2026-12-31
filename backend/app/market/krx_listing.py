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
from datetime import date
from typing import Any

from app.market.data_go_kr import SUFFIX, latest_day, to_code
from app.market.http import ProviderError, ResilientHttp
from app.market.matching import normalize, score
from app.market.schemas import Symbol

log = logging.getLogger(__name__)

URL = "https://apis.data.go.kr/1160100/GetKrxListedInfoService_V3/getItemInfo_V3"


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
        code = to_code(i)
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
        assert self._key
        symbols = to_symbols(await latest_day(self._http, URL, self._key, self._today))
        if not symbols:
            raise ValueError("KRX 응답에 KOSPI·KOSDAQ 종목이 없다")
        return symbols
