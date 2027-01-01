"""가격과 일정 알림에 필요한 것을 묶는다(ADR 0053, 0061). 로그인이나 DB, 키가 없으면 켜지 않는다."""

import asyncio
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import Settings
from app.core.db import create_db_engine
from app.push.schedule import ScheduleWatch
from app.push.store import PushStore
from app.push.watch import PriceWatch
from app.push.webpush import ServerKey, WebPush
from app.services.company.earnings_schedule import EarningsScheduleService
from app.services.market.quotes import QuoteService
from app.user.auth import create_http
from app.user.data import UserDataStore


class Watch(Protocol):
    def run(self) -> Coroutine[Any, Any, None]: ...
    def finish(self) -> Coroutine[Any, Any, None]: ...


@dataclass(frozen=True)
class Push:
    store: PushStore
    public_key: str


@asynccontextmanager
async def open_push(
    settings: Settings, quotes: QuoteService, schedules: EarningsScheduleService
) -> AsyncIterator[Push | None]:
    if (
        not settings.push_alerts_enabled
        or settings.push_private_key is None
        or settings.database_url is None
        or settings.auth_private_key is None
    ):
        yield None
        return
    key = ServerKey(settings.push_private_key.get_secret_value(), settings.public_url)
    engine = create_db_engine(settings.database_url.get_secret_value(), max_overflow=0)
    store = PushStore(engine)
    try:
        async with create_http(settings.http_timeout_seconds) as http:
            push = WebPush(http, key)
            watches: tuple[Watch, ...] = (
                PriceWatch(store, UserDataStore(engine), quotes, push),
                ScheduleWatch(store, schedules, push),
            )
            watching = [asyncio.create_task(w.run(), name=type(w).__name__) for w in watches]
            try:
                yield Push(store, key.public)
            finally:
                for task in watching:
                    task.cancel()
                await asyncio.gather(*watching, return_exceptions=True)
                await asyncio.gather(*(watch.finish() for watch in watches))
    finally:
        await engine.dispose()
