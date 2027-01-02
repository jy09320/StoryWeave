import asyncio
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.core.database import async_session
from app.core.security import create_token
from app.main import app
from app.models import CanonRevision, ProjectBinding, ProjectRule
from app.services.canon_ingest import revision_evidence
from tests.fixtures.haiden_source import licensed_source, passage

pytestmark = pytest.mark.asyncio


def auth(account):
    return {"Authorization": f"Bearer {create_token(account.id)}"}


@pytest_asyncio.fixture
async def client(accounts, monkeypatch):
    monkeypatch.delenv("OUKI_CANON_SOURCE_URL", raising=False)
    monkeypatch.delenv("OUKI_CANON_LOOKUP_BUDGET", raising=False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/canon/",
                           headers=auth(accounts[0])) as http:
        yield http


@pytest.fixture
def source(monkeypatch):
    with licensed_source() as server:
        monkeypatch.setenv("OUKI_CANON_SOURCE_URL", server.url)
        yield server


async def start(client, key="A", edition="小说版"):
    resp = await client.post("stories", json=dict(title="海灯纪", edition=edition, wish="让守塔人幸存",
                                                   canon_cutoff=3, request_id=key))
    assert resp.status_code == 200
    return resp.json()


async def state(client, story):
    resp = await client.get("stories/" + story["project_id"])
    assert resp.status_code == 200
    return resp.json()


async def run_job(client, job_id):
    from app.services.reading_jobs import run_once

    assert await run_once()
    return (await client.get("jobs/" + job_id)).json()


async def test_refresh_does_not_move_pinned_story(client, db, accounts, source):
    story = await start(client)
    assert story["lookup_pending"] and not source.queries
    pid = story["project_id"]
    info = await state(client, story)
    job_id = info["lookup_job_id"]
    b = await start(client, "B")
    assert (await state(client, b))["lookup_job_id"] == job_id
    job = await run_job(client, job_id)
    assert job["status"] == "done" and "payload" not in job
    assert source.queries == [dict(title="海灯纪", edition="小说版")]
    v1 = story["revision_id"]
    v2, = job["result"]["candidate_revision_ids"]
    diff_path = f"revisions/{v2}/diff?project_id={pid}"
    diff = (await client.get(diff_path)).json()
    assert diff["parent_id"] == v1 and diff["affected_characters"] == ["守塔人"]
    assert story["chapter_id"] in diff["affected_chapter_ids"]
    assert b["chapter_id"] not in diff["affected_chapter_ids"]
    item, = diff["added"]
    evidence_path = "evidence/" + item["id"]
    assert (await client.get(evidence_path)).json()["location"] == "haiden://novel/3#1"
    switch = f"stories/{pid}/switch"
    payload = dict(revision_id=v2, expected_version=0)
    assert (await client.post(switch, json=payload)).status_code == 409
    confirm = f"revisions/{v2}/confirm"
    revoke = f"sources/{item['source_id']}/revoke"
    for path in [diff_path, evidence_path, f"jobs/{job_id}", f"stories/{pid}"]:
        assert (await client.get(path, headers=auth(accounts[1]))).status_code == 404
    for path in [switch, confirm, revoke, f"libraries/{info['library_id']}/refresh"]:
        assert (await client.post(path, json=payload if path == switch else None,
                                  headers=auth(accounts[1]))).status_code == 404
    assert (await client.post(confirm)).status_code == 200
    assert (await db.get(ProjectBinding, pid)).revision_id == v1
    updated = (await client.post(switch, json=payload)).json()
    assert updated["revision_id"] == v2 and updated["state_version"] == 1
    directory = await state(client, story)
    assert (directory["title"], directory["edition"]) == ("海灯纪", "小说版")
    assert {v["revision_id"]: v["status"] for v in directory["versions"]} == {v1: "empty", v2: "confirmed"}
    assert [ref["id"] for ref in directory["references"]] == [item["id"]]
    assert "quote" not in directory["references"][0]
    assert (await state(client, b))["references"] == []
    assert (await client.post(switch, json=payload)).status_code == 409
    assert (await state(client, b))["revision_id"] == v1
    rollback = await client.post(switch, json=dict(revision_id=v1, expected_version=1))
    assert rollback.json()["revision_id"] == v1 and rollback.json()["state_version"] == 2
    wrong = await start(client, "animation", "动画版")
    assert (await client.post(switch, json=dict(revision_id=wrong["revision_id"],
                                                  expected_version=2))).status_code == 404
    c = await start(client, "C")
    assert c["revision_id"] == v2
    epoch = (await state(client, c))["source_epoch"]
    assert (await client.post(revoke)).status_code == 200
    assert (await client.post(revoke)).status_code == 200
    assert (await state(client, c))["source_epoch"] == epoch + 1
    assert (await state(client, c))["references"] == []
    assert (await client.get(evidence_path)).status_code == 404
    assert await revision_evidence(db, accounts[0].id, v2) == []


