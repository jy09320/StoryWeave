import json

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.security import create_token
from app.main import app
from app.models.project import (
    Chapter, ChapterMemory, ChapterVersion, Character, ProjectCharacter, ProjectStoryMemory,
)
from app.services.ai_service import ai_service
from app.services.canon_ingest import ingest_hits
from app.services.canon_sources import SourceHit
from tests.fixtures.haiden_source import passage

pytestmark = pytest.mark.asyncio
PREFIX = "夜潮拍打石阶。妹妹攥着信封。🌊"
LETTER = "妹妹读完信，得知守塔人幸存。"
TEXT = PREFIX + LETTER + "光标后秘密。"


def auth(user):
    return {"Authorization": f"Bearer {create_token(user.id)}"}


@pytest_asyncio.fixture
async def client(accounts, monkeypatch):
    # sse-starlette otherwise reuses an asyncio event from another test loop.
    monkeypatch.setattr("sse_starlette.sse.AppStatus.should_exit_event", None)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/",
                           headers=auth(accounts[0])) as http:
        yield http


@pytest_asyncio.fixture
async def stories(client, db, accounts, haiden):
    async def start(key, **kwargs):
        resp = await client.post("canon/stories", json=dict(title="海灯纪", edition="小说版",
                                                           request_id=key, **kwargs))
        assert resp.status_code == 200
        return resp.json()

    seed = await start("seed", wish="让守塔人幸存")
    hits = [
        SourceHit(**passage(), knowers=["novel:sister"]),
        SourceHit(**passage("熄灯人就是渡船人。", "熄灯人", "extinguisher", 9)),
        SourceHit(**passage("妹妹口吻：说话简短。", "妹妹", "sister", 0), knowers=["novel:sister"]),
        SourceHit(**passage("灯匠失踪。", "灯匠", "artisan", 1), valid_until=2),
    ]
    previews = await ingest_hits(db, accounts[0].id, seed["revision_id"], hits)
    await db.commit()
    revision = previews[0].candidate_revision_id
    assert (await client.post(f"canon/revisions/{revision}/confirm")).status_code == 200
    a = await start("A", canon_cutoff=3, **haiden["stories"]["A"])
    b = await start("B", canon_cutoff=3, wish="先写调查")
    chapter = await db.get(Chapter, a["chapter_id"])
    chapter.plain_text = chapter.content = TEXT
    chapter.summary = "守塔人遇难，失效摘要"
    chapter.notes = "失效备注"
    card = Character(owner_id=accounts[0].id, name="守塔人", alias="全局别名", description="全局同名卡")
    db.add(card)
    await db.flush()
    db.add_all([
        ProjectCharacter(project_id=a["project_id"], character_id=card.id),
        ChapterVersion(chapter_id=chapter.id, content="撤销正文", plain_text="撤销正文"),
        ChapterMemory(project_id=a["project_id"], chapter_id=chapter.id, summary_short="过期记忆"),
        ProjectStoryMemory(project_id=a["project_id"], global_plot_summary="失效主线"),
        Chapter(project_id=a["project_id"], order_index=chapter.order_index + 1, title="下章",
                plain_text="未来章节"),
    ])
    await db.commit()
    return a, b, [preview.evidence[0] for preview in previews]


@pytest.fixture
def messages(monkeypatch, request, stories):
    calls = []

    class Provider:
        async def generate_text(self, *, messages, **kwargs):
            calls.append(messages)
            if "检查器" in messages[0]["content"]:
                if getattr(request, "param", None) == "revise":
                    voice = stories[2][2]
                    return json.dumps({"character_conflicts": [{"issue": "语气偏差", "evidence": voice.fact_id}]})
                return json.dumps({"severity": "high", "summary": "凭印象OOC",
                                   "character_conflicts": [{"issue": "性格不符", "evidence": "猜测"}]})
            if "修订" in messages[0]["content"]:
                return "妹妹将信封塞进怀里。"
            return "{}"

        async def generate_stream(self, *, messages, **kwargs):
            calls.append(messages)
            yield "妹妹的指尖滑过信封边缘。"

    async def config(*args):
        return dict(provider="openai", model_id="mock", api_key="test", base_url=None)

    monkeypatch.setattr(ai_service, "resolve_runtime_config", config)
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: Provider())
    return calls


