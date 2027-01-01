import asyncio

import pytest
import pytest_asyncio
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from app.api.routes.chapters import _refresh_story_memory_for_chapter
from app.api.routes.character_chat import _load_drama_context
from app.core.database import async_session
from app.core.security import create_token
from app.main import app
from app.models import (
    Chapter, ChapterMemory, ChapterVersion, Character, MemoryEvidenceLink, Project,
    ProjectStoryMemory, ReadingJob, StoryEvent,
)
from app.models.reading import StoryRevision
from app.schemas.reading import StoryPoint
from app.services import reading_jobs
from app.services.ai_service import ai_service
from app.services.reading_context import resolve_context
from app.services.reading_memory import current_memory
from app.services.story_revisions import StoryChange, get_revision, write_revision

pytestmark = pytest.mark.asyncio
LETTER = "妹妹读完信，得知守塔人幸存。"


@pytest_asyncio.fixture
async def client(accounts):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/",
                           headers={"Authorization": f"Bearer {create_token(accounts[0].id)}"}) as http:
        yield http


@pytest_asyncio.fixture
async def story(client, db):
    response = await client.post("canon/stories", json=dict(title="海灯纪", edition="小说版",
                                 wish="让守塔人幸存，妹妹以为守塔人遇难。", request_id="start"))
    assert response.status_code == 200
    project = response.json()["project_id"]
    await db.execute(update(ReadingJob).where(ReadingJob.kind == "lookup").values(status="done"))
    ids = (await db.scalars(select(Chapter.id).where(Chapter.project_id == project)
                            .order_by(Chapter.order_index))).all()
    await db.commit()
    return project, ids


async def save(client, chapter, version, body, **extra):
    response = await client.put(f"chapters/{chapter}", json=dict(
        expected_version=version, content=f"<p>{body}</p>", plain_text=body, **extra))
    assert response.status_code == 200
    return response.json()


async def test_delayed_rebuild_never_overwrites_newer_version(client, db, accounts, story, monkeypatch, isolated_engine):
    project, (first, second, _) = story
    owner = accounts[0].id
    started, resume = asyncio.Event(), asyncio.Event()

    class Provider:
        async def generate_text(self, *, messages, **kwargs):
            assert "旧版" in messages[1]["content"] and "失效备注" not in messages[1]["content"]
            started.set()
            await resume.wait()
            return '{"summary_short":"不应写回"}'

    async def config(*args):
        return dict(provider="openai", model_id="mock", api_key="test", base_url=None)

    monkeypatch.setattr(ai_service, "resolve_runtime_config", config)
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: Provider())
    original = await save(client, first, 0, "最初。", status="done")
    assert original.get("state_version") == 1

    assert await reading_jobs.run_once()
    old = await current_memory(db, owner, project, first)
    assert old.available and old.fact_ids
    old_fact = old.fact_ids[0]
    saved = await save(client, first, 1, LETTER + "旧版。" * 80, notes="失效备注")
    assert saved["revision_id"] != old.revision_id
    pending = await current_memory(db, owner, project, first)
    assert pending.available is False
    checked_out = isolated_engine.pool.checkedout()
    slow = asyncio.create_task(reading_jobs.run_once())
    try:
        await asyncio.wait_for(started.wait(), 5)
        assert isolated_engine.pool.checkedout() == checked_out
        newest = await asyncio.wait_for(save(client, first, 2, "新正文。"), 3)
        assert await reading_jobs.run_once()
    finally:
        resume.set()
        await slow
    async with async_session() as fresh:
        current = await current_memory(fresh, owner, project, first)
        assert current.available and current.revision_id == newest["revision_id"]
        assert old_fact not in current.fact_ids
        assert current.payload["summary_short"] == "新正文。"
        ctx = await resolve_context(fresh, owner, StoryPoint(project_id=project, chapter_id=second))
        assert "新正文。" in ctx.tail and "旧版" not in ctx.tail
        assert "幸存" not in ctx.dialogue["妹妹"]


