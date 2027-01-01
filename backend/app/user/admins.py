from dataclasses import dataclass

from app.core.config import Settings
from app.user.sessions import SignedInUser


@dataclass(frozen=True)
class Admins:
    """관리자(ADR 0045). 번호가 같아도 다른 인증 서버의 사람은 아니다."""

    issuer: str
    subjects: frozenset[str]

    @classmethod
    def of(cls, settings: Settings) -> "Admins":
        return cls(settings.auth_issuer, settings.admin_subjects)

    def include(self, user: SignedInUser | None) -> bool:
        return user is not None and user.issuer == self.issuer and user.subject in self.subjects
