import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.security import create_token
from app.main import app
from app.models import (
    CanonLibrary, CanonRevision, Chapter, Project, ProjectBinding, ProjectRule, StoryRelation,
)
from app.schemas.canon import StartStory
from app.services.canon_library import parse_wish

pytestmark = pytest.mark.asyncio


def _auth(account):
    return {"Authorization": f"Bearer {create_token(account.id)}"}


@pytest_asyncio.fixture
async def client(accounts):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test/api/", headers=_auth(accounts[0])
    ) as http:
        yield http


@pytest.fixture
def story(haiden):
    return dict(title=haiden["title"], edition="小说版", request_id="start", **haiden["stories"]["A"])


async def _revision(db, account, edition, status="confirmed"):
    library = CanonLibrary(owner_id=account.id, title="海灯纪", edition=edition)
    db.add(library)
    await db.flush()
    revision = CanonRevision(library_id=library.id, status=status)
    db.add(revision)
    await db.commit()
    return revision


async def test_start_with_empty_library_and_choose_edition(client, db, accounts, story):
    initial = await client.post("canon/stories", json=story)
    assert initial.status_code == 200
    started = initial.json()
    empty = (await db.scalars(select(CanonRevision))).one()
    assert empty.status == "empty"
    project = (await db.scalars(select(Project))).one()
    assert (project.owner_id, project.source_work, project.type) == (accounts[0].id, "海灯纪", "fanfiction")
    assert (project.binding.canon_cutoff, project.binding.divergence_at) == (0, 3)
    first, second, third = await db.scalars(select(Chapter).order_by(Chapter.order_index))
    assert not first.content and not first.plain_text
    assert started == dict(project_id=project.id, chapter_id=first.id, revision_id=empty.id,
                           state_version=0, lookup_pending=True)

    animation = await _revision(db, accounts[0], "动画版")
    assert (await client.post("canon/stories", json=story)).json() == started
    assert (await client.post("canon/stories", json=dict(story, wish="改写"))).status_code == 409
    ambiguous = await client.post("canon/stories", json=dict(story, edition="", request_id="choose"))
    assert ambiguous.status_code == 409
    choices = ambiguous.json()["error"]["details"]["candidates"]
    assert {(c["edition"], c["revision_id"]) for c in choices} == {("动画版", animation.id), ("小说版", empty.id)}
    assert await db.scalar(select(func.count()).select_from(Project)) == 1
    chosen = await client.post("canon/stories", json=dict(story, edition="动画版", request_id="choose"))
    assert chosen.json()["revision_id"] == animation.id
    assert chosen.json()["lookup_pending"] is False


async def test_confirmed_revision_does_not_share_wishes_or_relationships(client, db, accounts, story, haiden):
    confirmed = await _revision(db, accounts[0], "小说版")
    story.update(revision_id=confirmed.id, canon_cutoff=3)
    first = await client.post("canon/stories", json=story)
    assert first.status_code == 200
    a = first.json()["project_id"]
    assert (await db.get(ProjectBinding, a)).canon_cutoff == 3
    rules = (await db.scalars(select(ProjectRule).where(ProjectRule.project_id == a))).all()
    assert {(r.subject_id, r.field, r.value, r.locked) for r in rules} == {
        ("守塔人", "fate", "幸存", True),
        ("妹妹", "initial_belief", "他遇难", True),
        ("story", "future_goal", "先查清谁是熄灯人，再让兄妹重逢", False),
    }
    assert all(r.valid_from == 3 for r in rules)
    db.add(StoryRelation(project_id=a, source_entity_name="妹妹", target_entity_name="守塔人", relation_type="亲属"))
    db.add(ProjectRule(project_id=a, subject_id="story", field="instruction", value="暂缓相认"))
    await db.commit()
    next_story = dict(story, request_id="B", divergence_at=None, **haiden["stories"]["B"])
    result = (await client.post("canon/stories", json=next_story)).json()
    b = result["project_id"]
    assert a != b and result["revision_id"] == confirmed.id
    assert (await db.get(Project, b)).premise == "保留守塔人遇难的结局。"
    assert await db.scalar(select(StoryRelation.id).where(StoryRelation.project_id == b)) is None
    rule = (await db.scalars(select(ProjectRule).where(ProjectRule.project_id == b))).one()
    assert (rule.subject_id, rule.field, rule.value) == ("守塔人", "fate", "遇难")


async def test_account_boundaries_and_unconfirmed_candidates(client, db, accounts, story):
    a, b = accounts
    own = await _revision(db, a, "小说版")
    other = await _revision(db, b, "小说版")
    draft = await _revision(db, a, "动画版", status="candidate")
    response = await client.get("canon/libraries", params={"title": "海灯纪"})
    assert response.status_code == 200
    assert response.json() == [dict(title="海灯纪", edition="小说版", library_id=own.library_id,
                                    revision_id=own.id, status="confirmed")]
    for revision, edition in [(other, "小说版"), (own, "动画版"), (draft, "动画版")]:
        invalid = dict(story, edition=edition, revision_id=revision.id)
        assert (await client.post("canon/stories", json=invalid)).status_code == 404
    assert await db.scalar(select(Project.id)) is None
    first = (await client.post("canon/stories", json=story)).json()
    second = (await client.post("canon/stories", json=story, headers=_auth(b))).json()
    assert first["revision_id"] == own.id and second["revision_id"] == other.id
    forbidden = await client.get(f"projects/{first['project_id']}", headers=_auth(b))
    assert forbidden.status_code == 404
    # A replay must still check both owners if data has changed since the first response.
    project = await db.get(Project, first["project_id"])
    project.owner_id = b.id
    await db.commit()
    assert (await client.post("canon/stories", json=story)).status_code == 404
    project.owner_id = a.id
    library = await db.get(CanonLibrary, own.library_id)
    library.owner_id = b.id
    await db.commit()
    assert (await client.post("canon/stories", json=story)).status_code == 404


