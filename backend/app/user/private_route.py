from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException  # 본문이 너무 클 때는 FastAPI 의 것이 아니다


class PrivateRoute(APIRoute):
    """한 사람의 것을 다루는 경로. 실패한 응답까지 캐시에 남기지 않고, 받은 값을 되돌려 주지 않는다."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def private(request: Request) -> Response:
            try:
                response = await handle(request)
            except RequestValidationError:  # 기본 응답에는 보낸 값이 그대로 들어간다
                raise HTTPException(422, "모양이 틀렸다", {"Cache-Control": "no-store"}) from None
            except HTTPException as error:
                error.headers = {**(error.headers or {}), "Cache-Control": "no-store"}
                raise
            response.headers["Cache-Control"] = "no-store"
            return response

        return private