async def test_missing_stale_and_repeat_save_rollback_and_first_undo(client, db, story, accounts):
    project, (first, second, _) = story
    owner = accounts[0].id
    path = f"chapters/{first}"
    assert (await client.put(path, json={"plain_text": "无版本"})).status_code == 409
    saved = await save(client, first, 0, LETTER, status="done")
    assert (await save(client, first, 1, LETTER))["revision_id"] == saved["revision_id"]
    assert (await client.put(path, json={"expected_version": 0, "plain_text": "覆盖"})).status_code == 409

    first_save = await get_revision(db, owner, project, saved["revision_id"])
    assert first_save.plain_text == LETTER
    baseline = await get_revision(db, owner, project, first_save.previous_id)
    assert not baseline.plain_text and not baseline.content
    with pytest.raises(HTTPException) as denied:
        await get_revision(db, accounts[1].id, project, first_save.id)
    assert denied.value.status_code == 404
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=second))
    assert "幸存" in ctx.dialogue["妹妹"]
    jobs = select(func.count()).select_from(ReadingJob).filter_by(kind="memory")
    async with async_session() as editor:
        await write_revision(editor, owner, StoryChange(project, first, 1, "save", "草稿", "草稿"))
        await editor.rollback()
    assert await db.scalar(jobs) == 1
    later = await write_revision(db, owner, StoryChange(project, second, 1, "accept", "后文", "后文"))
    undo = await write_revision(db, owner, StoryChange(project, first, later.state_version, "undo"))
    await db.commit()
    assert undo.state_version == 3 and await db.scalar(jobs) == 3
    assert (await get_revision(db, owner, project, first_save.id)).plain_text == LETTER
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=first))
    assert ctx.stamp.chapter_revision_id == undo.revision_id and not ctx.tail
    assert (await db.get(Chapter, first)).status == "draft"
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=second))
    assert ctx.tail == "后文" and "幸存" not in ctx.dialogue["妹妹"]
    assert await db.scalar(select(ChapterVersion.plain_text).filter_by(chapter_id=first)) == LETTER


async def test_manual_unknown_sources_graph_and_deletion(client, db, accounts, story):
    project, (first, second, _) = story
    owner = accounts[0].id
    original = ChapterMemory(project_id=project, chapter_id=first, summary_short="来源不明",
                             key_events=[{"title": "手写事件"}])
    graph = StoryEvent(project_id=project, chapter_id=first, title="图谱原件")
    story_memory = ProjectStoryMemory(project_id=project, global_plot_summary="无来源")
    db.add_all([original, graph, story_memory])
    await db.flush()
    evidence = MemoryEvidenceLink(memory_kind="chapter_memory", memory_owner_id=original.id,
                                  source_chapter_id=first, source_excerpt="越界", source_offset_start=999)
    db.add(evidence)
    await db.commit()
    await save(client, first, 0, "🌊灯灭了。", status="done")

    await _refresh_story_memory_for_chapter(db, await db.get(Chapter, first), raise_on_error=True)
    assert (await db.get(ChapterMemory, original.id, populate_existing=True)).summary_short == "来源不明"
    assert await db.scalar(select(StoryEvent.id).filter_by(title="图谱原件")) == graph.id
    path = f"chapters/{first}/memory"
    response = await client.put(path, json=dict(summary_short="手工摘要", expected_version=1))
    assert response.status_code == 200
    assert response.json().get("state_version") == 2
    assert (await client.post(path + "/refresh?expected_version=2")).status_code == 202

    while await reading_jobs.run_once():
        pass
    current = await current_memory(db, owner, project, first)
    assert current.payload["summary_short"] == "🌊灯灭了。"
    assert current.chunks[0]["start_offset"] == 0 and current.chunks[0]["end_offset"] == 5
    manual = (await client.get(path)).json()
    assert manual["summary_short"] == "手工摘要" and manual["key_events"] == [{"title": "手写事件"}]
    assert (await db.get(ProjectStoryMemory, story_memory.id, populate_existing=True)).global_plot_summary == "无来源"
    assert (await db.get(MemoryEvidenceLink, evidence.id, populate_existing=True)).source_offset_start == 999
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=second))
    assert ctx.tail == "🌊灯灭了。"
    assert (await client.delete(f"chapters/{first}?expected_version=3")).status_code == 200
    assert await reading_jobs.run_once()
    assert await db.scalar(select(StoryEvent.id).filter_by(title="图谱原件")) == graph.id
    archive = await db.scalar(select(StoryRevision.archive).filter_by(chapter_id=first, operation="delete"))
    assert archive["memory"]["summary_short"] == "手工摘要"
    assert archive["evidence"][0]["source_excerpt"] == "越界"
    assert graph.id in str(archive["graph"])
    before = await db.scalar(select(StoryRevision.archive).filter_by(chapter_id=first, operation="manual"))
    assert before["memory"]["summary_short"] == "来源不明" and before["memory"]["id"] == original.id
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=second))
    assert not ctx.tail and not (await current_memory(db, owner, project, second)).available


