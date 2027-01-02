import asyncio
import json

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.core.config import settings
from app.models import ReadingJob
from app.services import reading_jobs
from app.services.ai_service import ai_service
from app.services.continuation_pipeline_service import continuation_pipeline_service
from app.services.continuity_checker_service import continuity_checker_service
from app.services.draft_reviser_service import draft_reviser_service
from tests.test_reading_context import PREFIX, auth, client, params, stories

pytestmark = pytest.mark.asyncio
SECRET = "守塔人遇难，遗书写着熄灯人真名。"
CLEAR = json.dumps({"severity": "low", "character_conflicts": [], "knowledge_boundary_conflicts": [],
                    "timeline_conflicts": [], "world_rule_conflicts": [], "open_loop_misalignment": []})


class Provider:
    def __init__(self):
        self.chunks = ["潮🌊", "落。\r", "\n", "\n灯亮了。\n", SECRET]
        self.repair = SECRET
        self.check = CLEAR
        self.writes = []
        self.checks = []
        self.repairs = []
        self.closed = asyncio.Event()

    async def generate_stream(self, **kwargs):
        self.writes.append(kwargs)
        try:
            for chunk in self.chunks:
                if isinstance(chunk, asyncio.Event):
                    await chunk.wait()
                elif isinstance(chunk, Exception):
                    raise chunk
                else:
                    yield chunk
        finally:
            self.closed.set()

    async def generate_text(self, *, messages, **kwargs):
        if "检查器" in messages[0]["content"]:
            self.checks.append(messages[1]["content"])
            result = self.check
        elif "修订" in messages[0]["content"]:
            self.repairs.append(messages[1]["content"])
            result = self.repair
        else:
            return "{}"
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def provider(monkeypatch):
    fake = Provider()

    async def config(db, model_provider, model_id, owner_id):
        await db.scalar(select(1))
        return dict(provider="openai", model_id="mock", api_key="test", base_url=None)

    monkeypatch.setattr(ai_service, "resolve_runtime_config", config)
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: fake)
    return fake


@pytest_asyncio.fixture
async def reader(monkeypatch, stories, provider):
    monkeypatch.setattr(settings, "OUKI_READER_ENABLED", True)
    monkeypatch.delenv("OUKI_CANON_SOURCE_URL", raising=False)
    assert await reading_jobs.run_once()  # initial empty pin lookup

    def legacy(*args, **kwargs):
        pytest.fail("Reader entered legacy orchestration")

    for service, name in [(continuation_pipeline_service, "run"), (ai_service, "_load_generation_context"),
                          (continuity_checker_service, "check"), (draft_reviser_service, "revise")]:
        monkeypatch.setattr(service, name, legacy)
    return params(stories[0], cursor=len(PREFIX), request_id="first")


async def start(client, reader):
    response = await client.post("reading/runs", json=reader)
    assert response.status_code == 200
    return "reading/runs/" + response.json()["run_id"]


def events(response):
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


async def test_existing_editor_protocol_and_rules(client, stories, provider):
    provider.chunks = ["潮", "落。"]
    response = await client.post("ai/continuation/stream", json=params(
        stories[0], text="", cursor=len(PREFIX), model_id="mock", max_tokens=1200))
    chunks = [e["chunk"] for e in events(response) if e.get("type") == "content_chunk"]
    assert chunks == ["潮", "落。"] and "event: complete" in response.text
    writer, = provider.writes
    assert (writer["temperature"], writer["max_tokens"], writer["model"]) == (0.8, 1200, "mock")
    assert "守塔人遇难" not in str(writer) and "幸存" in str(writer)
    report = continuity_checker_service._build_rule_based_report(
        plan={}, context_bundle={"reading_fact_ids": []}, draft_content="她不知道的是，后堂那阵响动。")
    assert report["knowledge_boundary_conflicts"] == []


async def test_default_off(client, stories, provider):
    assert (await client.get("reading/capabilities")).json() == {"enabled": False}
    response = await client.post("reading/runs", json=params(stories[0], request_id="disabled"))
    assert response.status_code == 403 and not provider.writes


