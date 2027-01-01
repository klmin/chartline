"""실제 PostgreSQL 로 글을 쓰고 세고 지운다."""

import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.community.moderation import Moderation
from app.community.rules import MissingError, Refusal, RefusedError
from app.community.store import CommunityStore, Sort, Target
from app.community.tables import Comment, Post, PostVote, Report
from app.user.data import UserDataStore
from app.user.tables import User

OLD = datetime.now(UTC) - timedelta(days=1)


async def join(engine: AsyncEngine, at: datetime = OLD, user_id: UUID | None = None) -> UUID:
    user_id = user_id or uuid4()
    async with engine.begin() as connection:
        await connection.execute(
            insert(User).values(
                id=user_id, issuer="i", subject=str(user_id), nickname="회원", created_at=at
            )
        )
    return user_id


async def refusal(work: Awaitable[object]) -> Refusal:
    with pytest.raises(RefusedError) as refused:
        await work
    return refused.value.reason


@pytest.fixture
def store(engine: AsyncEngine) -> CommunityStore:
    return CommunityStore(engine)


@pytest.fixture
def moderation(engine: AsyncEngine) -> Moderation:
    return Moderation(engine)


@pytest.fixture
async def me(engine: AsyncEngine) -> UUID:
    return await join(engine)


@pytest.fixture
async def you(engine: AsyncEngine) -> UUID:
    return await join(engine)


async def counts(store: CommunityStore, post_id: int) -> tuple[int, int, int, int]:
    row = await store.post(post_id, None)
    return row.likes, row.dislikes, row.comments, row.views


async def test_writes_and_reads(store: CommunityStore, me: UUID, you: UUID) -> None:
    post_id = await store.write_post(me, "제목", "글", "AAPL")
    first = await store.write_comment(you, post_id, "댓글 1")
    await store.write_comment(me, post_id, "댓글 2")
    await store.vote(you, post_id, -1)
    await store.add_view(post_id)

    post = await store.post(post_id, you)

    assert (post.title, post.body, post.symbol, post.nickname) == ("제목", "글", "AAPL", "회원")
    assert (post.author_id, post.my_vote) == (me, -1)
    assert (await store.post(post_id, me)).my_vote == 0
    assert await counts(store, post_id) == (0, 1, 2, 1)
    assert [c.body for c in await store.comments(post_id, 10, 0)] == ["댓글 1", "댓글 2"]
    assert [c.body for c in await store.comments(post_id, 10, first)] == ["댓글 2"]


async def test_one_vote_each(store: CommunityStore, me: UUID, you: UUID) -> None:
    post_id = await store.write_post(me, "제목", "글", None)

    assert [await store.vote(you, post_id, value) for value in (1, 1, -1, 0, 0, 1)] == [
        (1, 0),
        (1, 0),
        (0, 1),
        (0, 0),
        (0, 0),
        (1, 0),
    ]
    assert await refusal(store.vote(me, post_id, 1)) is Refusal.OWN


async def test_votes_together_are_all_counted(
    engine: AsyncEngine, store: CommunityStore, me: UUID
) -> None:
    post_id = await store.write_post(me, "제목", "글", None)
    people = [await join(engine) for _ in range(12)]

    await asyncio.gather(
        *(store.vote(person, post_id, 1) for person in people),
        *(store.write_comment(person, post_id, "댓글") for person in people),
    )

    assert await counts(store, post_id) == (12, 0, 12, 0)