def params(story, **kwargs):
    return dict(project_id=story["project_id"], chapter_id=story["chapter_id"], **kwargs)


def assert_clean(text):
    for word in ("守塔人遇难", "渡船人", "光标后秘密", "读完信", "全局同名卡", "全局别名", "撤销正文",
                 "过期记忆", "失效主线", "失效摘要", "失效备注", "未来章节", "灯匠失踪"):
        assert word not in text


async def test_survivor_is_unknown_and_future_is_hidden(client, db, stories, accounts, messages):
    first, second, (death, spoiler, voice, expired) = stories
    payload = params(first, text=TEXT, cursor=len(PREFIX))
    resp = await client.post("ai/generate-once", json=payload)
    assert resp.status_code == 200 and len(messages) == 1
    direct = str(messages[0])
    assert "守塔人遇难" not in direct
    assert "幸存" in direct and "攥着信封" in direct
    assert_clean(direct)

    from app.schemas.reading import StoryPoint
    from app.services.reading_context import resolve_context

    before = StoryPoint(**params(first, cursor=len(PREFIX)))
    a = await resolve_context(db, accounts[0].id, before)
    direct_facts = json.loads(messages[0][1]["content"].splitlines()[-1])["依据"]
    assert [fact["id"] for fact in direct_facts] == a.fact_ids
    assert [eid for fact in direct_facts for eid in fact["evidence_ids"]] == a.evidence_ids
    b = await resolve_context(db, accounts[0].id, StoryPoint(**params(second)))
    assert a.world["novel:keeper"] == "幸存"
    assert b.world["novel:keeper"] == "遇难"
    assert "幸存" not in str(a.dialogue["novel:sister"])
    assert "他遇难" in str(a.dialogue["novel:sister"])
    assert "说话简短" in str(a.dialogue["novel:sister"])
    assert "重逢" in str(a.constraints) and "重逢" not in str(a.world)
    assert death.fact_id in b.fact_ids and death.fact_id not in a.fact_ids
    assert voice.id in a.evidence_ids
    assert {death.fact_id, spoiler.fact_id, expired.fact_id} <= a.excluded_reasons.keys()
    after = await resolve_context(db, accounts[0].id, before.model_copy(update={"cursor": len(PREFIX + LETTER)}))
    assert "幸存" in str(after.dialogue["novel:sister"])
    assert "他遇难" not in str(after.dialogue["novel:sister"])

    for path in ["context-preview", "retrieval-preview", "continuation/debug", "generate"]:
        resp = await client.post("ai/" + path, json=payload)
        assert resp.status_code == 200
        if path != "generate":
            meta = resp.json()["metadata"]
            assert meta["fact_ids"] == a.fact_ids
            assert meta["evidence_ids"] == a.evidence_ids
            assert_clean(str(resp.json()))
        if path == "continuation/debug":
            report = resp.json()["continuity_report"]
            assert not report["character_conflicts"] and "凭印象" not in report["summary"]
    assert len(messages) >= 5
    for call in messages:
        assert_clean(str(call))
        assert voice.fact_id in str(call) and "幸存" in str(call)

    messages.clear()
    resp = await client.post("ai/continuation/debug", json={**payload, "pov_id": "novel:sister"})
    assert resp.status_code == 200 and len(messages) >= 3
    for call in messages:
        assert_clean(str(call))
        assert "幸存" not in str(call) and "他遇难" in str(call)