async def test_bound_batch_reorder_and_recovered_job(client, db, accounts, story):
    project, (first, second, third) = story
    owner = accounts[0].id
    await save(client, first, 0, LETTER, status="done")
    await save(client, second, 1, "不应被当作已采纳。", status="draft")
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=third))
    assert ctx.tail == LETTER
    endpoint = f"chapters/reorder/{project}?expected_version=2"
    response = await client.put(endpoint, json=[dict(id=cid, order_index=i)
                                for i, cid in enumerate((third, second, first), 1)])
    assert response.status_code == 200 and response.json()[0].get("state_version") == 3
    ctx = await resolve_context(db, owner, StoryPoint(project_id=project, chapter_id=third))
    assert not ctx.tail
    bulk = f"projects/{project}/ai-assistant/apply-chapters"
    data = dict(chapters=[dict(title="甲"), dict(title="乙")])
    assert (await client.post(bulk + "?expected_version=2", json=data)).status_code == 409
    created = (await client.post(bulk + "?expected_version=3", json=data)).json()["created_chapters"]
    assert len(created) == 2 and all(ch["state_version"] == 4 for ch in created)
    new = await client.post("chapters/", json=dict(project_id=project, title="丙", expected_version=4,
                                                    content="🌊", plain_text="🌊"))
    assert new.status_code == 200 and new.json()["state_version"] == 5
    assert await db.scalar(select(func.count()).select_from(ReadingJob).filter_by(kind="memory")) == 5
    for _ in range(4):
        assert await reading_jobs.run_once()
    lost = await reading_jobs.claim()
    assert lost and lost.status == "running"
    await db.execute(update(ReadingJob).where(ReadingJob.id == lost.id).values(lease_until=func.now()))
    await db.commit()
    assert await reading_jobs.run_once()

    assert (await current_memory(db, owner, project, first)).available
    assert not (await current_memory(db, owner, project, second)).available
    assert (await db.get(ReadingJob, lost.id)).attempts == 2


async def test_drama_guard_and_legacy_refresh(client, db, accounts, story):
    owner = accounts[0].id
    project, _ = story
    legacy = Project(title="旧文", owner_id=owner, chapters=[Chapter(title="旧章")])
    foreign = Project(title="别人的故事", owner_id=accounts[1].id)
    card = Character(name="妹妹", owner_id=owner)
    db.add_all([legacy, foreign, card])
    await db.commit()
    assert await _load_drama_context(db, character=card, project_id=project) is None
    response = await client.post(f"characters/{card.id}/chat-sessions", json=dict(project_id=foreign.id))
    assert response.status_code == 404
    with pytest.raises(HTTPException) as denied:
        await _load_drama_context(db, character=card, project_id=foreign.id)
    assert denied.value.status_code == 404
    chapter_id = legacy.chapters[0].id
    response = await client.put(f"chapters/{chapter_id}", json={"plain_text": "原项目旧流程。"})
    assert response.status_code == 200
    assert (await client.get(f"chapters/{chapter_id}/memory")).json()["summary_short"] == "原项目旧流程。"
    assert await db.scalar(select(ProjectStoryMemory.id).filter_by(project_id=legacy.id))
    assert await db.scalar(select(ReadingJob.id).filter_by(kind="memory")) is None