async def test_block_before_emit_and_resume_from_sequence(client, reader, db, provider, caplog):
    path = await start(client, reader)
    assert await start(client, reader) == path
    assert not provider.writes
    assert await reading_jobs.run_once()
    result = await client.get(path)
    raw = await client.get(path + "/events")
    assert result.json()["status"] == "blocked"
    assert len(provider.repairs) == 1
    assert [e["kind"] for e in events(raw)] == ["progress", "segment", "segment", "blocked"]
    assert [e.get("text") for e in events(raw)[1:3]] == ["潮🌊落。", "灯亮了。"]
    for _ in range(2):
        assert [e["seq"] for e in events(await client.get(path + "/events?after=2"))] == [3, 4]
    assert "content_chunk" not in raw.text
    from app.models.reading import ReadingEvent, ReadingRun
    saved = (await db.scalars(select(ReadingEvent.payload))).all()
    run = await db.get(ReadingRun, result.json()["run_id"])
    assert saved == events(raw) == result.json()["events"]
    assert "熄灯人真名" not in raw.text + result.text + str(saved) + str(run.snapshot) + caplog.text
    assert "渡船人" not in str(provider.writes) and "失效摘要" not in str(provider.checks)


async def test_repair_rechecked_and_no_trailing_newline_needed(client, reader, provider):
    provider.chunks = ["守塔人幸存。\n", SECRET]
    provider.repair = "浪打石阶。"
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    result = (await client.get(path)).json()
    assert result["status"] == "done"
    assert [e["text"] for e in result["events"] if e.get("text")] == ["守塔人幸存。", "浪打石阶。"]
    assert len(provider.repairs) == 1 and "浪打石阶。" in provider.checks[-1]


@pytest.mark.parametrize("response", [TimeoutError(), "not json", '{"character_conflicts":[{"evidence":"猜测"}]}'])
async def test_checker_unavailable_or_no_citation(client, reader, provider, response):
    provider.chunks = ["妹妹拿起灯。"]
    provider.check = response
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    event = events(await client.get(path + "/events"))[1]
    assert event["text"] == "妹妹拿起灯。"
    assert event["kind"] == event["review_status"] == "unverified"
    assert not provider.repairs


async def test_cited_knowledge_conflict_blocks_on_failed_repair(client, reader, provider, stories, caplog):
    provider.chunks = ["熄灯人真名就在这里。"]
    provider.check = json.dumps({"knowledge_boundary_conflicts": [
        {"issue": "知情越界", "evidence": stories[2][2].fact_id,
         "quote": provider.chunks[0], "certain": True}]})
    provider.repair = RuntimeError("熄灯人真名")
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    raw = await client.get(path + "/events")
    assert events(raw)[-1]["kind"] == "blocked"
    assert len(provider.repairs) == 1 and "熄灯人真名" not in raw.text + caplog.text


async def test_owner_rechecked_on_create_read_cancel_and_subscribe(client, reader, accounts, provider):
    path = await start(client, reader)
    other = auth(accounts[1])
    assert (await client.post("reading/runs", json=reader, headers=other)).status_code == 404
    assert (await client.get(path, headers=other)).status_code == 404
    assert (await client.get(path + "/events", headers=other)).status_code == 404
    assert (await client.post(path + "/cancel", headers=other)).status_code == 404
    for _ in range(2):
        assert (await client.post(path + "/cancel")).json()["status"] == "cancelled"
    assert [e["kind"] for e in events(await client.get(path + "/events"))] == ["cancelled"]
    assert not await reading_jobs.run_once() and not provider.writes


async def test_withdrawn_evidence_disables_run_and_worker(client, reader, provider, stories):
    path = await start(client, reader)
    assert (await client.post(f"canon/sources/{stories[2][2].source_id}/revoke")).status_code == 200
    assert (await client.get(path)).status_code == 409
    assert (await client.get(path + "/events")).status_code == 409
    assert await reading_jobs.run_once() and not provider.writes


