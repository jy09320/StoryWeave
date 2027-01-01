import asyncio

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.core.config import settings
from app.models import Chapter, ReadingJob
from app.models.canon import CanonRevision
from app.models.reading import ReadingRun, StoryRevision
from app.services import reading_jobs
from tests.test_reader_stream import auth, client, params, provider, reader, start, stories
from tests.test_reading_context import PREFIX, TEXT

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def candidate(client, reader, stories, provider, monkeypatch):
    def legacy(*args, **kwargs):
        pytest.fail("Candidate reached legacy memory")

    monkeypatch.setattr("app.services.draft_observer_service.observe_and_update", legacy)
    provider.chunks = ["灯灭了🌙，她停下。\n", "浪退了。"]
    path = await start(client, params(stories[1], request_id="empty"))
    assert await reading_jobs.run_once()
    return path, (await client.get(path)).json()


def action(view, kind="continue", **changes):
    return dict(dict(stamp=view["stamp"], kind=kind, request_id=kind, draft_version=0,
                     visible_seq=view["last_seq"]), **changes)


async def post(client, path, data, status=200):
    response = await client.post(path + "/actions", json=data)
    assert response.status_code == status, response.text
    return response.json()


async def test_double_continue_and_stale_edit(client, db, candidate, provider):
    path, view = candidate
    instruction = dict(text="下一章推迟重逢", scope="next_chapter", expected_version=view["stamp"]["state_version"])
    resp = await client.post(path + "/instructions", json=instruction)
    assert resp.status_code == 200
    iid = resp.json()["instruction_id"]
    first = await post(client, path, action(view))
    assert first == await post(client, path, action(view))
    await post(client, path, action(view, visible_seq=2), 409)
    assert first["consumed"] == 0
    assert await db.scalar(select(func.count()).select_from(ReadingJob).filter_by(kind="memory")) == 1
    next_path = "reading/runs/" + first["next_run_id"]
    assert await reading_jobs.run_once() and await reading_jobs.run_once()
    second = (await client.get(next_path)).json()
    assert second["stamp"]["instruction_ids"] == [iid]
    assert "推迟重逢" in str(provider.writes[-1])
    data = action(second, request_id="a", visible_seq=3)
    responses = await asyncio.gather(*[
        client.post(next_path + "/actions", json=dict(data, request_id=key)) for key in ["a", "b"]])
    assert sorted(r.status_code for r in responses) == [200, 409]
    result = next(r.json() for r in responses if r.status_code == 200)
    conflict = next(r.json() for r in responses if r.status_code == 409)
    assert conflict["error"]["details"]["code"] == "stale_context"
    versions = await db.scalar(select(func.count()).select_from(StoryRevision).filter_by(
        chapter_id=second["chapter_id"], operation="accept"))
    next_runs = await db.scalar(select(func.count()).select_from(ReadingRun).filter_by(
        chapter_id=result["next_chapter_id"]))
    assert (versions, result["consumed"], next_runs) == (1, 1, 1)
    assert (await db.get(ReadingRun, result["next_run_id"])).snapshot["stamp"]["instruction_ids"] == []
    undo = action(second, "undo", stamp=result["stamp"])
    restored = await post(client, next_path, undo)
    assert restored == await post(client, next_path, undo)
    assert restored["stamp"]["instruction_ids"] == [iid]
    assert not (await db.get(Chapter, second["chapter_id"])).plain_text
    assert (await db.get(ReadingJob, result["next_run_id"])).status == "cancelled"