async def test_project_detail_includes_version_even_without_chapters(client, story):
    project, ids = story
    path = f"projects/{project}"
    assert (await client.get(path)).json().get("state_version") == 0
    for version, cid in enumerate(ids):
        assert (await client.delete(f"chapters/{cid}?expected_version={version}")).status_code == 200
    detail = (await client.get(path)).json()
    assert detail["state_version"] == 3 and not detail["chapters"]


async def test_valid_prefix_survives_appends_but_not_upstream_edits_or_withdrawals(
    client, db, accounts, story, monkeypatch
):
    project, (first, second, third) = story
    owner = accounts[0].id
    preview = (await client.post("canon/imports", json=dict(project_id=project, text="守塔人失踪。"))).json()

    async def config(*args):
        return dict(provider="openai", model_id="mock", api_key="test", base_url=None)

    class Provider:
        async def generate_text(self, *, messages, **kwargs):
            return '{"summary_short":"只属于旧上文的抽取"}'

    monkeypatch.setattr(ai_service, "resolve_runtime_config", config)
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: Provider())
    await save(client, first, 0, "前文。", status="done")
    await save(client, second, 1, "长章。" * 80, status="done")
    assert await reading_jobs.run_once() and await reading_jobs.run_once()
    path = f"chapters/{second}/memory"
    assert (await client.get(path)).json()["summary_short"] == "只属于旧上文的抽取"
    await save(client, third, 2, "下一章。", status="done")
    assert await reading_jobs.run_once()
    assert (await client.get(path)).json()["summary_short"] == "只属于旧上文的抽取"
    await save(client, first, 3, "改写前文。")
    assert await reading_jobs.run_once()
    current = await current_memory(db, owner, project, second)
    assert current.available and "旧上文" not in str(current.payload)
    assert (await client.post(f"canon/sources/{preview['import_id']}/revoke")).status_code == 200
    assert not (await current_memory(db, owner, project, second)).available


async def test_concurrent_editor_versions_and_original_offsets(client, db, accounts, story):
    project, (first, _, _) = story
    path = f"chapters/{first}"
    bodies = ["  🌊海灯。\n\n 青石。\n", "\n 月色。  日出。 "]
    responses = await asyncio.gather(*(client.put(path, json=dict(
        expected_version=0, status="done", content=body, plain_text=body)) for body in bodies))
    assert sorted(r.status_code for r in responses) == [200, 409]
    saved = (await client.get(path)).json()
    assert saved["plain_text"] in bodies
    assert saved["state_version"] == 1 and saved["word_count"] == len(saved["plain_text"])
    assert await reading_jobs.run_once()
    current = await current_memory(db, accounts[0].id, project, first)
    assert current.chunks
    for chunk in current.chunks:
        assert saved["plain_text"][chunk["start_offset"]:chunk["end_offset"]] == chunk["content"]
    manual = path + "/memory"
    for version in (1, 2):
        result = await client.put(manual, json=dict(expected_version=version, summary_short="相同手写。"))
        assert result.json()["state_version"] == 2


async def test_unavailable_model_still_builds_from_saved_text(client, db, accounts, story, monkeypatch):
    project, (first, _, _) = story

    class Provider:
        async def generate_text(self, **kwargs):
            raise RuntimeError("provider unavailable")

    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: Provider())
    await save(client, first, 0, "保留正文。" * 60, status="done")
    assert await reading_jobs.run_once()
    current = await current_memory(db, accounts[0].id, project, first)
    assert current.payload["summary_short"].startswith("保留正文。")