async def test_lookup_retry_timeout_and_budget(client, monkeypatch):
    story = await start(client)
    info = await state(client, story)
    job = await run_job(client, info["lookup_job_id"])
    assert job["result"]["message"] == "未接通"
    url = f"libraries/{info['library_id']}/refresh"

    async def refresh(key):
        return (await client.post(url, json=dict(request_id=key, revision_id=story["revision_id"]))).json()["job_id"]

    with licensed_source() as server:
        monkeypatch.setenv("OUKI_CANON_SOURCE_URL", server.url)
        monkeypatch.setenv("OUKI_CANON_LOOKUP_BUDGET", "0")
        assert (await run_job(client, await refresh("a")))["result"]["code"] == "budget_exhausted"
        assert server.queries == []
        monkeypatch.setenv("OUKI_CANON_LOOKUP_BUDGET", "2")
        server.status = 503
        jid = await refresh("b")
        assert await refresh("b") == jid
        failed = await run_job(client, jid)
        assert failed["status"] == "queued" and failed["error"] == "unavailable"
        server.status = 200
        await asyncio.sleep(1.1)
        retried = await run_job(client, jid)
        assert retried["status"] == "done" and retried["attempts"] == 2
        server.delay = 1
        monkeypatch.setenv("OUKI_CANON_TIMEOUT_SECONDS", "0.1")
        timeout = await run_job(client, await refresh("c"))
        assert timeout["error"] == "timeout"
        assert (await state(client, story))["revision_id"] == story["revision_id"]


async def test_conflicts_personal_and_ambiguous_imports_stay_out(client, db, accounts, source):
    story = await start(client)
    source.hits.append(passage("守塔人失踪。", version="2"))
    job = await run_job(client, (await state(client, story))["lookup_job_id"])
    v2, = job["result"]["candidate_revision_ids"]
    diff = (await client.get(f"revisions/{v2}/diff")).json()
    assert diff["conflicts"] and {e["value"] for e in diff["added"]} == {"遇难", "失踪"}
    assert (await client.post(f"revisions/{v2}/confirm")).status_code == 409
    for kind, text in [("personal", "守塔人失踪。"), ("paste", "人物：阿青（海员）\n人物：阿青（船长）")]:
        preview = (await client.post("imports", json=dict(scope="library", project_id=story["project_id"],
                                                          text=text, source_kind=kind))).json()
        bad = preview["candidate_revision_id"]
        assert (await client.post(f"revisions/{bad}/confirm")).status_code == 409
        if kind == "personal":
            assert not await revision_evidence(db, accounts[0].id, bad)
    assert (await db.get(CanonRevision, v2)).status == "candidate"