async def test_bound_memory_and_history_require_filtered_evidence(client, db, accounts, stories, messages):
    from app.services.chapter_memory_service import chapter_memory_service
    from app.services.run_store import run_store

    first, second, (_, _, voice, _) = stories
    chapter = await db.get(Chapter, first["chapter_id"])
    chapter.plain_text = chapter.content = PREFIX * 24
    await db.commit()
    memory = await chapter_memory_service.refresh_for_chapter(db, chapter_id=chapter.id)
    assert_clean(memory.summary_short + memory.summary_long)
    assert len(messages) == 1
    assert_clean(str(messages[0]))
    assert voice.fact_id in str(messages[0]) and "幸存" in str(messages[0])
    run = await run_store.create(**params(first), owner_id=accounts[0].id, instruction="续写")
    for path in ["result", "stream"]:
        resp = await client.get(f"ai/continuation/{path}/{run}", headers=auth(accounts[1]))
        assert resp.status_code == 404
    for payload, owner in [(params(first), accounts[1]), (params(first), accounts[0])]:
        if owner == accounts[0]:
            payload["chapter_id"] = second["chapter_id"]
        resp = await client.post("ai/generate-once", json={**payload, "text": ""}, headers=auth(owner))
        assert resp.status_code == 404
    assert len(messages) == 1


async def test_stamps_cutoff_budget_and_rules(client, db, accounts, stories, monkeypatch):
    from app.models.canon import ProjectBinding, ProjectRule
    from app.schemas.reading import StoryPoint
    from app.services import reading_context as reading

    first, second, (death, spoiler, voice, _) = stories
    point = StoryPoint(**params(first))
    owner = accounts[0].id
    baseline = await reading.resolve_context(db, owner, point)
    binding = await db.get(ProjectBinding, first["project_id"])
    binding.canon_cutoff = 9
    binding.state_version += 1
    chapter = await db.get(Chapter, point.chapter_id)
    chapter.plain_text = chapter.content = PREFIX
    await db.commit()
    changed = await reading.resolve_context(db, owner, point)
    assert spoiler.fact_id not in changed.fact_ids
    assert changed.stamp.chapter_revision_id != baseline.stamp.chapter_revision_id
    assert changed.stamp.state_version == baseline.stamp.state_version + 1
    assert changed.stamp.revision_id == first["revision_id"]
    assert "幸存" not in str(changed.dialogue["novel:sister"])
    with monkeypatch.context() as m:
        m.setattr(reading, "CONTEXT_CHARS", 20)
        small = await reading.resolve_context(db, owner, point)
        assert small.world["novel:keeper"] == "幸存"
        assert small.excluded_reasons[voice.fact_id] == "budget"
        assert voice.id not in small.evidence_ids
    assert (await client.post(f"canon/sources/{voice.source_id}/revoke")).status_code == 200
    revoked = await reading.resolve_context(db, owner, point)
    assert revoked.stamp.source_epoch == changed.stamp.source_epoch + 1
    assert voice.fact_id not in revoked.fact_ids
    binding = await db.get(ProjectBinding, second["project_id"])
    binding.canon_cutoff = 0
    db.add(ProjectRule(project_id=second["project_id"], subject_id="让妹妹以为守塔人",
                       field="fate", value="幸存", locked=True))
    await db.commit()
    basic = await reading.resolve_context(db, owner, StoryPoint(**params(second)))
    assert death.fact_id not in basic.fact_ids and "幸存" not in str(basic.world)


async def test_applied_imports_and_earlier_chapters(client, db, accounts, stories):
    from app.schemas.reading import StoryPoint
    from app.services.reading_context import resolve_context

    first, second, _ = stories
    resp = await client.post("canon/imports", json=dict(project_id=first["project_id"],
                                                       text="巡夜人口吻：慢声细语。"))
    item, = resp.json()["evidence"]
    assert (await client.post("canon/imports/" + resp.json()["import_id"] + "/apply")).status_code == 200
    chapter = await db.get(Chapter, first["chapter_id"])
    older = Chapter(project_id=first["project_id"], title="前章", order_index=chapter.order_index - 1,
                    plain_text=LETTER, status="accepted")
    db.add(older)
    await db.commit()
    point = StoryPoint(**params(first, cursor=0))
    owner = accounts[0].id
    ctx = await resolve_context(db, owner, point)
    assert "幸存" in str(ctx.dialogue["novel:sister"])
    assert "慢声细语" in str(ctx.world) and item["id"] in ctx.evidence_ids
    other = await resolve_context(db, owner, StoryPoint(**params(second)))
    assert "慢声细语" not in str(other.world)
    assert (await client.post(f"canon/sources/{item['source_id']}/revoke")).status_code == 200
    older.plain_text = "妹妹没有得知守塔人幸存。"
    await db.commit()
    ctx = await resolve_context(db, owner, point)
    assert "慢声细语" not in str(ctx.world) and "幸存" not in str(ctx.dialogue["novel:sister"])