async def test_stream_interruption_does_not_flush_unchecked_tail(client, reader, provider, caplog):
    provider.chunks = ["潮落。\n熄灯人真名", RuntimeError("熄灯人真名")]
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    raw = await client.get(path + "/events")
    assert [e["kind"] for e in events(raw)] == ["progress", "segment", "blocked"]
    assert not provider.repairs and "熄灯人真名" not in raw.text + caplog.text


@pytest.mark.parametrize("stop", ["cancel", "reclaim"])
async def test_live_durable_events_and_lost_lease(client, reader, provider, isolated_engine, db, stop):
    release = asyncio.Event()
    provider.chunks = ["潮落。\n", release, "不应出现。"]
    path = await start(client, reader)
    worker = asyncio.create_task(reading_jobs.run_once())
    try:
        async with asyncio.timeout(6):
            while len((await client.get(path)).json()["events"]) < 2:
                await asyncio.sleep(.03)
        assert isolated_engine.pool.checkedout() == 0
        if stop == "cancel":
            assert (await client.post(path + "/cancel")).status_code == 200
            await asyncio.wait_for(provider.closed.wait(), 3)
        else:
            await db.execute(update(ReadingJob).filter_by(status="running").values(lease_until=func.now()))
            await db.commit()
            assert await reading_jobs.run_once()
    finally:
        release.set()
        await asyncio.wait_for(worker, 3)
    result = (await client.get(path)).json()
    assert result["status"] == ("cancelled" if stop == "cancel" else "blocked")
    assert "不应出现" not in str(result)
    assert len(provider.writes) == 1


@pytest.mark.parametrize("spoiler", [
    "妹妹说：“守塔人幸存了。”", "熄灯人就是渡船人。", "熄灯人的真名是渡船人。",
    "熄灯人是渡船人。", "熄灯人是谁？她早就知道，熄灯人是渡船人。",
    pytest.param("妹妹还不知道，熄灯人就是渡船人。", id="narrator_reveals_identity"),
])
async def test_unrevealed_knowledge_is_not_emitted_even_if_checker_misses_it(
    client, reader, provider, spoiler,
):
    provider.chunks = [spoiler]
    provider.repair = spoiler
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    result = (await client.get(path)).json()
    assert result["status"] == "blocked" and spoiler not in str(result)
    assert len(provider.repairs) == 1
    assert spoiler not in (await client.get(path + "/events")).text


async def test_identity_question_negation_and_speculation_are_not_revelations(client, reader, provider):
    lines = ["熄灯人是谁？", "难道熄灯人就是渡船人？", "熄灯人是渡船人吗？", "熄灯人不是渡船人。",
             "她否认熄灯人就是渡船人。", "她还不知道熄灯人是谁。", "如果熄灯人是渡船人，那灯呢？"]
    provider.chunks = ["\n".join(lines)]
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    result = (await client.get(path)).json()
    assert result["status"] == "done"
    assert [e["text"] for e in result["events"] if e.get("text")] == lines
    assert not provider.repairs


async def test_cited_conflict_after_eight_guesses_still_requires_repair(client, reader, stories, provider):
    text = "她说出了不该知道的名字。"
    provider.chunks = [text]
    provider.repair = text
    provider.check = json.dumps({
        **json.loads(CLEAR),
        "knowledge_boundary_conflicts": [
            *[{"issue": "无依据推测", "evidence": str(i)} for i in range(8)],
            {"issue": "提前获知姓名", "evidence": stories[2][2].fact_id, "quote": text, "certain": True},
        ],
    })
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    result = (await client.get(path)).json()
    assert result["status"] == "blocked" and text not in str(result)
    assert text not in (await client.get(path + "/events")).text
    repair, = provider.repairs
    assert "提前获知姓名" in repair and "无依据推测" not in repair


async def test_real_subscription_can_be_closed_and_sources_rechecked_between_events(
    client, reader, provider, accounts, stories,
):
    from app.api.routes.reading import _events

    provider.chunks = ["第一段。\n第二段。"]
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    stream = _events(accounts[0].id, path.split("/")[-1], after=1)
    assert "第一段。" in await anext(stream)
    await stream.aclose()
    resumed = events(await client.get(path + "/events?after=2"))
    assert [e["seq"] for e in resumed] == [3, 4] and len(provider.writes) == 1
    stream = _events(accounts[0].id, path.split("/")[-1], after=1)
    assert "第一段。" in await anext(stream)
    assert (await client.post(f"canon/sources/{stories[2][2].source_id}/revoke")).status_code == 200
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