async def test_private_project_evidence_and_derived_rules_are_revocable(client, db, accounts):
    a, b = await start(client), await start(client, "B")
    preview = (await client.post("imports", json=dict(project_id=a["project_id"], text="妹妹：话很少"))).json()
    assert (await client.post(f"imports/{preview['import_id']}/apply")).status_code == 200
    item, = preview["evidence"]
    private = await state(client, a)
    assert [entry["id"] for entry in private["project_references"]] == [item["id"]]
    assert private["references"] == []
    assert (await state(client, b))["project_references"] == []
    path = "evidence/" + item["id"]
    assert (await client.get(path)).status_code == 404
    assert (await client.get(path, params=dict(project_id=b["project_id"]))).status_code == 404
    assert (await client.get(path, params=dict(project_id=a["project_id"]))).status_code == 200
    assert await revision_evidence(db, accounts[0].id, a["revision_id"]) == []
    assert (await client.post(f"sources/{item['source_id']}/revoke")).status_code == 200
    assert not await db.scalar(select(ProjectRule).where(ProjectRule.value == "话很少"))
    assert (await state(client, b))["source_epoch"] == 0
    assert (await state(client, a))["source_epoch"] == 1
    assert (await state(client, a))["project_references"] == []


async def test_lease_recovery_and_transactional_enqueue(db, accounts):
    from app.models import ReadingJob
    from app.services.reading_jobs import claim, enqueue

    owner = accounts[0].id
    args = ("lookup", owner, "key", {"revision_id": "absent"})
    jid = await enqueue(db, *args)
    assert not await claim()
    await db.rollback()
    async with async_session() as check:
        assert not await check.get(ReadingJob, jid)
    jid = await enqueue(db, *args)
    await db.commit()
    assert await enqueue(db, *args) == jid
    await db.commit()
    claimed = await asyncio.gather(claim(), claim())
    first, = [job for job in claimed if job]
    assert first.id == jid and first.attempts == 1
    await db.execute(update(ReadingJob).values(lease_until=datetime.now(UTC) - timedelta(seconds=2)))
    await db.commit()
    recovered = await claim()
    assert recovered.id == jid and recovered.attempts == 2
    assert not await claim()


async def test_inheritance_and_withdrawal_prevent_republication(client, db, accounts, source):
    a = await start(client)
    info = await state(client, a)
    v2, = (await run_job(client, info["lookup_job_id"]))["result"]["candidate_revision_ids"]
    assert (await client.post(f"revisions/{v2}/confirm")).status_code == 200
    b = await start(client, "B")
    assert b["revision_id"] == v2
    source.hits.append(passage("熄灯人就是渡船人。", "熄灯人", "extinguisher", 9))
    path = f"libraries/{info['library_id']}/refresh"
    response = await client.post(path, json={"revision_id": v2})
    job = await run_job(client, response.json()["job_id"])
    v3, = job["result"]["candidate_revision_ids"]
    assert (await client.post(f"revisions/{v3}/confirm")).status_code == 200
    owner = accounts[0].id
    inherited = await revision_evidence(db, owner, v3)
    assert sorted(e.value for e in inherited) == ["渡船人", "遇难"]
    old, = await revision_evidence(db, owner, v2)
    assert (await client.post(f"sources/{old.source_id}/revoke")).status_code == 200
    assert [e.value for e in await revision_evidence(db, owner, v3)] == ["渡船人"]
    response = await client.post(path, json={"revision_id": v3})
    job = await run_job(client, response.json()["job_id"])
    assert job["result"]["candidate_revision_ids"] == []