async def test_private_draft_beats_late_generation_and_stale_tab(client, candidate, db, stories, accounts):
    path, view = candidate
    other = auth(accounts[1])
    handwritten = "<img src=x onerror=alert(1)>手写🌙"
    draft = dict(text=handwritten, draft_version=0, visible_seq=2)
    assert (await client.put(path + "/draft", json=draft, headers=other)).status_code == 404
    response = await client.put(path + "/draft", json=draft)
    assert response.status_code == 200
    assert (await client.put(path + "/draft", json=dict(draft, text="old"))).status_code == 409
    assert (await client.get(path)).json()["draft"]["text"] == handwritten
    assert (await client.post(path + "/actions", headers=other, json=action(view))).status_code == 404
    assert (await client.post(path + "/instructions", headers=other, json=dict(
        text="无权", scope="next_chapter", expected_version=0))).status_code == 404
    late = await start(client, params(stories[1], request_id="other"))
    assert await reading_jobs.run_once()
    old = (await client.get(late)).json()
    await post(client, path, action(view, "save", visible_seq=2), 409)
    saved = await post(client, path, action(view, "save", visible_seq=2, draft_version=1))
    assert saved["draft_id"] == response.json()["draft_id"]
    stale = await post(client, late, action(old, "save", request_id="late"), 409)
    assert "chapter_revision_id" in stale["error"]["details"]["changes"]
    latest = await db.get(Chapter, view["chapter_id"])
    assert latest.plain_text == handwritten and "<img" not in (latest.content or "")


async def test_redirect_prefix_rewrite_reject_and_no_hidden_tail(client, db, candidate, provider):
    path, view = candidate
    assert (await client.put(path + "/draft", json=dict(
        draft_version=0, visible_seq=2, text="私人手写"))).status_code == 200
    rewrite = action(view, "redirect", draft_version=1, visible_seq=2, instruction="先写雾")
    retry = await post(client, path, rewrite)
    assert retry["consumed"] == 0 and retry["revision_id"] is None
    assert (await client.get(path)).json()["draft"]["text"] == "私人手写"
    assert await reading_jobs.run_once() and "先写雾" in str(provider.writes[-1])
    path = "reading/runs/" + retry["next_run_id"]
    view = (await client.get(path)).json()
    cut = action(view, "redirect", request_id="prefix", cut_codepoints=4, visible_seq=2)
    await post(client, path, cut, 409)
    await post(client, path, dict(cut, confirm_prefix=True, cut_codepoints=11), 422)
    kept = await post(client, path, dict(cut, confirm_prefix=True))
    assert kept["consumed"] == 0
    assert (await db.get(Chapter, view["chapter_id"])).plain_text == "灯灭了🌙"
    fresh = "reading/runs/" + kept["next_run_id"]
    follow = (await client.get(fresh)).json()
    assert follow["chapter_id"] == view["chapter_id"]
    assert follow["stamp"]["instruction_ids"] == view["stamp"]["instruction_ids"]
    assert (await db.get(ReadingRun, follow["run_id"])).snapshot["tail"] == "灯灭了🌙"
    rejected = await post(client, fresh, action(follow, "reject"))
    assert rejected == await post(client, fresh, action(follow, "reject"))
    await post(client, fresh, action(follow, "redirect", request_id="after-reject"), 409)
    assert await db.scalar(select(func.count()).select_from(ReadingJob).filter_by(kind="memory")) == 1


@pytest.mark.parametrize("change", ["revoke", "switch", "forged"])
async def test_stale_context(client, db, candidate, stories, change):
    path, view = candidate
    data = action(view)
    if change == "switch":
        pin = await db.get(CanonRevision, data["stamp"]["revision_id"])
        response = await client.post(f"canon/stories/{view['project_id']}/switch",
                                     json=dict(expected_version=0, revision_id=pin.parent_id))
        assert response.status_code == 200
    elif change == "revoke":
        assert (await client.post(f"canon/sources/{stories[2][2].source_id}/revoke")).status_code == 200
    else:
        data["stamp"]["instruction_ids"] = ["fake"]
    detail = (await post(client, path, data, 409))["error"]["details"]
    assert detail["code"] == "stale_context" and detail["changes"]
    assert not (await db.get(Chapter, view["chapter_id"])).plain_text