async def test_exhausted_queue_attempt_closes_subscription(client, reader, db):
    path = await start(client, reader)
    await db.execute(update(ReadingJob).filter_by(kind="reader").values(
        status="running", lease_until=func.now(), attempts=reading_jobs.MAX_ATTEMPTS))
    await db.commit()
    assert not await reading_jobs.run_once()
    result = (await client.get(path)).json()
    assert result["status"] == "blocked"
    assert events(await client.get(path + "/events"))[-1]["reason"] == "interrupted"


async def test_withdrawal_during_generation_prevents_further_model_calls(
    client, reader, db, provider, stories,
):
    release = asyncio.Event()
    provider.chunks = ["第一段。\n", release, "第二段。"]
    path = await start(client, reader)
    worker = asyncio.create_task(reading_jobs.run_once())
    try:
        async with asyncio.timeout(5):
            while len((await client.get(path)).json()["events"]) < 2:
                await asyncio.sleep(.03)
        assert (await client.post(f"canon/sources/{stories[2][2].source_id}/revoke")).status_code == 200
    finally:
        release.set()
        await asyncio.wait_for(worker, 3)
    assert len(provider.checks) == 1
    assert (await client.get(path)).status_code == 409


async def test_gate_also_stops_queued_work(client, reader, provider, monkeypatch):
    path = await start(client, reader)
    monkeypatch.setattr(settings, "OUKI_READER_ENABLED", False)
    assert await reading_jobs.run_once()
    assert not provider.writes
    assert (await client.get(path)).json()["status"] == "cancelled"


async def test_configuration_failure_ends_stream_without_detail(client, reader, provider, monkeypatch):
    async def unavailable(*args):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(ai_service, "resolve_runtime_config", unavailable)
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    result = (await client.get(path)).json()
    assert result["status"] == "blocked" and SECRET not in str(result)
    assert not provider.writes


async def test_expired_attempt_cannot_commit_even_before_reclaim(client, reader, db, provider):
    release = asyncio.Event()
    provider.chunks = ["潮落。\n", release, "不得入库。"]
    path = await start(client, reader)
    worker = asyncio.create_task(reading_jobs.run_once())
    try:
        async with asyncio.timeout(5):
            while len((await client.get(path)).json()["events"]) < 2:
                await asyncio.sleep(.03)
        await db.execute(update(ReadingJob).filter_by(kind="reader").values(lease_until=func.now()))
        await db.commit()
    finally:
        release.set()
        await asyncio.wait_for(worker, 3)
    view = (await client.get(path)).json()
    assert view["last_seq"] == 2 and view["status"] == "running"
    assert await reading_jobs.run_once()
    assert (await client.get(path)).json()["status"] == "blocked"


async def test_real_timeout_keeps_unverified_text_but_failed_recheck_does_not(
    client, reader, provider, monkeypatch,
):
    from app.services import reader_stream

    async def slow(*args, **kwargs):
        await asyncio.sleep(3)
        return CLEAR

    monkeypatch.setattr(reader_stream, "CHECK_TIMEOUT", 0.1)
    monkeypatch.setattr(continuity_checker_service, "check_prompt", slow)
    provider.chunks = ["潮落。\n", SECRET]
    provider.repair = "修复文本待核实。"
    path = await start(client, reader)
    assert await asyncio.wait_for(reading_jobs.run_once(), 2)
    result = (await client.get(path)).json()
    assert [e["kind"] for e in result["events"]] == ["progress", "unverified", "blocked"]
    assert "修复文本" not in str(result) and SECRET not in str(result)