async def test_pov_does_not_learn_from_other_characters_or_rejected_text(client, db, stories, messages):
    first, _, _ = stories
    chapter = await db.get(Chapter, first["chapter_id"])
    chapter.plain_text = "信使确认守塔人幸存。妹妹仍在等信。"
    await db.commit()
    payload = params(first, text="被拒段落", pov_id="novel:sister")
    resp = await client.post("ai/generate-once", json=payload)
    assert resp.status_code == 200
    prompt = str(messages[0])
    assert "幸存" not in prompt and "被拒段落" not in prompt
    assert "他遇难" in prompt and "妹妹仍在等信" in prompt


@pytest.mark.parametrize("belief", ["阿青遇难", "守塔人遇难了", "阿青遇难了"])
async def test_zero_progress_does_not_disclose_undated_plot_or_overwrite_rules(db, accounts, client, stories, belief):
    from app.schemas.reading import StoryPoint
    from app.services.reading_context import resolve_context

    _, second, _ = stories
    hits = [
        SourceHit(**passage("船夫就是幕后主使。", "船夫", "boatman", 0)),
        SourceHit(**passage("守塔人别名：阿青。", "守塔人", "keeper", 0)),
    ]
    previews = await ingest_hits(db, accounts[0].id, second["revision_id"], hits)
    await db.commit()
    rev = previews[0].candidate_revision_id
    assert (await client.post(f"canon/revisions/{rev}/confirm")).status_code == 200
    resp = await client.post("canon/stories", json=dict(title="海灯纪", edition="小说版", revision_id=rev,
                                                         request_id="zero", wish=f"让阿青幸存，妹妹以为{belief}。"))
    ctx = await resolve_context(db, accounts[0].id, StoryPoint(**params(resp.json())))
    assert "幕后主使" not in str(ctx.world) and "遇难" not in str(ctx.world)
    assert ctx.world["novel:keeper"] == "幸存"
    assert belief in ctx.dialogue["novel:sister"]
    chapter = await db.get(Chapter, ctx.point.chapter_id)
    chapter.plain_text = chapter.content = LETTER
    await db.commit()
    learned = await resolve_context(db, accounts[0].id, StoryPoint(**params(resp.json())))
    assert "幸存" in learned.dialogue["novel:sister"]
    assert belief not in learned.dialogue["novel:sister"]


@pytest.mark.parametrize("messages", ["revise"], indirect=True)
async def test_reviser_and_recheck_share_visible_citations(client, stories, messages):
    first, _, (_, _, voice, _) = stories
    resp = await client.post("ai/continuation/debug", json=params(first, text=TEXT, cursor=len(PREFIX)))
    assert resp.status_code == 200
    assert len(messages) == 5
    assert sum("检查器" in call[0]["content"] for call in messages) == 2
    assert resp.json()["continuity_report"]["character_conflicts"][0]["evidence"] == voice.fact_id
    for call in messages:
        assert voice.id in str(call) and "幸存" in str(call)
        assert_clean(str(call))


