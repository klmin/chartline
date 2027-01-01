"""찾은 알림을 기기로 보낸다. 느린 푸시 서버가 다른 사람의 확인을 늦추지 않게 따로 보낸다."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager

from app.core.db import DbError
from app.push.store import Device, PushStore
from app.push.webpush import KEEP_SECONDS, Sent, WebPush

log = logging.getLogger(__name__)

SENDS_AT_ONCE = 10
FINISH_SECONDS = 5.0


@contextmanager
def one_person() -> Iterator[None]:
    """한 사람의 잘못된 값이 다른 사람의 알림까지 막지 않게 한다"""
    try:
        yield
    except DbError:
        raise
    except Exception:
        log.exception("한 사람의 알림을 확인하지 못했다")


class Sender:
    def __init__(self, store: PushStore, push: WebPush) -> None:
        self._store = store
        self._push = push
        self._sending: set[asyncio.Task[None]] = set()
        self._slots = asyncio.Semaphore(SENDS_AT_ONCE)

    def start(
        self,
        device: Device,
        text: dict[str, str],
        *,
        keep: int = KEEP_SECONDS,
        undo: Callable[[], Awaitable[object]] | None = None,
    ) -> None:
        """undo 는 보내지 못했을 때 부른다. 보낸 것으로 적은 것을 되돌려 다음에 다시 보내게 한다"""
        task = asyncio.create_task(self._send(device, text, keep, undo))
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)

    async def finish(self) -> None:
        """보내던 것을 마저 보낸다. 이미 보낸 것으로 적혀 있어 여기서 버리면 다시 가지 않는다"""
        if self._sending:
            _, late = await asyncio.wait(self._sending, timeout=FINISH_SECONDS)
            for task in late:
                task.cancel()

    async def _send(
        self,
        device: Device,
        text: dict[str, str],
        keep: int,
        undo: Callable[[], Awaitable[object]] | None,
    ) -> None:
        async with self._slots:
            sent = await self._push.send(device.target, text, keep)
        try:
            if sent is Sent.GONE:
                await self._store.remove(device.target.endpoint)
            elif sent is not Sent.OK:
                log.warning(
                    "알림을 보내지 못했다: %s", sent.name
                )  # 주소는 기기를 가리켜 적지 않는다
            if sent is Sent.FAILED and undo:
                await undo()
        except DbError as error:
            log.warning("보낸 결과를 적지 못했다: %s", error)