async def test_provider_error_in_stream_exposes_only_safe_reason(client, reader, provider):
    failure = RuntimeError(SECRET)
    failure.status_code = 429
    failure.code = "insufficient_quota"
    provider.chunks = [failure]
    path = await start(client, reader)
    assert await reading_jobs.run_once()
    result = await client.get(path)
    assert SECRET not in result.text
    assert result.json()["events"][-1]["reason"] == "quota"


@pytest.fixture
def scene():
    from app.schemas.reading import ContextStamp, ReadingContext, ReadingFact, StoryPoint

    return ReadingContext(
        stamp=ContextStamp(revision_id="v1", chapter_revision_id="1", source_epoch=0, state_version=1),
        point=StoryPoint(project_id="test", chapter_id="one"), verified=True,
        title="潮汐末班船", edition="测试", tail="潮声退了。林舟把撕成两半的船票压在白瓷杯下。客人问：“还赶船吗？”",
        facts=[ReadingFact(id="voice", name="林舟", subject_id="lin", field="voice", locked=True,
                           value="林舟不能发声，用石板写字。", evidence_ids=["page1"])],
    )


async def playback(provider, scene):
    from app.services.reader_stream import checked_segments

    config = dict(provider="openai", model_id="mock", api_key="test", base_url=None)
    return [event async for event in checked_segments(provider.generate_stream(), scene, runtime_config=config)]


@pytest.mark.parametrize("source", ["writer", "repair", "standalone"])
async def test_echo_at_writer_and_repair_boundary(scene, provider, source):
    new = "林舟摇了摇头。"
    if source == "repair":
        scene.constraints = ["查清谁是熄灯人"]
        provider.chunks = ["熄灯人就是渡船人。"]
        provider.repair = scene.tail + new
    else:
        provider.chunks = [scene.tail[:7], scene.tail[7:], "\n" if source == "standalone" else "", new]
    result = await playback(provider, scene)
    assert [e.text for e in result if e.text] == [new]
    assert [e.seq for e in result] == [1, 2, 3]


async def test_keep_short_quoted_echo(scene, provider):
    scene.tail = "“不去了。”"
    provider.chunks = [scene.tail]
    assert (await playback(provider, scene))[1].text == scene.tail


@pytest.mark.parametrize("certain", [False, True])
async def test_written_quote_vs_speech(scene, provider, monkeypatch, certain):
    written = "林舟举起石板，写下三个字。"
    quote = "“不去了。”"
    provider.chunks = [written + "\n", quote]
    responses = iter([CLEAR, json.dumps({**json.loads(CLEAR), "character_conflicts": [
        {"issue": "开口说话", "evidence": "voice", "quote": quote, "certain": certain}]})])

    async def check(db, request, prompt, **kwargs):
        provider.checks.append(kwargs.get("instruction", "") + prompt)
        return next(responses)

    monkeypatch.setattr(continuity_checker_service, "check_prompt", check)
    result = await playback(provider, scene)
    assert written in provider.checks[1] and "书写" in provider.checks[1]
    assert result[2].kind == "unverified" and result[2].text == quote
    assert not provider.repairs


@pytest.mark.parametrize("excerpt", ["林舟放声大喊", "另一个人的话", ""])
async def test_locate_cited_speech_before_repair(scene, provider, excerpt):
    provider.chunks = ["林舟放声大喊：“不去了！”"]
    provider.check = json.dumps({**json.loads(CLEAR), "character_conflicts": [
        {"issue": "出声", "evidence": "voice", "quote": excerpt, "certain": True}]})
    provider.repair = provider.chunks[0]
    result = await playback(provider, scene)
    if excerpt == "林舟放声大喊":
        assert len(provider.repairs) == 1 and result[1].kind == "blocked"
    else:
        assert not provider.repairs and result[1].kind == "unverified"


@pytest.mark.parametrize("code", [402, 429])
async def test_checker_limit_stops_without_further_calls(scene, provider, code):
    provider.chunks = ["第一段。\n第二段。"]
    provider.check = RuntimeError("private")
    provider.check.status_code = code
    result = await playback(provider, scene)
    assert len(provider.checks) == 1 and not provider.repairs
    assert result[-1].reason == ("quota" if code == 402 else "throttled")