@pytest.mark.parametrize("withdraw", [0, 1])
async def test_same_fate_preserves_each_witness_until_source_revoked(client, db, accounts, stories, withdraw):
    from app.schemas.reading import StoryPoint
    from app.services.reading_context import resolve_context

    _, second, (death, _, _, _) = stories
    owner = accounts[0].id
    hit = SourceHit(**passage(version="2"), knowers=["novel:messenger"], valid_until=5)
    preview, = await ingest_hits(db, owner, second["revision_id"], [hit])
    await db.commit()
    other, = preview.evidence
    assert other.fact_id != death.fact_id
    rev = preview.candidate_revision_id
    assert (await client.post(f"canon/revisions/{rev}/confirm")).status_code == 200
    assert (await client.post(f"canon/stories/{second['project_id']}/switch",
                              json=dict(revision_id=rev, expected_version=0))).status_code == 200
    point = StoryPoint(**params(second))
    ctx = await resolve_context(db, owner, point)
    assert ctx.world["novel:keeper"] == "遇难"
    assert "遇难" in ctx.dialogue.get("novel:sister", [])
    assert "遇难" in ctx.dialogue.get("novel:messenger", [])
    assert {death.fact_id, other.fact_id} <= set(ctx.fact_ids)
    assert {death.id, other.id} <= set(ctx.evidence_ids)

    removed, kept = ((death, other), (other, death))[withdraw]
    assert (await client.post(f"canon/sources/{removed.source_id}/revoke")).status_code == 200
    ctx = await resolve_context(db, owner, point)
    assert ctx.world["novel:keeper"] == "遇难"
    assert "遇难" in ctx.dialogue[kept.knowers[0]]
    assert "遇难" not in ctx.dialogue.get(removed.knowers[0], [])
    assert kept.fact_id in ctx.fact_ids and removed.fact_id not in ctx.fact_ids
    assert kept.id in ctx.evidence_ids and removed.id not in ctx.evidence_ids


async def test_separate_goals_preserve_wish_order_independent_of_generated_ids(db, client, accounts):
    from sqlalchemy import event

    from app.models.canon import ProjectRule
    from app.schemas.reading import StoryPoint
    from app.services.reading_context import resolve_context

    # Force two goals created in one clock tick to receive reverse-sorted suffixes.
    ids = iter(["0" * 25 + "2", "0" * 25 + "1"])

    def reverse_order(mapper, connection, rule):
        if rule.field == "future_goal":
            rule.id = next(ids)

    event.listen(ProjectRule, "before_insert", reverse_order)
    try:
        resp = await client.post("canon/stories", json=dict(title="海灯纪", edition="小说版", request_id="ordered",
                                                             wish="先查清谁是熄灯人。最后让兄妹重逢。"))
    finally:
        event.remove(ProjectRule, "before_insert", reverse_order)
    assert resp.status_code == 200
    ctx = await resolve_context(db, accounts[0].id, StoryPoint(**params(resp.json())))
    assert ctx.constraints == ["先查清谁是熄灯人", "最后让兄妹重逢"]


async def test_withdrawal_while_resolving_invalidates_evidence(client, db, accounts, stories, monkeypatch):
    from fastapi import HTTPException
    from app.schemas.reading import StoryPoint
    from app.services import reading_context

    story, _, (_, _, voice, _) = stories
    evidence = reading_context._evidence

    async def withdraw_after_read(*args):
        rows = await evidence(*args)
        assert (await client.post(f"canon/sources/{voice.source_id}/revoke")).status_code == 200
        return rows

    monkeypatch.setattr(reading_context, "_evidence", withdraw_after_read)
    with pytest.raises(HTTPException) as stale:
        await reading_context.resolve_context(db, accounts[0].id, StoryPoint(**params(story)))
    assert stale.value.status_code == 409 and stale.value.detail["code"] == "stale_context"