async def test_model_draft_is_explicit_and_cannot_be_cited(client, db, accounts, monkeypatch):
    from app.services import llm_providers
    from app.services.runtime_ai_config import runtime_ai_config_service

    await runtime_ai_config_service.create_config(db, owner_id=accounts[0].id, name="test",
                                                provider="openai", model_id="fake",
                                                base_url=None, api_key="draft-only")

    class FakeModel:
        async def generate_text(self, **kwargs):
            assert kwargs["api_key"] == "draft-only"
            assert "幸存" not in str(kwargs["messages"])
            return "守塔人失踪。"

    monkeypatch.setattr(llm_providers, "get_provider", lambda _: FakeModel())
    story = await start(client)
    info = await state(client, story)
    await run_job(client, info["lookup_job_id"])
    path = f"libraries/{info['library_id']}/refresh"
    ids = (await client.post(path, json={"draft": True})).json()
    assert ids["draft_job_id"] != ids["job_id"]
    from app.services.reading_jobs import run_once
    assert await run_once() and await run_once()
    result = (await client.get("jobs/" + ids["draft_job_id"])).json()["result"]
    assert result["label"] == "模型推测" and result["draft"] == "守塔人失踪。"
    assert not (await state(client, story))["candidate_revision_ids"]
    assert not await revision_evidence(db, accounts[0].id, story["revision_id"])


async def test_revoked_candidate_cannot_be_confirmed(client, source):
    story = await start(client)
    info = await state(client, story)
    job = await run_job(client, info["lookup_job_id"])
    candidate, = job["result"]["candidate_revision_ids"]
    sid, = job["result"]["import_ids"]
    assert (await client.post(f"sources/{sid}/revoke")).status_code == 200
    assert (await client.post(f"revisions/{candidate}/confirm")).status_code == 409
    assert candidate not in (await state(client, story))["candidate_revision_ids"]


async def test_duplicate_alias_cannot_be_confirmed(client):
    story = await start(client)
    payload = dict(scope="library", project_id=story["project_id"], text="阿青的别名：阿舟\n阿蓝的别名：阿舟")
    preview = (await client.post("imports", json=payload)).json()
    assert preview["conflicts"]
    candidate = preview["candidate_revision_id"]
    assert (await client.post(f"revisions/{candidate}/confirm")).status_code == 409


async def test_expired_handler_cannot_commit_after_recovery(db, accounts, monkeypatch):
    from app.models import ReadingJob
    from app.services import reading_jobs

    entered, resume = asyncio.Event(), asyncio.Event()

    async def delayed(session, job):
        if job.attempts == 1:
            entered.set()
            await resume.wait()
        session.add(ProjectRule(project_id=pid, subject_id="test", field="attempt", value=str(job.attempts)))
        return {"attempt": job.attempts}

    monkeypatch.setitem(reading_jobs._handlers, "memory_test", (delayed, 10))
    from app.models import Project
    project = Project(owner_id=accounts[0].id, title="测试")
    db.add(project)
    await db.flush()
    pid = project.id
    jid = await reading_jobs.enqueue(db, "memory_test", accounts[0].id, "one", {})
    await db.commit()
    first = asyncio.create_task(reading_jobs.run_once())
    try:
        await asyncio.wait_for(entered.wait(), timeout=3)
        await db.execute(update(ReadingJob).where(ReadingJob.id == jid).values(
            lease_until=datetime.now(UTC) - timedelta(seconds=1),
        ))
        await db.commit()
        assert await reading_jobs.run_once()
    finally:
        resume.set()
        await first
    assert (await db.get(ReadingJob, jid)).result == {"attempt": 2}
    assert list(await db.scalars(select(ProjectRule.value))) == ["2"]


async def refresh_candidates(client, info):
    url = f"libraries/{info['library_id']}/refresh"
    response = await client.post(url, json={"revision_id": info["revision_id"]})
    assert response.status_code == 200
    job = await run_job(client, response.json()["job_id"])
    assert job["status"] == "done"
    return job["result"]["candidate_revision_ids"]


