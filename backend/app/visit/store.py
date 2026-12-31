"""방문을 세고, 접속 기록을 남기고, 기한이 지난 것을 지운다(ADR 0045)."""

import hmac
import logging
import secrets
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from sqlalchemy import Row, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.core.db import transaction
from app.visit.tables import VisitCount, VisitDay, VisitLog, VisitorHash

logger = logging.getLogger(__name__)

SEOUL = ZoneInfo("Asia/Seoul")  # 하루를 나누는 기준
DAILY_LIMIT = 10_000  # 누가 일부러 보내도 디스크가 끝없이 늘지 않는다. 넘은 방문은 세지 않는다
DAILY_LIMIT_PER_IP = (
    500  # 한 곳에서 위의 상한을 다 쓰지 못한다. 통신사처럼 여럿이 한 IP 를 쓰는 곳도 있다
)
DAILY_KEYS = 300  # 하루에 종류마다 두는 항목. 넘으면 OTHER 로 센다
OTHER = "기타"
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
        self._symbols: Counter[tuple[date, str]] = Counter()  # 아직 DB 에 쓰지 않은 종목
        self._ips: Counter[str] = Counter()  # 오늘 IP 마다 받은 수. DAILY_LIMIT 개를 넘지 않는다
        self._ips_day = date.min

    async def record(self, visit: Visit) -> None:
        now = self._clock()
        day = _day(now)
        if day != self._ips_day:
            self._ips_day = day
            self._ips.clear()
        if self._ips[visit.ip] >= DAILY_LIMIT_PER_IP:
            return
        self._ips[visit.ip] += 1  # 기다리기 전에 센다. 함께 온 요청이 상한을 넘겨 쓰지 못한다
        counted = False
        try:
            counted = await self._write(visit, now, day)
        finally:
            if not counted and day == self._ips_day:
                self._ips[visit.ip] -= 1
                if not self._ips[visit.ip]:
                    del self._ips[visit.ip]
        if counted and visit.symbol is not None:
            # 접속 기록과 함께 쓰면 트랜잭션 번호(xmin)로 IP 와 이어진다. 모았다가 flush 가 따로 쓴다.
            # 센 방문만 모으므로 하루 DAILY_LIMIT 개를 넘지 않는다. 그날 이미 쓴 종목인지는 flush 가 안다
            self._symbols[day, visit.symbol] += 1

    async def _write(self, visit: Visit, now: datetime, day: date) -> bool:
        """상한에 닿았거나 자정을 넘겨 세지 않았으면 False"""
        # 그날의 행을 잠그므로 함께 온 방문도 하나씩 센다
        count_view = (
            insert(VisitDay)
            .values(day=day, salt=secrets.token_bytes(16), visitors=0, views=1)
            .on_conflict_do_update(
                index_elements=[VisitDay.day],
                set_={"views": VisitDay.views + 1},
                # 자정을 넘겨 purge 가 소금을 비웠으면 버린다. 소금이 없으면 해시로 IP 를 되찾을 수 있다
                where=(VisitDay.views < DAILY_LIMIT) & (VisitDay.salt != b""),
            )
            .returning(VisitDay.salt, VisitDay.views)
        )
        async with transaction(self._engine) as connection:
            today = (await connection.execute(count_view)).one_or_none()
            if today is None:
                return False
            if today.views == DAILY_LIMIT:
                logger.warning("오늘 방문이 상한(%d)에 닿아 더 세지 않는다", DAILY_LIMIT)
            visitor = hmac.digest(today.salt, f"{visit.ip}\n{visit.user_agent}".encode(), "sha256")
            is_new = await connection.scalar(
                insert(VisitorHash)
                .values(day=day, hash=visitor)
                .on_conflict_do_nothing()
                .returning(VisitorHash.day)
            )
            counted = [(Kind.PATH, visit.path), (Kind.SOURCE, visit.source)]
            if is_new:
                await connection.execute(
                    update(VisitDay)
                    .where(VisitDay.day == day)
                    .values(visitors=VisitDay.visitors + 1)
                )
                counted += [
                    (Kind.COUNTRY, visit.country),
                    (Kind.DEVICE, visit.device),
                    (Kind.BROWSER, visit.browser),
                ]
            await _add(connection, day, {(kind, key): 1 for kind, key in counted if key})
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
        return True

    async def flush(self) -> None:
        """모아 둔 종목을 쓴다. 실패하면 그대로 두고 다음에 쓴다"""
        written = self._symbols.copy()
        if not written:
            return
        async with transaction(self._engine) as connection:
            for day in {day for day, _ in written}:
                symbols = {(Kind.SYMBOL, s): n for (d, s), n in written.items() if d == day}
                await _add(connection, day, symbols)
        self._symbols -= written  # 쓰는 동안 온 것은 남는다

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


async def _add(
    connection: AsyncConnection, day: date, counts: Mapping[tuple[Kind, str], int]
) -> None:
    query = select(VisitCount.kind, VisitCount.key).where(VisitCount.day == day)
    known = {(row.kind, row.key) for row in await connection.execute(query)}
    sizes = Counter(kind for kind, _ in known)
    total: Counter[tuple[str, str]] = Counter()
    for (kind, key), count in counts.items():
        if (kind, key) not in known:
            if sizes[kind] >= DAILY_KEYS:
                key = OTHER
            sizes[kind] += 1
        total[kind, key] += count
    rows = [
        {"day": day, "kind": kind, "key": key, "count": count}
        for (kind, key), count in sorted(
            total.items()
        )  # 배포하는 동안 둘이 함께 써도 엇갈려 잠그지 않게
    ]
    added = insert(VisitCount).values(rows)
    await connection.execute(
        added.on_conflict_do_update(
            index_elements=[VisitCount.day, VisitCount.kind, VisitCount.key],
            set_={"count": VisitCount.count + added.excluded.count},
        )
    )