async def test_asset_filters_outbound_and_project_isolation(client, db, accounts, stories, messages):
    from app.schemas.reading import StoryPoint
    from app.services.reading_context import resolve_context
    from tests.test_card_import import asset_post

    a, b, _ = stories
    pid = a["project_id"]
    entries = [
        dict(keys=["海潮", "夜潮"], secondary_keys=["石阶"], content="私设暗礁"),
        dict(keys=["夜潮"], secondary_keys=["明灯"], content="次键未中"),
        dict(keys=["光标后秘密"], content="越界暗号"),
        dict(keys=["私设暗礁"], content="递归触发"),
        dict(constant=True, content="未来私设"), dict(constant=True, content="仅限守塔人"),
        dict(constant=True, content="未授权资料"), dict(constant=True, content="剧透私设"),
        dict(constant=True, content="私设暗礁"),
    ]
    raw = {"entries": entries}
    preview = (await asset_post(client, raw, pid)).json()
    paths = [item["path"] for item in preview["items"]]
    visibility = {p: {"audience": "everyone"} for p in paths}
    visibility[paths[4]]["from_chapter"] = 2
    visibility[paths[5]] = {"audience": "named", "knowers": ["守塔人"]}
    visibility.pop(paths[6])
    visibility[paths[7]]["canon_from"] = 9
    sel = dict(request_id="book", expected_version=preview["state_version"], paths=paths,
               digest=preview["digest"], visibility=visibility)
    assert (await asset_post(client, raw, pid, sel, apply=True, headers=auth(accounts[1]))).status_code == 404
    assert (await asset_post(client, raw, pid, {**sel, "expected_version": 20}, apply=True)).status_code == 409
    assert (await asset_post(client, raw, pid, sel, apply=True)).status_code == 422
    sel["acknowledge_conflicts"] = True
    response = await asset_post(client, raw, pid, sel, apply=True)
    assert response.status_code == 200
    assert (await asset_post(client, raw, pid, sel, apply=True)).json() == response.json()
    pos = params(a, cursor=len(PREFIX), pov_id="妹妹")
    ctx = await resolve_context(db, accounts[0].id, StoryPoint(**pos))
    assert len(ctx.assets) == 1 and ctx.assets[0].path == paths[0]
    assert {"keyword", "secondary", "future", "unknown", "manual", "duplicate"} <= set(ctx.excluded_reasons.values())
    assert (await client.post("ai/generate-once", json={**pos, "text": TEXT})).status_code == 200
    prompt = str(messages[-1])
    assert "私设暗礁" in prompt and all(item["content"] not in prompt for item in entries[1:-1])
    assert (await client.post("ai/generate-once", json=params(b, text=""))).status_code == 200
    assert "私设暗礁" not in str(messages[-1])
    assert (await client.get("canon/assets", params={"project_id": pid}, headers=auth(accounts[1]))).status_code == 404
    assert not (await client.get("canon/assets", params={"project_id": b["project_id"]})).json()
    asset_id = response.json()["asset_id"]
    assert (await client.delete("canon/assets/" + asset_id, params={
        "project_id": pid, "expected_version": response.json()["state_version"]})).status_code == 200
    assert not (await resolve_context(db, accounts[0].id, StoryPoint(**pos))).assets


@pytest.mark.parametrize("messages", ["revise"], indirect=True)
async def test_filtered_assets_shared_with_revision_and_memory(client, stories, db, accounts, messages):
    from app.services.reading_memory import _extract
    from app.services.reading_context import resolve_context
    from app.schemas.reading import StoryPoint
    from tests.test_card_import import asset_post

    a = stories[0]
    pid = a["project_id"]
    raw = {"entries": [{"key": ["石阶"], "content": "雾港锚链"},
                       {"key": ["读完信"], "content": "密信暗号"}]}
    preview = (await asset_post(client, raw, pid)).json()
    paths = [item["path"] for item in preview["items"]]
    selection = dict(request_id="pipeline", expected_version=preview["state_version"], paths=paths,
                     digest=preview["digest"], visibility={p: {"audience": "everyone", "locked": True} for p in paths})
    assert (await asset_post(client, raw, pid, selection, apply=True)).status_code == 200
    pos = params(a, cursor=len(PREFIX))
    result = await client.post("ai/continuation/debug", json={**pos, "text": TEXT})
    assert result.status_code == 200 and len(messages) == 5
    ctx = await resolve_context(db, accounts[0].id, StoryPoint(**pos))
    assert ctx.assets[0].locked and ctx.assets[0].id not in ctx.fact_ids
    await _extract(await ai_service.resolve_runtime_config(), ctx, PREFIX)
    assert len(messages) == 6
    for call in messages:
        assert "雾港锚链" in str(call) and "密信暗号" not in str(call)
        assert "雾港锚链" not in call[0]["content"]