async def test_revoke_expires_pending_descendant_but_preserves_confirmed_parent(client, source):
    a = await start(client)
    result = (await run_job(client, (await state(client, a))["lookup_job_id"]))["result"]
    parent, = result["candidate_revision_ids"]
    sid, = result["import_ids"]
    assert (await client.post(f"revisions/{parent}/confirm")).status_code == 200
    b = await start(client, "B")
    info = await state(client, b)
    assert info["revision_id"] == parent
    source.hits = [passage("熄灯人就是渡船人。", "熄灯人", "extinguisher", 9)]
    child, = await refresh_candidates(client, info)
    assert (await state(client, b))["candidate_revision_ids"] == [child]
    assert (await client.post(f"sources/{sid}/revoke")).status_code == 200
    assert (await state(client, b))["candidate_revision_ids"] == []
    assert (await client.post(f"revisions/{child}/confirm")).status_code == 409
    assert (await client.get(f"revisions/{parent}/diff")).json()["status"] == "confirmed"
    replacement, = await refresh_candidates(client, info)
    assert replacement != child
    assert (await client.post(f"revisions/{replacement}/confirm")).status_code == 200


async def test_revoke_covers_existing_licensed_copies_across_branches(client, accounts, db, source):
    a = await start(client)
    result = (await run_job(client, (await state(client, a))["lookup_job_id"]))["result"]
    sid, = result["import_ids"]
    manual = (await client.post("imports", json=dict(project_id=a["project_id"], scope="library",
                                                     text="妹妹：话很少"))).json()
    base = manual["candidate_revision_id"]
    assert (await client.post(f"revisions/{base}/confirm")).status_code == 200
    b = await start(client, "B")
    branch, = await refresh_candidates(client, await state(client, b))
    assert (await client.post(f"revisions/{branch}/confirm")).status_code == 200
    assert (await client.post(f"stories/{b['project_id']}/switch", json={
        "revision_id": branch, "expected_version": 0,
    })).status_code == 200
    before = await state(client, b)
    copy, = (await client.get(f"revisions/{branch}/diff")).json()["added"]
    assert copy["source_id"] != sid
    # A matching licensed address in a second account must remain available.
    other = (await client.post("stories", headers=auth(accounts[1]), json=dict(
        title="海灯纪", edition="小说版", request_id="A", wish="保留守塔人遇难的结局。",
    ))).json()
    from app.services.reading_jobs import run_once
    assert await run_once()
    other_state = (await client.get("stories/" + other["project_id"], headers=auth(accounts[1]))).json()
    separate, = other_state["candidate_revision_ids"]
    assert (await client.post(f"sources/{sid}/revoke")).status_code == 200
    assert (await client.get("evidence/" + copy["id"])).status_code == 404
    assert (await state(client, b))["source_epoch"] == before["source_epoch"] + 1
    assert [e.value for e in await revision_evidence(db, accounts[0].id, branch)] == ["话很少"]
    assert [e.value for e in await revision_evidence(db, accounts[1].id, separate)] == ["遇难"]
    assert await refresh_candidates(client, before) == []


async def test_unrevoked_passage_can_be_reviewed_again_after_sibling_withdrawal(client, source):
    source.hits.append(passage("熄灯人就是渡船人。", "熄灯人", "extinguisher", 9))
    info = await state(client, await start(client))
    old, = (await run_job(client, info["lookup_job_id"]))["result"]["candidate_revision_ids"]
    additions = (await client.get(f"revisions/{old}/diff")).json()["added"]
    first, second = sorted(additions, key=lambda item: item["valid_from"])
    old_preview = (await client.get("imports/" + second["source_id"])).json()
    assert (await client.post(f"sources/{first['source_id']}/revoke")).status_code == 200
    fresh, = await refresh_candidates(client, info)
    assert fresh != old
    assert await refresh_candidates(client, info) == [fresh]
    assert (await client.post(f"revisions/{old}/confirm")).status_code == 409
    assert (await client.get("imports/" + second["source_id"])).json() == old_preview
    added, = (await client.get(f"revisions/{fresh}/diff")).json()["added"]
    assert added["fact_id"] == second["fact_id"] and added["value"] == "渡船人"
    assert (await client.post(f"revisions/{fresh}/confirm")).status_code == 200
