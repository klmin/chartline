"""방문 통계에 필요한 것을 묶는다. 관리자를 정하지 않으면 볼 사람이 없으므로 모으지도 않는다."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from app.core.config import Settings
from app.core.db import DbError, create_db_engine
from app.user.sessions import SignedInUser
from app.visit.store import VisitStore

logger = logging.getLogger(__name__)

PURGE_SECONDS = 3600


@dataclass(frozen=True)
class Visits:
    store: VisitStore
    issuer: str
    admin_subjects: frozenset[str]

    def is_admin(self, user: SignedInUser | None) -> bool:
        return (
            user is not None and user.issuer == self.issuer and user.subject in self.admin_subjects
        )


@asynccontextmanager
async def open_visits(settings: Settings) -> AsyncIterator[Visits | None]:
    if settings.database_url is None:
        yield None
        return
    # 방문이 몰려도 로그인이 접속을 기다리지 않게 따로 연다
    engine = create_db_engine(settings.database_url.get_secret_value())
    store = VisitStore(engine)
    # 모으기를 꺼도 전에 모은 것은 기한에 지운다
    purging = asyncio.create_task(_purge_regularly(store))
    try:
        yield (
            Visits(store, settings.auth_issuer, settings.admin_subjects)
            if settings.admin_subjects
            else None
        )
    finally:
        purging.cancel()
        await asyncio.gather(purging, return_exceptions=True)
        await engine.dispose()


async def _purge_regularly(store: VisitStore) -> None:
    while True:
        try:
            await store.purge()
        except DbError as error:
            logger.warning("기한이 지난 방문 기록을 지우지 못했다: %s", error)
        await asyncio.sleep(PURGE_SECONDS)
