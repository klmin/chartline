"""방문을 세고, 접속 기록을 남기고, 기한이 지난 것을 지운다(ADR 0045)."""

import hmac
import logging
import secrets
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from sqlalchemy import Row, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.db import transaction
from app.visit.tables import VisitCount, VisitDay, VisitLog, VisitorHash

logger = logging.getLogger(__name__)

SEOUL = ZoneInfo("Asia/Seoul")  # 하루를 나누는 기준
DAILY_LIMIT = 10_000  # 누가 일부러 보내도 디스크가 끝없이 늘지 않는다. 넘은 방문은 세지 않는다
LOG_LIFETIME = timedelta(days=30)
COUNT_LIFETIME = timedelta(days=365)
TOP = 10


class Kind(StrEnum):
    SOURCE = "source"
    PATH = "path"
    SYMBOL = "symbol"
    COUNTRY = "country"
    DEVICE = "device"
    BROWSER = "browser"


@dataclass(frozen=True)
class Visit:
    ip: str
    user_agent: str
    path: str
    symbol: str | None
    source: str | None  # 사이트 안에서 옮긴 것이면 None
    country: str
    device: str
    browser: str


@dataclass(frozen=True)
class Stats:
    days: list[tuple[date, int, int]]  # 날짜, 방문자, 화면 수. 방문이 없던 날도 있다
    top: dict[Kind, list[tuple[str, int]]]


class VisitStore:
    def __init__(
        self, engine: AsyncEngine, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._engine = engine
        self._clock = clock

    async def record(self, visit: Visit) -> None:
        now = self._clock()
        day = _day(now)
        # 그날의 행을 잠그므로 함께 온 방문도 하나씩 센다
        count_view = (
            insert(VisitDay)
            .values(day=day, salt=secrets.token_bytes(16), visitors=0, views=1)
            .on_conflict_do_update(
                index_elements=[VisitDay.day],
                set_={"views": VisitDay.views + 1},
                where=VisitDay.views < DAILY_LIMIT,
            )
            .returning(VisitDay.salt, VisitDay.views)
        )
        async with transaction(self._engine) as connection:
            today = (await connection.execute(count_view)).one_or_none()
            if today is None:
                return
            if today.views == DAILY_LIMIT:
                logger.warning("오늘 방문이 상한(%d)에 닿아 더 세지 않는다", DAILY_LIMIT)
            visitor = hmac.digest(today.salt, f"{visit.ip}\n{visit.user_agent}".encode(), "sha256")
            is_new = await connection.scalar(
                insert(VisitorHash)
                .values(day=day, hash=visitor)
                .on_conflict_do_nothing()
                .returning(VisitorHash.day)
            )
            counted = {Kind.PATH: visit.path, Kind.SOURCE: visit.source, Kind.SYMBOL: visit.symbol}
            if is_new:
                await connection.execute(
                    update(VisitDay)
                    .where(VisitDay.day == day)
                    .values(visitors=VisitDay.visitors + 1)
                )
                counted |= {
                    Kind.COUNTRY: visit.country,
                    Kind.DEVICE: visit.device,
                    Kind.BROWSER: visit.browser,
                }
            await connection.execute(
                insert(VisitCount)
                .values(
                    [
                        {"day": day, "kind": kind, "key": key, "count": 1}
                        for kind, key in counted.items()
                        if key is not None
                    ]
                )
                .on_conflict_do_update(
                    index_elements=[VisitCount.day, VisitCount.kind, VisitCount.key],
                    set_={"count": VisitCount.count + 1},
                )
            )
            await connection.execute(
                insert(VisitLog).values(
                    at=now,
                    ip=visit.ip,
                    path=visit.path,
                    source=visit.source,
                    country=visit.country,
                    device=visit.device,
                    browser=visit.browser,
                )
            )

    async def stats(self, days: int) -> Stats:
        """오늘까지 days 일"""
        today = _day(self._clock())
        period = [today - timedelta(days=ago) for ago in reversed(range(days))]
        total = func.sum(VisitCount.count)
        rank = func.row_number().over(
            partition_by=VisitCount.kind, order_by=(total.desc(), VisitCount.key)
        )
        ranked = (
            select(VisitCount.kind, VisitCount.key, total.label("total"), rank.label("rank"))
            .where(VisitCount.day >= period[0])
            .group_by(VisitCount.kind, VisitCount.key)
            .subquery()
        )
        async with transaction(self._engine) as connection:
            found = {
                row.day: row
                for row in await connection.execute(
                    select(VisitDay.day, VisitDay.visitors, VisitDay.views).where(
                        VisitDay.day >= period[0]
                    )
                )
            }
            rows = (
                await connection.execute(
                    select(ranked).where(ranked.c.rank <= TOP).order_by(ranked.c.rank)
                )
            ).all()
        return Stats(
            days=[
                (day, found[day].visitors, found[day].views) if day in found else (day, 0, 0)
                for day in period
            ],
            top={kind: [(row.key, row.total) for row in rows if row.kind == kind] for kind in Kind},
        )

    async def logs(self, limit: int, before: int | None = None) -> Iterable[Row[tuple[VisitLog]]]:
        """최근 것부터. before 가 있으면 그 기록보다 앞의 것"""
        query = select(VisitLog.__table__).order_by(VisitLog.id.desc()).limit(limit)
        if before is not None:
            query = query.where(VisitLog.id < before)
        async with transaction(self._engine) as connection:
            return (await connection.execute(query)).all()

    async def purge(self) -> None:
        now = self._clock()
        today = _day(now)
        async with transaction(self._engine) as connection:
            await connection.execute(delete(VisitLog).where(VisitLog.at < now - LOG_LIFETIME))
            await connection.execute(delete(VisitorHash).where(VisitorHash.day < today))
            await connection.execute(
                update(VisitDay).where(VisitDay.day < today, VisitDay.salt != b"").values(salt=b"")
            )
            await connection.execute(
                delete(VisitCount).where(VisitCount.day < today - COUNT_LIFETIME)
            )


def _day(now: datetime) -> date:
    return now.astimezone(SEOUL).date()
