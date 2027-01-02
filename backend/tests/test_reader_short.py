"""Short stories use the checked reader and the ordinary T8 draft/revision protocol."""
import asyncio

import pytest
from sqlalchemy import func, select, update

from app.models import Chapter, ReadingJob
from app.models.reading import ReadingMemory, ReadingRun, StoryRevision
from app.services import reading_jobs
from tests.test_card_import import asset_post, card
from tests.test_reader_actions import action, post
from tests.test_reader_stream import client, events, params, provider, reader, start, stories

pytestmark = pytest.mark.asyncio
WISH = "停电的海岛上，妹妹用一盏纸灯向哥哥道歉。"
LINES = ["妹妹把道歉信折作一盏纸灯。", "风来时，哥哥伸手挡住了火苗。", "她展开纸灯。信的背面是他的回信。"]
END = "【全文完】"


async def short_story(client, stories):
    data = dict(title="海灯纪", edition="小说版", wish=WISH, canon_cutoff=3,
                revision_id=stories[0]["revision_id"], request_id="single", mode="short")
    result = await client.post("canon/stories", json=data)
    assert result.status_code == 200, result.text
    assert result.json()["mode"] == "short"
    assert (await client.post("canon/stories", json=data)).json() == result.json()
    assert (await client.post("canon/stories", json={**data, "mode": "serial"})).status_code == 409
    return result.json()


async def test_old_serial_replay_and_mode_conflict(client, db, reader, provider):
    path = await start(client, reader)
    rid = path.split("/")[-1]
    job = await db.get(ReadingJob, rid)
    assert job.payload["mode"] == "serial"
    run = await db.get(ReadingRun, rid)
    assert run.snapshot["mode"] == "serial"
    # Simulate a pre-upgrade queue entry and candidate.
    await db.execute(update(ReadingJob).filter_by(id=rid).values(
        payload={k: v for k, v in job.payload.items() if k != "mode"}))
    await db.execute(update(ReadingRun).filter_by(id=rid).values(
        snapshot={k: v for k, v in run.snapshot.items() if k != "mode"}))
    await db.commit()
    assert await start(client, dict(reader, mode="serial")) == path
    assert (await client.post("reading/runs", json=dict(reader, mode="short"))).status_code == 409
    assert (await client.post("reading/runs", json=dict(reader, mode="chat"))).status_code == 422
    provider.chunks = ["妹妹点了灯。"]
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    assert view["mode"] == "serial" and view["status"] == "done"
    assert END not in str(provider.writes)


async def test_pinned_short_save_once_and_undo(client, db, stories, reader, provider):
    story = await short_story(client, stories)
    pid = story["project_id"]
    assert (await client.get("canon/stories/" + pid)).json()["mode"] == "short"
    chapters = (await db.scalars(select(Chapter).filter_by(project_id=pid))).all()
    assert len(chapters) == 1
    provider.chunks = ["\n".join(LINES) + "\n【全", "文完】\n"]
    request = params(story, request_id="one", mode="short")
    path, same = await asyncio.gather(start(client, request), start(client, request))
    assert path == same == await start(client, params(story, request_id="one"))
    assert (await client.post("reading/runs", json=dict(request, mode="serial"))).status_code == 409
    assert await reading_jobs.run_once()
    assert len(provider.writes) == 1 and provider.checks
    writer, = provider.writes
    assert writer["max_tokens"] == 4000 and WISH not in writer["messages"][0]["content"]
    assert END in str(writer)
    for message in [str(writer), *provider.checks]:
        assert WISH in message and "转折" in message and "收束" in message and "伏笔" in message
    view = (await client.get(path)).json()
    assert view["mode"] == "short" and view["status"] == "done"
    assert [e["text"] for e in view["events"] if e["text"]] == LINES
    assert END not in str(view)
    assert events(await client.get(path + "/events?after=2")) == view["events"][2:]
    assert len(provider.writes) == 1
    await post(client, path, action(view, "continue"), 422)
    assert (await client.post(path + "/instructions", json=dict(
        text="下一章回家", scope="next_chapter", expected_version=0))).status_code == 422
    await post(client, path, action(view, "save", visible_seq=2), 409)
    saved = await post(client, path, action(view, "save", confirm_unverified=True))
    assert saved == await post(client, path, action(view, "save", confirm_unverified=True))
    assert not saved["next_run_id"] and not saved["next_chapter_id"]
    assert await db.scalar(select(Chapter.plain_text).filter_by(project_id=pid)) == "\n".join(LINES)
    assert await db.scalar(select(func.count()).select_from(StoryRevision).filter_by(
        project_id=pid, operation="accept")) == 1
    assert await db.scalar(select(func.count()).select_from(ReadingJob).filter_by(kind="memory")) == 1
    assert await reading_jobs.run_once()
    assert await db.get(ReadingMemory, pid)
    await post(client, path, action(view, "undo", stamp=saved["stamp"]))
    assert not await db.scalar(select(Chapter.plain_text).filter_by(project_id=pid))


@pytest.mark.parametrize("ending", [
    "回信写到一半", "信已送达。", "下章继续。\n" + END, "信还没写完，\n" + END,
    "回信写到一半\n【全文", END + "\n预告。", "灯" * 2500 + "。\n" + END,
])
async def test_missing_or_truncated_ending_never_done(client, reader, provider, ending):
    provider.chunks = ["潮水退去。\n", ending]
    path = await start(client, dict(reader, mode="short"))
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    assert view["status"] == "blocked"
    assert view["events"][-1]["reason"] == "incomplete"
    assert "【全文" not in str(view["events"])
    assert len(provider.writes) == 1
    await post(client, path, action(view, "save", confirm_unverified=True), 409)


