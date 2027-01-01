from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from app.community.rules import (
    Act,
    Body,
    CommentBody,
    Quota,
    Refusal,
    RefusedError,
    Title,
    Views,
    shown_name,
)


@pytest.mark.parametrize(
    ("kind", "text", "cleaned"),
    [
        (Title, "  삼성전자 실적  ", "삼성전자 실적"),
        (Body, "첫 줄\r\n\r\n둘째 줄\n", "첫 줄\n\n둘째 줄"),
        (Body, "<script>alert(1)</script>", "<script>alert(1)</script>"),  # 화면이 글자로 보인다
        (Body, "가족 👨‍👩‍👧", "가족 👨‍👩‍👧"),
        (Title, "가" * 100, "가" * 100),
    ],
)
def test_cleans(kind: object, text: str, cleaned: str) -> None:
    assert TypeAdapter(kind).validate_python(text) == cleaned


@pytest.mark.parametrize(
    ("kind", "text"),
    [
        (Title, ""),
        (Title, " \n "),
        (Title, "\u200b\u200d"),  # 보이는 글자가 없다
        (Title, "\u3164"),
        (Title, "\u2800 \u115f"),
        (Title, "두\n줄"),
        (Title, "가" * 101),
        (Body, "널\x00문자"),
        (Body, "뒤집힌\u202e글자"),
        (Body, "가" * 5001),
        (CommentBody, "가" * 1001),
    ],
)
def test_rejects(kind: object, text: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(kind).validate_python(text)


class Clock:
    now = 100_000.0

    def __call__(self) -> float:
        return self.now


def test_one_post_a_minute_and_twenty_a_day() -> None:
    clock = Clock()
    quota, me = Quota(clock), uuid4()

    for _ in range(20):
        with quota.spend(Act.POST, me):
            pass
        with pytest.raises(RefusedError) as refused, quota.spend(Act.POST, me):
            pass
        assert refused.value.reason is Refusal.TOO_FAST
        clock.now += 61

    with pytest.raises(RefusedError), quota.spend(Act.POST, me):
        pass
    with quota.spend(Act.POST, uuid4()), quota.spend(Act.COMMENT, me):
        pass
    clock.now += 86400
    with quota.spend(Act.POST, me):
        pass


def test_failure_gives_the_turn_back() -> None:
    quota, me = Quota(Clock()), uuid4()

    with pytest.raises(RuntimeError), quota.spend(Act.POST, me):
        raise RuntimeError

    with quota.spend(Act.POST, me):
        pass


def test_keeps_only_what_it_counts() -> None:
    clock = Clock()
    quota, me = Quota(clock), uuid4()
    for _ in range(300):
        with quota.spend(Act.VOTE, me):
            clock.now += 3

    assert len(quota._spent[Act.VOTE, me]) <= 30


@pytest.mark.parametrize(
    ("nickname", "shown"),
    [("곰 🐻", "곰 🐻"), ("a\u202eb\x00", "ab"), ("\u3164", "이름 없음"), ("가" * 99, "가" * 40)],
)
def test_nickname_shown_to_others(nickname: str, shown: str) -> None:
    assert shown_name(nickname) == shown


def test_forgets_people_from_yesterday() -> None:
    clock = Clock()
    quota = Quota(clock)
    for _ in range(1001):
        with quota.spend(Act.VOTE, uuid4()):
            pass
    clock.now += 86401

    with quota.spend(Act.VOTE, uuid4()):
        pass

    assert len(quota._spent) == 1


def test_counts_a_view_once_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock()
    views = Views(clock)

    assert [views.is_new("a", 1), views.is_new("a", 1), views.is_new("b", 1)] == [True, False, True]
    clock.now += 86400
    assert views.is_new("a", 1)
    monkeypatch.setattr(Views, "LIMIT", 1)
    assert not views.is_new("c", 1)
