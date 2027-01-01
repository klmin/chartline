from ipaddress import ip_address
from typing import Annotated

from fastapi import Depends, Request


def client_ip(request: Request) -> str | None:
    """로드 밸런서가 덮어쓴 X-Forwarded-For 를 uvicorn 이 client 에 넣는다(Dockerfile). 헤더를 직접 읽지 않는다"""
    try:
        return str(ip_address(request.client.host)) if request.client else None
    except ValueError:
        return None


ClientIp = Annotated[str | None, Depends(client_ip)]
