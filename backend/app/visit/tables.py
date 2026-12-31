"""방문 통계와 접속 기록(ADR 0045). IP 는 접속 기록에만 있고, 둘을 잇는 값과 회원 번호는 두지 않는다."""

from datetime import date, datetime
from ipaddress import IPv4Address, IPv6Address

from sqlalchemy import BigInteger, Identity
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from app.user.tables import Base


class VisitDay(Base):
    """하루의 합계. 하루가 지나면 소금을 비워 누구도 해시를 다시 만들지 못하게 한다."""

    __tablename__ = "visit_days"

    day: Mapped[date] = mapped_column(primary_key=True)
    salt: Mapped[bytes]
    visitors: Mapped[int]
    views: Mapped[int]


class VisitCount(Base):
    """하루의 항목별 수. 항목을 더할 때 표를 고치지 않게 종류를 열로 둔다."""

    __tablename__ = "visit_counts"

    day: Mapped[date] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    count: Mapped[int]


class VisitorHash(Base):
    """오늘 이미 센 사람. 하루가 지나면 지운다."""

    __tablename__ = "visitor_hashes"

    day: Mapped[date] = mapped_column(primary_key=True)
    hash: Mapped[bytes] = mapped_column(primary_key=True)


class VisitLog(Base):
    """접속 기록. 종목 코드는 남기지 않는다."""

    __tablename__ = "visit_logs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    at: Mapped[datetime] = mapped_column(index=True)
    ip: Mapped[IPv4Address | IPv6Address] = mapped_column(INET)
    path: Mapped[str]
    source: Mapped[str | None]  # 사이트 안에서 옮긴 것이면 null
    country: Mapped[str]
    device: Mapped[str]
    browser: Mapped[str]