async def test_concurrent_retry_and_unparsed_wish(client, db, story):
    wish = "假如……那场雨从来没有停过？"
    story.update(wish=wish)
    one, two = await asyncio.gather(*(client.post("canon/stories", json=story) for _ in range(2)))
    assert one.status_code == two.status_code == 200
    assert one.json() == two.json()
    assert (await db.scalars(select(Project.premise))).one() == wish
    rule = (await db.scalars(select(ProjectRule))).one()
    assert (rule.field, rule.value, rule.locked) == ("pending", wish, False)
    assert await db.scalar(select(func.count()).select_from(CanonLibrary)) == 1


async def test_legacy_creation_remains_unbound(client, db):
    created = await client.post("projects/", json={"title": "旧流程", "source_work": "海灯纪"})
    assert created.status_code == 200
    assert list(await db.scalars(select(Chapter.order_index).order_by(Chapter.order_index))) == [1, 2, 3]
    assert await db.scalar(select(ProjectBinding.project_id)) is None
    assert await db.scalar(select(CanonLibrary.id)) is None


async def test_wish_does_not_guess_uncertain_fates_or_truncate_names(client, db, story):
    long_name = "北岸灯塔守望者" * 5
    wish = f"让小林活下来。也许小陈幸存？让{long_name}失踪。"
    result = await client.post("canon/stories", json=dict(story, wish=wish))
    assert result.status_code == 200
    assert (await db.scalars(select(Project.premise))).one() == wish
    rules = await db.scalars(select(ProjectRule))
    assert {(r.subject_id, r.field, r.value, r.locked) for r in rules} == {
        ("小林", "fate", "幸存", True),
        ("story", "pending", "也许小陈幸存？", False),
        ("story", "pending", f"让{long_name}失踪。", False),
    }


async def test_conversational_wish_separates_reader_plan_from_character_belief(story):
    story["wish"] = "我想看《海灯纪》里守塔人活下来的故事。妹妹还以为他死了。两人重逢之前，先让她查到是谁熄灭了灯。"
    rules = parse_wish(StartStory(**story))
    assert [(r.subject_id, r.field, r.value) for r in rules] == [
        ("守塔人", "fate", "幸存"),
        ("妹妹", "initial_belief", "他死了"),
        ("story", "future_goal", "两人重逢之前，先让她查到是谁熄灭了灯"),
    ]


@pytest.mark.parametrize("wish", [
    "让守塔人不要遇难。", "妹妹不相信他遇难。", "让守塔人可能幸存。", "妹妹也许仍以为他死了。",
])
async def test_ambiguous_subject_is_never_locked_as_a_character(story, wish):
    rules = parse_wish(StartStory(**dict(story, wish=wish)))
    assert [(r.subject_id, r.field, r.value, r.locked) for r in rules] == [
        ("story", "pending", wish, False),
    ]


async def test_wish_keeps_ordered_goals_after_fate_and_belief_in_one_sentence(story):
    story["wish"] = "让守塔人幸存，妹妹还以为他死了，先查清谁是熄灯人，再让兄妹重逢。"
    rules = parse_wish(StartStory(**story))
    assert [(r.subject_id, r.field, r.value, r.locked) for r in rules] == [
        ("守塔人", "fate", "幸存", True),
        ("妹妹", "initial_belief", "他死了", True),
        ("story", "future_goal", "先查清谁是熄灯人，再让兄妹重逢", False),
    ]


async def test_belief_by_character_named_prophet_is_not_a_goal(story):
    story["wish"] = "让守塔人幸存，先知相信他遇难。"
    rules = parse_wish(StartStory(**story))
    assert [(r.subject_id, r.field, r.value, r.locked) for r in rules] == [
        ("守塔人", "fate", "幸存", True),
        ("先知", "initial_belief", "他遇难", True),
    ]


async def test_belief_ending_in_before_is_separate_from_the_following_goal(story):
    story["wish"] = "妹妹相信他死在黎明之前，先让她查明真相。"
    rules = parse_wish(StartStory(**story))
    assert [(r.subject_id, r.field, r.value, r.locked) for r in rules] == [
        ("妹妹", "initial_belief", "他死在黎明之前", True),
        ("story", "future_goal", "先让她查明真相", False),
    ]


@pytest.mark.parametrize("plan", [
    "先说服妹妹相信他遇难，再让兄妹重逢",
    "以后妹妹相信他遇难，再让兄妹重逢",
    "下一章妹妹相信他遇难，再让兄妹重逢",
    "在妹妹相信他还活着之前，先让她收到匿名信",
])
async def test_belief_inside_a_future_plan_is_not_initial_knowledge(story, plan):
    rules = parse_wish(StartStory(**dict(story, wish=plan + "。")))
    assert [(r.subject_id, r.field, r.value, r.locked) for r in rules] == [
        ("story", "future_goal", plan, False),
    ]