@pytest.mark.parametrize("sort", Sort)
async def test_turns_pages_without_gaps(
    engine: AsyncEngine, store: CommunityStore, me: UUID, sort: Sort
) -> None:
    ids = [await store.write_post(me, str(i), "글", "AAPL" if i % 2 else None) for i in range(7)]
    async with engine.begin() as connection:
        for i, post_id in enumerate(ids):  # 값이 같은 글이 쪽의 경계에 걸린다
            await connection.execute(
                update(Post).where(Post.id == post_id).values(likes=i // 3, views=i // 4)
            )

    seen: list[int] = []
    after = None
    while page := await store.posts(sort, 2, None, after):
        seen += [row.id for row in page]
        after = (page[-1].rank, page[-1].id)

    assert seen == ids[::-1]
    assert len(await store.posts(sort, 9, None, (10**18 - 1, 1))) == 7
    assert [row.id for row in await store.posts(sort, 9, "AAPL", None)] == ids[1::2][::-1]


async def test_popular_is_within_a_week(
    engine: AsyncEngine, store: CommunityStore, me: UUID
) -> None:
    old, new = [await store.write_post(me, t, "글", None) for t in ("옛 글", "새 글")]
    async with engine.begin() as connection:
        await connection.execute(
            update(Post)
            .where(Post.id == old)
            .values(likes=9, created_at=datetime.now(UTC) - timedelta(days=8))
        )

    assert [row.id for row in await store.posts(Sort.LIKES, 9, None, None)] == [new]
    assert [row.id for row in await store.posts(Sort.LATEST, 9, None, None)] == [new, old]


async def test_deleting(engine: AsyncEngine, store: CommunityStore, me: UUID, you: UUID) -> None:
    alone, talked = [await store.write_post(me, "제목", "글", "AAPL") for _ in range(2)]
    comment = await store.write_comment(you, talked, "댓글")

    assert await refusal(store.remove(Target.POST, alone, you)) is Refusal.NOT_YOURS
    assert await refusal(store.remove(Target.COMMENT, comment, me)) is Refusal.NOT_YOURS
    await store.remove(Target.POST, alone, me)
    await store.remove(Target.POST, talked, None)

    with pytest.raises(MissingError):
        await store.post(alone, None)
    left = await store.post(talked, None)
    assert (left.title, left.body, left.symbol, left.deleted_at is None) == ("", "", None, False)
    assert await store.posts(Sort.LATEST, 9, None, None) == []
    assert len(await store.comments(talked, 9, 0)) == 1
    for work in (
        store.write_comment(you, talked, "댓글"),
        store.vote(you, talked, 1),
        store.remove(Target.POST, talked, me),
        store.report(you, Target.POST, talked, "spam"),
    ):
        with pytest.raises(MissingError):
            await work
    await store.remove(Target.COMMENT, comment, you)
    assert (await counts(store, talked))[2] == 0


async def test_erasing_a_member_keeps_others_counted(
    engine: AsyncEngine, store: CommunityStore, me: UUID, you: UUID
) -> None:
    mine = await store.write_post(me, "제목", "글", None)
    yours = await store.write_post(you, "제목", "글", None)
    for post_id in (mine, yours):
        await store.write_comment(me, post_id, "댓글")
        await store.write_comment(you, post_id, "댓글")
    await store.vote(me, yours, 1)
    await store.vote(you, mine, 1)
    await store.report(me, Target.POST, yours, "spam")

    await UserDataStore(engine).delete_user(me)

    assert await counts(store, yours) == (0, 0, 1, 0)
    async with engine.connect() as connection:
        rows = [
            await connection.scalar(select(func.count()).select_from(table))
            for table in (Post, Comment, PostVote, Report)
        ]
    assert rows == [1, 1, 0, 0]


async def test_who_can_write(
    engine: AsyncEngine, store: CommunityStore, moderation: Moderation, me: UUID
) -> None:
    new = await join(engine, datetime.now(UTC) - timedelta(minutes=9))
    assert await refusal(store.write_post(new, "제목", "글", None)) is Refusal.TOO_NEW

    post_id = await store.write_post(me, "광고", "글", None)
    await moderation.resolve(Target.POST, post_id, remove=True, ban=True)
    assert await refusal(store.write_post(me, "제목", "글", None)) is Refusal.BANNED

    await UserDataStore(engine).delete_user(me)  # 나갔다 들어와도 막힌 채다
    assert [(ban.user_id, ban.nickname) for ban in await moderation.bans()] == [(me, "")]
    await join(engine, user_id=me)
    assert await refusal(store.write_post(me, "제목", "글", None)) is Refusal.BANNED

    await moderation.unban(me)
    await store.write_post(me, "제목", "글", None)


@pytest.mark.parametrize("target", Target)
async def test_three_reports_hide(
    engine: AsyncEngine,
    store: CommunityStore,
    moderation: Moderation,
    me: UUID,
    you: UUID,
    target: Target,
) -> None:
    post_id = await store.write_post(me, "제목", "글", None)
    target_id = post_id if target is Target.POST else await store.write_comment(me, post_id, "댓글")

    async def hidden() -> bool:
        if target is Target.POST:
            return bool((await store.post(post_id, None)).hidden)
        return bool((await store.comments(post_id, 9, 0))[0].hidden)

    others = [await join(engine) for _ in range(5)]
    assert await refusal(store.report(me, target, target_id, "spam")) is Refusal.OWN
    for person in (you, you, you, others[0]):
        await store.report(person, target, target_id, "spam")
    assert not await hidden()
    await store.report(others[1], target, target_id, "abuse")
    assert await hidden()

    [item] = await moderation.reported()
    assert (item.target, item.id, item.post_id, item.title) == (target, target_id, post_id, "제목")
    assert (item.hidden, item.banned, item.reasons) == (True, False, {"spam": 2, "abuse": 1})

    await moderation.resolve(target, target_id, remove=False, ban=False)
    assert not await hidden()
    assert await moderation.reported() == []
    # 되돌린 것은 같은 사람이 다시 가리지 못한다
    for person in (you, others[0], others[1], others[2], others[3]):
        await store.report(person, target, target_id, "spam")
    assert not await hidden()
    await store.report(others[4], target, target_id, "spam")
    assert await hidden()


async def test_hidden_stays_for_the_admin_when_reporters_leave(
    engine: AsyncEngine, store: CommunityStore, moderation: Moderation, me: UUID
) -> None:
    post_id = await store.write_post(me, "제목", "글", None)
    comment = await store.write_comment(me, post_id, "댓글")
    people = [await join(engine) for _ in range(3)]
    for person in people:
        await store.report(person, Target.POST, post_id, "spam")
    for person in people:
        await UserDataStore(engine).delete_user(person)

    assert [(item.id, item.reasons) for item in await moderation.reported()] == [(post_id, {})]
    assert await store.posts(Sort.LATEST, 9, None, None) == []
    assert await store.comments(post_id, 9, 0) == []
    with pytest.raises(MissingError):
        await store.vote(await join(engine), post_id, 1)
    await moderation.resolve(Target.POST, post_id, remove=True, ban=False)
    assert await moderation.reported() == []
    assert (await store.comments(post_id, 9, 0))[0].id == comment


async def test_author_deletes_what_was_reported(
    store: CommunityStore, moderation: Moderation, me: UUID, you: UUID
) -> None:
    post_id = await store.write_post(me, "제목", "글", None)
    await store.write_comment(me, post_id, "댓글")
    await store.report(you, Target.POST, post_id, "spam")

    await store.remove(Target.POST, post_id, me)

    assert await moderation.reported() == []


async def test_two_members_leave_together(
    engine: AsyncEngine, store: CommunityStore, me: UUID
) -> None:
    posts = [await store.write_post(me, "제목", "글", None) for _ in range(40)]
    data = UserDataStore(engine)
    for _ in range(3):
        one, two = await join(engine), await join(engine)
        for first, second in zip(posts, reversed(posts), strict=True):
            await store.vote(one, first, 1)
            await store.vote(two, second, 1)

        await asyncio.gather(data.delete_user(one), data.delete_user(two))

    assert [row.likes for row in await store.posts(Sort.LATEST, 40, None, None)] == [0] * 40
