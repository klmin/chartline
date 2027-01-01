"""누가 얼마나 쓸 수 있는지와 받는 글자(ADR 0049)."""

import time
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator

MEMBER_AGE = timedelta(minutes=10)  # 가입하고 이만큼 지나야 쓴다
REPORTS_TO_HIDE = 3
MINUTE, DAY = 60, 86400


class Refusal(StrEnum):
    READ_ONLY = "read_only"
    TOO_NEW = "too_new"
    BANNED = "banned"
    TOO_FAST = "too_fast"
    OWN = "own"  # 자기 글은 누르거나 신고하지 못한다
    NOT_YOURS = "not_yours"


class RefusedError(Exception):
    def __init__(self, reason: Refusal) -> None:
        super().__init__(reason)
        self.reason = reason


class MissingError(Exception):
    """글이나 댓글이 없거나, 지웠거나, 가렸다"""


class Act(StrEnum):
    POST = "post"
    COMMENT = "comment"
    VOTE = "vote"
    REPORT = "report"


LIMITS: dict[Act, tuple[tuple[int, int], ...]] = {  # (번, 초)
    Act.POST: ((1, MINUTE), (20, DAY)),
    Act.COMMENT: ((5, MINUTE), (200, DAY)),
    Act.VOTE: ((30, MINUTE),),
    Act.REPORT: ((5, MINUTE), (20, DAY)),
}


class Quota:
    """한 사람이 쓴 횟수. 쓰고 지우기를 되풀이해도 세도록 DB 가 아니라 메모리에 둔다(프로세스가 하나다)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._spent: defaultdict[tuple[Act, UUID], list[float]] = defaultdict(list)

    @contextmanager
    def spend(self, act: Act, user_id: UUID) -> Iterator[None]:
        """기다리기 전에 세어 함께 온 요청도 막는다. 쓰지 못했으면 돌려준다"""
        now = self._clock()
        self._forget(now)
        longest = max(span for _, span in LIMITS[act])
        spent = [at for at in self._spent[act, user_id] if at > now - longest]
        self._spent[act, user_id] = spent
        if any(sum(at > now - span for at in spent) >= limit for limit, span in LIMITS[act]):
            raise RefusedError(Refusal.TOO_FAST)
        spent.append(now)
        try:
            yield
        except BaseException:
            self._spent[act, user_id].remove(now)
            raise

    def _forget(self, now: float) -> None:
        if len(self._spent) > 1000:
            old = [key for key, spent in self._spent.items() if not spent or spent[-1] < now - DAY]
            for key in old:
                del self._spent[key]


class Views:
    """같은 IP 의 같은 글은 하루 한 번만 센다. 본 사람을 DB 에 남기지 않는다."""

    LIMIT = 100_000  # 누가 일부러 보내도 메모리가 끝없이 늘지 않는다. 넘으면 그날은 세지 않는다

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._seen: set[tuple[str, int]] = set()
        self._resets_at = 0.0

    def is_new(self, ip: str, post_id: int) -> bool:
        now = self._clock()
        if now >= self._resets_at:
            self._seen.clear()
            self._resets_at = now + DAY
        if (ip, post_id) in self._seen or len(self._seen) >= self.LIMIT:
            return False
        self._seen.add((ip, post_id))
        return True

    def forget(self, ip: str, post_id: int) -> None:
        """세지 못했다. 없는 글 번호로 자리를 채우지 못하게 한다"""
        self._seen.discard((ip, post_id))


# 방향을 뒤집는 문자는 글자를 다른 것으로 보이게 한다
BIDI = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
# 유니코드가 글자나 기호로 치지만 아무것도 보이지 않는다(한글 채움 문자, 빈 점자)
BLANK = frozenset("\u115f\u1160\u3164\uffa0\u2800")


def _is_odd(char: str) -> bool:
    return char in BIDI or unicodedata.category(char) in {"Cc", "Cs", "Zl", "Zp"}


def _is_blank(text: str) -> bool:
    return not any(unicodedata.category(c)[0] in "LNPS" and c not in BLANK for c in text)


def shown_name(nickname: str) -> str:
    """인증 서버가 준 닉네임을 남에게 보일 때. 거기서 무엇을 막는지 모르므로 여기서도 거른다"""
    name = "".join(char for char in nickname if not _is_odd(char))[:40]
    return "이름 없음" if _is_blank(name) else name


def _clean(text: str, limit: int, newline: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").strip()
    if any(_is_odd(char) and char not in newline for char in text):
        raise ValueError("쓸 수 없는 글자가 있다")
    if _is_blank(text):
        raise ValueError("비어 있다")
    if len(text) > limit:
        raise ValueError(f"{limit}자까지다")
    return text


Title = Annotated[str, AfterValidator(lambda text: _clean(text, 100, ""))]
Body = Annotated[str, AfterValidator(lambda text: _clean(text, 5000, "\n\t"))]
CommentBody = Annotated[str, AfterValidator(lambda text: _clean(text, 1000, "\n\t"))]
