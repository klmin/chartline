"""로그인한 사람 50명을 만들고 세션 값을 한 줄에 하나씩 적는다. 시험용 DB 에서만 쓴다."""

import asyncio
import os

from app.core.db import create_db_engine
from app.user.oidc import Identity
from app.user.sessions import SessionStore


async def main() -> None:
    store = SessionStore(create_db_engine(os.environ["DATABASE_URL"]))
    for i in range(50):
        print(await store.sign_in(Identity("load", str(i), f"u{i}", None, "x")))


asyncio.run(main())
