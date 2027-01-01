"""앱이 도는 동안 쓰는 것을 만들고 닫는 순서. 만드는 법은 기능마다 services/*/assembly.py 에 있다."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager

import httpx2
from fastapi import FastAPI

from app.community.community import open_community
from app.core.assembly import Assembly
from app.core.config import Settings
from app.push.push import open_push
from app.services.chart.assembly import assemble_chart
from app.services.company.assembly import assemble_company
from app.services.economy.assembly import assemble_economy
from app.services.market.assembly import assemble_market
from app.user.auth import open_auth
from app.visit.visits import open_visits

USER_AGENT = "chartline/0.1"


def create_lifespan(settings: Settings) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            client = await stack.enter_async_context(
                httpx2.AsyncClient(
                    timeout=settings.http_timeout_seconds, headers={"User-Agent": USER_AGENT}
                )
            )
            app.state.auth = await stack.enter_async_context(open_auth(settings))
            app.state.visits = await stack.enter_async_context(open_visits(settings))
            app.state.community = await stack.enter_async_context(open_community(settings))
            assembly = Assembly(settings, client, app.state, stack)
            chart = assemble_chart(assembly)
            statements = assemble_company(assembly, chart)
            assemble_market(assembly, chart, statements)
            assemble_economy(assembly)
            app.state.push = await stack.enter_async_context(
                open_push(settings, app.state.quote_service, app.state.earnings_schedule_service)
            )
            yield

    return lifespan