async def test_card_short_opening_retry_edit_reject(client, db, reader, provider):
    raw = card(first_mes="纸灯亮了。")
    preview = (await asset_post(client, raw)).json()
    paths = [item["path"] for item in preview["items"]]
    data = dict(digest=preview["digest"], request_id="from-card", paths=paths, expected_version=0,
                story={"title": "纸灯", "wish": WISH, "mode": "short"},
                visibility={p: {"audience": "everyone"} for p in paths})
    response = await asset_post(client, raw, selection=data, apply=True)
    assert response.status_code == 200, response.text
    story = response.json()
    pid = story["project_id"]
    state = (await client.get("canon/stories/" + pid)).json()
    assert state["mode"] == "short" and state["project_only"]
    assert await db.scalar(select(func.count()).select_from(Chapter).filter_by(project_id=pid)) == 1
    provider.chunks = ["风停时，她还在等"]
    path = await start(client, params(story, request_id="first", opening_id=state["openings"][0]["id"]))
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    assert view["mode"] == "short" and view["status"] == "blocked"
    retry = await post(client, path, action(view, "redirect", instruction="写完那个回信的结尾"))
    path = "reading/runs/" + retry["next_run_id"]
    provider.chunks = ["信来了。\n" + END]
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    assert view["mode"] == "short" and view["status"] == "done"
    assert view["draft"]["text"] == "纸灯亮了。"
    assert all(term in str(provider.writes[-1]) for term in ["写完那个回信", WISH, "在海边修船", "纸灯亮了。"])
    await post(client, path, action(view, "save"), 409)
    await post(client, path, action(view, "reject"))
    assert not await db.scalar(select(StoryRevision).filter_by(project_id=pid))
    assert not await db.scalar(select(ReadingJob).filter_by(kind="memory"))


async def test_cancel_short_and_finish_by_hand(client, stories, reader, provider):
    story = await short_story(client, stories)
    provider.chunks = ["她停下。\n", asyncio.Event()]
    path = await start(client, params(story, request_id="stop"))
    worker = asyncio.create_task(reading_jobs.run_once())
    try:
        async with asyncio.timeout(8):
            while (await client.get(path)).json()["last_seq"] < 2:
                await asyncio.sleep(0.04)
        assert (await client.post(path + "/cancel")).json()["status"] == "cancelled"
        await asyncio.wait_for(worker, 4)
    finally:
        if not worker.done():
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
    view = (await client.get(path)).json()
    assert view["mode"] == "short" and view["status"] == "cancelled"
    await post(client, path, action(view, "save", confirm_unverified=True), 409)
    text = "她停下。哥哥把信交还给她，两人相视一笑。"
    draft = await client.put(path + "/draft", json=dict(text=text, visible_seq=2, draft_version=0))
    assert draft.status_code == 200
    saved = await post(client, path, action(view, "save", draft_version=1, visible_seq=2, confirm_unverified=True))
    assert not saved["next_chapter_id"]


async def test_short_redirect_keeps_confirmed_prefix_and_mode(client, stories, reader, provider):
    story = await short_story(client, stories)
    provider.chunks = ["夜色已深。哥哥转身离开。\n" + END]
    path = await start(client, params(story, request_id="redirect"))
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    redirect = await post(client, path, action(view, "redirect", instruction="让哥哥留下来",
                          cut_codepoints=5, confirm_prefix=True, confirm_unverified=True))
    assert redirect["next_chapter_id"] == story["chapter_id"]
    assert await reading_jobs.run_once()  # prefix memory
    provider.chunks = ["哥哥留在灯下。\n" + END]
    assert await reading_jobs.run_once()
    replacement = (await client.get("reading/runs/" + redirect["next_run_id"])).json()
    assert replacement["mode"] == "short" and replacement["status"] == "done"
    assert "让哥哥留下来" in str(provider.writes[-1]) and "夜色已深。" in str(provider.writes[-1])
    assert "哥哥转身离开" not in str(provider.writes[-1])


async def test_writer_timeout_preserves_checked_text_and_does_not_retry(client, reader, provider):
    provider.chunks = ["她取出纸灯。\n", TimeoutError("no response")]
    path = await start(client, dict(reader, mode="short"))
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    assert view["status"] == "blocked" and view["events"][-1]["reason"] == "incomplete"
    assert [e["text"] for e in view["events"] if e.get("text")] == ["她取出纸灯。"]
    assert not await reading_jobs.run_once() and len(provider.writes) == 1


async def test_unverified_short_requires_consent_and_reject_never_writes(client, reader, provider, db):
    data = dict(title="街角", wish="相隔三年后再会", project_only=True, request_id="empty", mode="short")
    story = (await client.post("canon/stories", json=data)).json()
    provider.chunks = ["三年之后，他们在街角重逢。\n" + END]
    path = await start(client, params(story, request_id="no-citations"))
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    assert view["events"][-1]["review_status"] == "unverified"
    assert not provider.checks
    await post(client, path, action(view, "save"), 409)
    await post(client, path, action(view, "reject"))
    assert not await db.scalar(select(ReadingJob).filter_by(kind="memory"))
