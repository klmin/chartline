"""커뮤니티에 필요한 것을 묶는다(ADR 0049). 로그인이나 DB 가 없으면 켜지 않는다."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from app.community.moderation import Moderation
from app.community.rules import Quota, Views
from app.community.store import CommunityStore
from app.core.config import Settings
from app.core.db import create_db_engine
from app.user.admins import Admins


@dataclass(frozen=True)
class Community:
    store: CommunityStore
    moderation: Moderation
    admins: Admins
    writable: bool
    quota: Quota = field(default_factory=Quota)
    views: Views = field(default_factory=Views)


@asynccontextmanager
async def open_community(settings: Settings) -> AsyncIterator[Community | None]:
    if (
        not settings.community_enabled
        or settings.database_url is None
        or settings.auth_private_key is None
    ):
        yield None
        return
    # 글이 몰려도 로그인이 접속을 기다리지 않게 따로 연다. 배포하는 동안 앱이 둘이라 DB 의 상한(100)을 넘지 않게 적게 쓴다
    engine = create_db_engine(settings.database_url.get_secret_value(), max_overflow=0)
    try:
        yield Community(
            CommunityStore(engine),
            Moderation(engine),
            Admins.of(settings),
            settings.community_writable,
        )
    finally:
        await engine.dispose()