async def test_existing_chapter_and_unverified(client, reader, db, provider):
    await db.execute(update(Chapter).filter_by(project_id=reader["project_id"], order_index=2)
                     .values(plain_text="未来章节"))
    await db.commit()
    provider.chunks = ["风停了。\n", "未展示。"]
    provider.check = TimeoutError()
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    view = (await client.get(path)).json()
    data = action(view, visible_seq=2)
    await post(client, path, data, 409)
    result = await post(client, path, dict(data, confirm_unverified=True))
    assert result["next_run_id"] is None
    assert (await db.get(Chapter, result["next_chapter_id"])).plain_text == "未来章节"
    assert (await db.get(Chapter, view["chapter_id"])).plain_text == PREFIX + "\n风停了。\n" + TEXT[len(PREFIX):]


async def test_conflict_and_default_off(client, candidate, monkeypatch):
    path, view = candidate
    data = dict(text="守塔人幸存", scope="next_chapter", expected_version=0)
    assert (await client.post(path + "/instructions", json=dict(data, expected_version=1))).status_code == 409
    monkeypatch.setattr(settings, "OUKI_READER_ENABLED", False)
    assert (await client.post(path + "/instructions", json=data)).status_code == 403
    await post(client, path, action(view), 403)


async def test_locked_rule_and_history_require_choice(client, reader, db):
    path = await start(client, reader)
    view = (await client.get(path)).json()
    data = dict(text="让守塔人遇难", scope="next_chapter", expected_version=0)
    conflict = await client.post(path + "/instructions", json=data)
    assert conflict.status_code == 409 and conflict.json()["error"]["details"]["code"] == "history_conflict"
    change = action(view, "redirect", instruction="让守塔人遇难")
    await post(client, path, change, 409)
    await post(client, path, dict(change, resolution="edit_history"), 409)
    assert (await db.get(Chapter, reader["chapter_id"])).plain_text == TEXT
    result = await post(client, path, dict(change, resolution="from_now"))
    assert result["next_run_id"] and result["instruction_id"]


async def test_invalid_action_is_json_safe(client, candidate):
    path, view = candidate
    await post(client, path, action(view, "save", cut_codepoints=1), 422)


async def test_replay_after_revocation_and_private_recovery(client, candidate, stories, accounts):
    path, view = candidate
    data = dict(text="手写", draft_version=0, visible_seq=3)
    assert (await client.put(path + "/draft", json=data)).status_code == 200
    request = action(view, "save", draft_version=1, visible_seq=3)
    first = await post(client, path, request)
    assert (await client.post(f"canon/sources/{stories[2][2].source_id}/revoke")).status_code == 200
    assert first == await post(client, path, request)
    assert (await client.get(path)).status_code == 409
    assert (await client.get(path + "/draft", headers=auth(accounts[1]))).status_code == 404
    assert (await client.get(path + "/draft")).json()["text"] == "手写"


@pytest.mark.parametrize("with_draft", [False, True])
async def test_append_once_and_instruction_on_uncreated_chapter(client, candidate, db, with_draft):
    _, view = candidate
    final = await db.scalar(select(Chapter).filter_by(project_id=view["project_id"], order_index=3))
    path = await start(client, dict(project_id=view["project_id"], chapter_id=final.id, request_id="third"))
    assert await reading_jobs.run_once()
    third = (await client.get(path)).json()
    data = dict(text="不要重逢", scope="next_chapter", expected_version=0)
    iid = (await client.post(path + "/instructions", json=data)).json()["instruction_id"]
    first, replay = await asyncio.gather(*[post(client, path, action(third)) for _ in range(2)])
    assert first == replay
    fourth = await db.get(ReadingRun, first["next_run_id"])
    assert fourth.snapshot["stamp"]["instruction_ids"] == [iid]
    assert await db.scalar(select(func.count()).select_from(Chapter).filter_by(project_id=view["project_id"])) == 4
    child = "reading/runs/" + fourth.id
    if with_draft:
        assert (await client.put(child + "/draft", json=dict(text="手写", visible_seq=0, draft_version=0))).is_success
    await post(client, path, action(third, "undo", stamp=first["stamp"]))
    count = await db.scalar(select(func.count()).select_from(Chapter).filter_by(project_id=view["project_id"]))
    assert count == (4 if with_draft else 3)
    if with_draft:
        assert (await client.get(child)).json()["draft"]["text"] == "手写"
    else:
        assert (await client.get(child)).status_code == 404
    retry = await start(client, dict(project_id=view["project_id"], chapter_id=final.id, request_id="retry"))
    data = (await client.get(retry)).json()
    assert (await client.put(retry + "/draft", json=dict(
        text="新正文", visible_seq=0, draft_version=0))).is_success
    updated = await post(client, retry, action(data, request_id="retry", draft_version=1, visible_seq=0))
    assert (await db.get(ReadingRun, updated["next_run_id"])).snapshot["stamp"]["instruction_ids"] == [iid]


