"""가격 알림에 필요한 것을 묶는다(ADR 0053). 로그인이나 DB, 키가 없으면 켜지 않는다."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from app.core.config import Settings
from app.core.db import create_db_engine
from app.push.store import PushStore
from app.push.watch import PriceWatch
from app.push.webpush import ServerKey, WebPush
from app.services.market.quotes import QuoteService
from app.user.auth import create_http
from app.user.data import UserDataStore


@dataclass(frozen=True)
class Push:
    store: PushStore
    public_key: str


@asynccontextmanager
async def open_push(settings: Settings, quotes: QuoteService) -> AsyncIterator[Push | None]:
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
            watch = PriceWatch(store, UserDataStore(engine), quotes, WebPush(http, key))
            watching = asyncio.create_task(watch.run(), name="price-watch")
            try:
                yield Push(store, key.public)
            finally:
                watching.cancel()
                await asyncio.gather(watching, return_exceptions=True)
                await watch.finish()
    finally:
        await engine.dispose()