async def test_first_paragraph_never_waits_for_next(scene, provider):
    from app.services.reader_stream import checked_segments

    release = asyncio.Event()
    provider.chunks = ["第一段。\n", release, "第二段。"]
    events = checked_segments(provider.generate_stream(), scene, runtime_config={
        "provider": "openai", "api_key": "test", "model_id": "mock", "base_url": None})
    try:
        assert (await anext(events)).kind == "progress"
        assert (await asyncio.wait_for(anext(events), 1)).text == "第一段。"
    finally:
        release.set()
        await events.aclose()


def batch_response(*rows):
    return json.dumps({"paragraphs": [{**json.loads(CLEAR), "index": i, **fields} for i, fields in rows]})


async def test_ready_batches_keep_order(scene, provider, monkeypatch):
    lines = [f"潮水退去第{i}步。" for i in range(20)]
    provider.chunks = ["\n".join(lines)]

    async def check(db, request, prompt, **kwargs):
        provider.checks.append(prompt)
        await asyncio.sleep(0)
        if "分段候选" not in prompt:
            return CLEAR
        group = json.loads(prompt.rsplit("分段候选\n", 1)[1])
        assert 2 <= len(group) <= 3
        return batch_response(*[(p["index"], {}) for p in reversed(group)])

    monkeypatch.setattr(continuity_checker_service, "check_prompt", check)
    result = await playback(provider, scene)
    assert [e.seq for e in result] == list(range(1, 23))
    assert [e.text for e in result if e.kind == "segment"] == lines
    assert result[-1].review_status == "checked" and not provider.repairs
    assert len(provider.writes) + len(provider.checks) <= 10


async def test_writer_limit_stops_prefetched_checks(scene, provider):
    error = RuntimeError("no more requests")
    error.status_code = 429
    provider.chunks = ["首段。\n第二段。\n", error]
    result = await playback(provider, scene)
    assert result[-1].reason == "throttled"
    assert not provider.checks and not provider.repairs


async def test_cancel_drops_buffer(scene, provider):
    from app.services.reader_stream import checked_segments

    provider.chunks = ["首段。\n", "缓冲。\n" * 40, asyncio.Event()]
    events = checked_segments(provider.generate_stream(), scene)
    assert (await anext(events)).kind == "progress"
    assert (await anext(events)).text == "首段。"
    await asyncio.wait_for(events.aclose(), 1)
    assert provider.closed.is_set()


async def test_missing_duplicate_and_unordered_batch_reports(scene, provider, monkeypatch):
    provider.chunks = ["开场。\n重复编号。\n没有结果。\n正常。"]
    responses = iter([CLEAR, batch_response((3, {}), (1, {}), (1, {}))])

    async def check(*args, **kwargs):
        return next(responses)

    monkeypatch.setattr(continuity_checker_service, "check_prompt", check)
    result = await playback(provider, scene)
    assert [e.kind for e in result] == ["progress", "segment", "unverified", "unverified", "segment", "done"]
    assert result[-1].review_status == "unverified"


async def test_repair_invalidates_remaining_batch(scene, provider, monkeypatch):
    provider.chunks = ["开场。\n林舟高声喊。\n结尾。"]
    provider.repair = "林舟举起手。"
    issue = {"issue": "开口说话", "evidence": "voice", "quote": "高声喊", "certain": True}
    responses = iter([CLEAR, batch_response((1, {"character_conflicts": [issue]}), (2, {})), CLEAR, CLEAR])

    async def check(db, request, prompt, **kwargs):
        provider.checks.append(prompt)
        return next(responses)

    monkeypatch.setattr(continuity_checker_service, "check_prompt", check)
    result = await playback(provider, scene)
    assert [e.text for e in result if e.text] == ["开场。", provider.repair, "结尾。"]
    assert len(provider.checks) == 4 and provider.repair in provider.checks[-1]


async def test_oversized_paragraph_is_checked_alone(scene, provider):
    provider.chunks = ["开场。\n第二段。\n" + "浪" * 601 + "\n结尾。"]
    result = await playback(provider, scene)
    assert len(provider.checks) == 4 and result[-1].review_status == "checked"