async def test_undo_after_source_withdrawal_skips_old_jobs(client, candidate, stories, db):
    _, view = candidate
    old = await start(client, params(stories[1], request_id="old"))
    assert (await client.post(f"canon/sources/{stories[2][2].source_id}/revoke")).status_code == 200
    assert (await client.get(old)).status_code == 409
    fresh = await start(client, params(stories[1], request_id="fresh"))
    data = (await client.get(fresh)).json()
    assert (await client.put(fresh + "/draft", json=dict(text="手写", visible_seq=0, draft_version=0))).is_success
    written = await post(client, fresh, action(data, draft_version=1))
    await post(client, fresh, action(data, "undo", stamp=written["stamp"], draft_version=1))
    assert not (await db.get(Chapter, view["chapter_id"])).plain_text


async def test_history_conflict_with_accepted_letter(client, candidate):
    path, view = candidate
    assert (await client.put(path + "/draft", json=dict(
        text="妹妹已经收到了信。", visible_seq=3, draft_version=0))).is_success
    accepted = await post(client, path, action(view, draft_version=1, visible_seq=3))
    child = "reading/runs/" + accepted["next_run_id"]
    instruction = dict(text="妹妹还没收到信", expected_version=accepted["stamp"]["state_version"], scope="next_chapter")
    denied = await client.post(child + "/instructions", json=instruction)
    assert denied.status_code == 409
    assert denied.json()["error"]["details"]["chapter_id"] == view["chapter_id"]


async def test_undo_cancels_redirected_descendant(client, candidate, db):
    path, view = candidate
    accepted = await post(client, path, action(view))
    child = "reading/runs/" + accepted["next_run_id"]
    child_view = (await client.get(child)).json()
    redirected = await post(client, child, action(child_view, "redirect", instruction="放慢脚步"))
    await post(client, path, action(view, "undo", stamp=accepted["stamp"]))
    assert (await db.get(ReadingJob, redirected["next_run_id"])).status == "cancelled"


async def test_partial_adoption_does_not_consume_instruction(client, candidate, db, provider):
    path, view = candidate
    instruction = await client.post(path + "/instructions", json=dict(
        text="先写雾", scope="next_chapter", expected_version=0))
    assert instruction.is_success
    accepted = await post(client, path, action(view))
    assert await reading_jobs.run_once() and await reading_jobs.run_once()
    child = "reading/runs/" + accepted["next_run_id"]
    child_view = (await client.get(child)).json()
    partial = await post(client, child, action(child_view, "save", visible_seq=2))
    assert partial["consumed"] == 0
    assert partial["stamp"]["instruction_ids"] == [instruction.json()["instruction_id"]]
    assert (await db.get(Chapter, child_view["chapter_id"])).plain_text == "灯灭了🌙，她停下。"


async def test_stale_next_chapter_instruction_blocks_prior_candidate(client, candidate, db):
    path, view = candidate
    second = await db.scalar(select(Chapter).filter_by(project_id=view["project_id"], order_index=2))
    prior = await start(client, dict(project_id=view["project_id"], chapter_id=second.id, request_id="prior"))
    assert await reading_jobs.run_once()
    frozen = (await client.get(prior)).json()
    response = await client.post(path + "/instructions", json=dict(
        text="先写雾", scope="next_chapter", expected_version=0))
    assert response.is_success
    mismatch = await post(client, prior, action(frozen), 409)
    assert "instruction_ids" in mismatch["error"]["details"]["changes"]