async def test_reorder_mid_context_is_discarded_before_provider(client, story, db, monkeypatch):
    from app.services import reading_context

    project, (first, second, third) = story
    await save(client, third, 0, "不可混入的原第三章。", status="done")
    await save(client, second, 1, "原第二章。" * 50, status="done")
    assert await reading_jobs.run_once()
    epoch = reading_context.source_epoch
    sent = []

    async def interleave(*args):
        result = await epoch(*args)
        monkeypatch.setattr(reading_context, "source_epoch", epoch)
        response = await client.put(f"chapters/reorder/{project}?expected_version=2", json=[
            dict(id=cid, order_index=i) for i, cid in enumerate((third, first, second), 1)])
        assert response.status_code == 200
        return result

    class Provider:
        async def generate_text(self, *, messages, **kwargs):
            sent.append(messages)
            return "{}"

    monkeypatch.setattr(reading_context, "source_epoch", interleave)
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: Provider())
    assert await reading_jobs.run_once()
    assert sent == []
    assert (await client.get(f"chapters/{second}")).json()["order_index"] == 3
    result = await db.scalar(select(ReadingJob.result).filter_by(kind="memory", key=f"{project}:2"))
    assert result == {"obsolete": True}


async def test_order_collisions_and_invalid_single_edits_do_not_change_story(client, story, db):
    project, (first, _, _) = story
    created = await client.post("chapters/", json=dict(project_id=project, title="冲突章", expected_version=0,
                                                       order_index=2))
    assert created.status_code == 422
    for position in (2, None, 0):
        edited = await client.put(f"chapters/{first}", json=dict(expected_version=0, order_index=position))
        assert edited.status_code == 422
    assert await db.scalar(select(ReadingJob.id).filter_by(kind="memory")) is None
    edited = await client.put(f"chapters/{first}", json=dict(expected_version=0, order_index=4))
    assert edited.status_code == 200 and edited.json()["state_version"] == 1


async def test_empty_memory_patch_and_equivalent_clear_are_harmless(client, story, db):
    _, (first, _, _) = story
    path = f"chapters/{first}/memory"
    await save(client, first, 0, "仍有正文。", status="done")
    assert await reading_jobs.run_once()
    assert (await client.put(path, json=dict(expected_version=1))).status_code == 422
    assert (await client.get(path)).json()["summary_short"] == "仍有正文。"
    assert await db.scalar(select(ChapterMemory.id)) is None
    assert (await client.put(path, json=dict(expected_version=1, key_events=[{"title": "塔灯"}]))).status_code == 200
    for version in (2, 3):
        cleared = await client.put(path, json=dict(expected_version=version, key_events=None))
        assert cleared.json()["state_version"] == 3 and cleared.json()["key_events"] == []
    assert await db.scalar(select(func.count()).select_from(ReadingJob).filter_by(kind="memory")) == 3
    assert await db.scalar(select(func.count()).select_from(StoryRevision).filter_by(operation="manual")) == 1


async def test_noop_does_not_materialize_a_baseline_or_change_stamp(client, story, accounts, db):
    project, ids = story
    first = ids[0]
    point = StoryPoint(project_id=project, chapter_id=first)
    before = await resolve_context(db, accounts[0].id, point)
    assert (await client.put(f"chapters/{first}", json=dict(expected_version=0))).status_code == 200
    unchanged = await client.put(f"chapters/reorder/{project}?expected_version=0", json=[
        dict(id=cid, order_index=i) for i, cid in enumerate(ids, 1)])
    assert unchanged.status_code == 200
    assert (await resolve_context(db, accounts[0].id, point)).stamp == before.stamp
    assert await db.scalar(select(StoryRevision.id)) is None
    assert await db.scalar(select(ReadingJob.id).filter_by(kind="memory")) is None
