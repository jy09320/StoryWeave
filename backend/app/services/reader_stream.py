"""Checked candidate generation. Only complete, reviewed paragraphs cross the event boundary."""

import asyncio
import re
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session
from app.models import Project, ProjectBinding, ReadingJob, User
from app.models.reading import ReaderDraft, ReaderReceipt, ReadingEvent, ReadingRun
from app.schemas.reading import DraftView, ReaderEvent, ReadingContext, RunView, StartRun, StoryPoint
from app.services import reading_jobs
from app.services.llm_error_wrapper import failure_kind
from app.services.ai_service import ai_service, writer_options
from app.services.canon_ingest import _library
from app.services.canon_refresh import _epoch
from app.services.continuity_checker_service import continuity_checker_service as checker
from app.services.draft_reviser_service import spot_fix
from app.services.reading_context import (
    SHORT_END, SHORT_MAX_CHARS, SHORT_WRITER_PROMPT,
    WRITER_SYSTEM_PROMPT, model_facts, reading_bundle, reading_prompt, resolve_context, writer_prompt,
)

TERMINAL = {"blocked", "done", "cancelled", "superseded"}
CHECK_TIMEOUT = 10
MAX_BATCH = 3
MAX_BATCH_CHARS = 600
_FATES = {"幸存": "幸存", "活下来": "幸存", "遇难": "遇难", "死去": "遇难", "失踪": "失踪"}


async def _paragraphs(stream: AsyncIterator[str], *, short=False) -> AsyncIterator[str]:
    tail = ""
    async for chunk in stream:
        *complete, tail = re.split(r"[\r\n]", tail + chunk)
        if short and len(tail) > SHORT_MAX_CHARS + len(SHORT_END):
            raise _IncompleteShort()
        for line in complete:
            if line.strip():
                yield line.strip()
    # Only normal exhaustion is a valid final paragraph boundary.
    if tail.strip():
        yield tail.strip()


class _IncompleteShort(Exception):
    """The stream ended without a trustworthy end of story."""


def _closed_ending(text: str) -> bool:
    body = text.rstrip("”’」』）》\"'）】")
    return body.endswith(tuple("。！？.!?…")) and not re.search(
        r"(?:未完待续|下(?:一)?章(?:继续|再见|预告)?|下回分解|敬请期待|待续|to be continued)[。！？.!?…\s]*$", body, re.I)


def _asserts_identity(text: str, name: str) -> bool:
    pattern = re.escape(name) + r"\s*(?:[就正]?是|的?(?:真实身份|真名)是)\s*([\w·]+)"
    for match in re.finditer(pattern, text):
        target = match[1]
        if target.startswith(("谁", "什么", "哪", "否", "不是", "个谜")) or target.endswith(("吗", "么", "呢")):
            continue
        if text[match.end():].lstrip().startswith(("？", "?")):
            continue
        prefix = text[:match.start()]
        if re.search(r"(?:否认|并非|不相信|不确定|难道|如果|假如|猜测|怀疑|也许|或许)[，：、“\s]*$", prefix):
            continue
        return True
    return False


def _boundary_issue(text: str, ctx: ReadingContext) -> str | None:
    """Use effective facts only. An overridden canon fate cannot contradict a locked wish."""
    for goal in ctx.constraints:
        # A pending "investigate who X is" is a boundary, not a revelation.
        for name in re.findall(r"(?:查清|查出|弄清|调查)谁是([\w·]{1,26})", goal):
            if _asserts_identity(text, name):
                return "尚在调查的身份被直接揭示"
    for fact in ctx.facts:
        if fact.field != "fate":
            continue
        name = re.escape(fact.name)
        for match in re.finditer(name + r"(?:已(?:经)?|依然|仍然|竟然|果然|真的)?(幸存|活下来|遇难|死去|失踪)", text):
            prefix = re.split(r"[。！？\n]", text[:match.start()])[-1]
            if re.search(r"(?:以为|误以为|相信|猜测|如果|假如|难道|否认|并非)[，：“ ]*$", prefix):
                continue
            if _FATES[match[1]] != fact.value:
                return "人物命运与本篇有效设定冲突"
            if ctx.point.pov_id and ctx.point.pov_id not in fact.knowers:
                return "当前视角尚不知道这一事实"
            for actor in ctx.facts:
                if actor.subject_id in fact.knowers or actor.field != "initial_belief":
                    continue
                if re.search(re.escape(actor.name) + r".{0,12}(?:早已知道|知道|确认|说|道)[，：“ ]*$", prefix):
                    return "角色尚未获知这一事实"
    return None


def _without_echo(text: str, tail: str) -> str:
    # Match a complete final paragraph only. A short refrain or quoted reply may be intentional.
    anchor = tail.rstrip().rsplit("\n", 1)[-1].strip()
    if (len(anchor) >= 12 and anchor[0] not in '“「『"' and anchor[-1] in '。！？.!?”」』"'
            and text.startswith(anchor)):
        return text[len(anchor):].lstrip()
    return text


def _stop_on_provider_error(exc: Exception) -> None:
    # Some adapters wrap an HTTP error with a safe RuntimeError.
    for error in (exc, exc.__cause__):
        if isinstance(error, Exception) and failure_kind(error) in {"quota", "throttled", "credentials"}:
            raise error


async def _ready_batches(stream, ctx, guard):
    """Read ahead during review, without waiting for extra paragraphs or buffering a whole run."""
    queue: asyncio.Queue[str | Exception | None] = asyncio.Queue(maxsize=MAX_BATCH * 2)
    writer_error = None

    async def before_call():
        if guard:
            await guard()
        # The writer can reach a quota limit while a previous paragraph is being checked.
        if writer_error:
            _stop_on_provider_error(writer_error)

    async def read():
        nonlocal writer_error
        try:
            first = True
            short = ctx.mode == "short"
            ended = False
            size = 0
            async for text in _paragraphs(stream, short=short):
                if short:
                    if ended:
                        raise _IncompleteShort()
                    if text.endswith(SHORT_END):
                        ended = True
                        text = text.removesuffix(SHORT_END).rstrip()
                        if not text:
                            continue
                    if SHORT_END in text or any(text.endswith(SHORT_END[:n]) for n in range(1, len(SHORT_END))):
                        raise _IncompleteShort()
                if first:
                    text = _without_echo(text, ctx.tail)
                    if not text:
                        continue
                    first = False
                size += len(text)
                if short and size > SHORT_MAX_CHARS:
                    raise _IncompleteShort()
                await queue.put(text)
            if short and not ended:
                raise _IncompleteShort()
        except Exception as exc:
            writer_error = exc
            await queue.put(exc)
        else:
            await queue.put(None)

    producer = asyncio.create_task(read())
    try:
        first = True
        pending = []
        while True:
            item = pending.pop() if pending else await queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                raise item
            group = [item]
            size = len(item)
            # Keep locally blocked text out of other paragraphs' context.
            if not first and size < MAX_BATCH_CHARS and not _boundary_issue(item, ctx):
                while len(group) < MAX_BATCH and not queue.empty():
                    following = queue.get_nowait()
                    if (not isinstance(following, str) or size + len(following) > MAX_BATCH_CHARS
                            or _boundary_issue(following, ctx)):
                        pending.append(following)
                        break
                    group.append(following)
                    size += len(following)
            yield group, before_call
            first = False
    finally:
        producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)
        if hasattr(stream, "aclose"):
            await stream.aclose()


async def _reviews(texts, ctx, bundle, runtime, guard):
    if len(texts) == 1 and (issue := _boundary_issue(texts[0], ctx)):
        return [([{"issue": issue}], False)]
    if runtime is None or not bundle["reading_fact_ids"]:
        return [([], False) for _ in texts]
    if guard:
        await guard()
    try:
        async with asyncio.timeout(CHECK_TIMEOUT):
            reports = await checker.reader_reports(texts, bundle, runtime)
    except Exception as exc:
        _stop_on_provider_error(exc)
        # A provider exception or malformed response may itself contain the candidate.
        return [([], False) for _ in texts]
    result = []
    for text, (issues, complete) in zip(texts, reports, strict=True):
        rules = checker._build_rule_based_report(plan={}, context_bundle=bundle, draft_content=text)
        result.append((issues, complete and rules["severity"] not in {"high", "critical"}))
    return result


async def _check_paragraph(seq, text, ctx, bundle, runtime, guard, report):
    issues, complete = report
    if issues:
        if guard:
            await guard()
        try:
            async with asyncio.timeout(CHECK_TIMEOUT):
                fixed = await spot_fix(text, issues, bundle, runtime) if runtime else ""
            fixed = _without_echo(fixed, ctx.tail)
            if bundle["recent_paragraphs"]:
                fixed = _without_echo(fixed, bundle["recent_paragraphs"][-1])
            if fixed and fixed != text and len(fixed.splitlines()) == 1:
                [(issues, complete)] = await _reviews([fixed], ctx, bundle, runtime, guard)
                text = fixed
        except Exception as exc:
            _stop_on_provider_error(exc)
            complete = False
        if issues or not complete:
            return ReaderEvent(seq=seq, kind="blocked", review_status="blocked", reason="conflict")
    evidence = [eid for fact in model_facts(ctx) for eid in fact.evidence_ids]
    if not complete or not ctx.verified or not evidence:
        return ReaderEvent(seq=seq, kind="unverified", text=text, review_status="unverified")
    return ReaderEvent(seq=seq, kind="segment", text=text, evidence_ids=evidence, review_status="checked")


def _interrupted(seq: int, mode="serial") -> ReaderEvent:
    return ReaderEvent(seq=seq, kind="blocked", review_status="blocked",
                       reason="incomplete" if mode == "short" else "interrupted")


async def checked_segments(
    stream: AsyncIterator[str], context: ReadingContext, *, runtime_config: dict | None = None, guard=None,
) -> AsyncIterator[ReaderEvent]:
    """With no model configured, only local checks are possible. Never imply verification."""
    bundle = reading_bundle(context)
    recent = bundle["recent_paragraphs"] = []
    seq = 1
    yield ReaderEvent(seq=seq, kind="progress")
    unverified = False
    delivered = 0
    try:
        async with aclosing(_ready_batches(stream, context, guard)) as batches:
            async for group, before_call in batches:
                reports = await _reviews(group, context, bundle, runtime_config, before_call)
                for i, text in enumerate(group):
                    event = await _check_paragraph(seq + 1, text, context, bundle, runtime_config, before_call, reports[i])
                    if context.mode == "short" and event.text:
                        delivered += len(event.text)
                        if delivered > SHORT_MAX_CHARS or SHORT_END in event.text:
                            raise _IncompleteShort()
                    seq = event.seq
                    yield event
                    if event.kind == "blocked":
                        return
                    recent[:] = "\n".join([*recent[-1:], event.text])[-400:].splitlines()
                    unverified |= event.kind == "unverified"
                    if event.text != text and i + 1 < len(group):
                        # A successful repair changes the context used to check later lines.
                        reports[i + 1:] = await _reviews(group[i + 1:], context, bundle, runtime_config, before_call)
    except Exception as exc:
        reason = failure_kind(exc)
        if context.mode == "short" and reason == "connection":
            yield _interrupted(seq + 1, context.mode)
        elif reason in {"credentials", "quota", "model", "throttled", "connection"}:
            yield ReaderEvent(seq=seq + 1, kind="blocked", review_status="blocked", reason=reason)
        else:
            yield _interrupted(seq + 1, context.mode)
        return
    if seq == 1 or (context.mode == "short" and not _closed_ending(recent[-1])):
        yield _interrupted(seq + 1, context.mode)
    else:
        yield ReaderEvent(seq=seq + 1, kind="done", review_status="unverified" if unverified else "checked")


async def _validate_source(db, run, epoch, *, lock=False):
    # Validate the original pin even after a switch. T8 checks the current
    # stamp before adoption. Readers may still compare non-revoked history.
    stamp = run.snapshot["stamp"]
    if stamp["revision_id"] is not None:
        library = await _library(db, run.owner_id, stamp["revision_id"], lock=lock)
        epoch += await _epoch(db, run.owner_id, run.project_id, library.id, stamp["revision_id"])
    if epoch != stamp["source_epoch"]:
        raise HTTPException(409, {"code": "stale_context", "changes": ["source_epoch"]})


async def find_run(db: AsyncSession, owner_id: str, run_id: str, *, lock=False, validate=False) -> ReadingRun:
    # Read the asset epoch with the run. Streaming guards run for every published event.
    query = (select(ReadingRun, ProjectBinding.asset_epoch, ProjectBinding.project_only)
             .join(Project, Project.id == ReadingRun.project_id)
             .join(ProjectBinding, ProjectBinding.project_id == Project.id)
             .join(User, User.id == ReadingRun.owner_id)
             .where(ReadingRun.id == run_id, ReadingRun.owner_id == owner_id,
                    Project.owner_id == owner_id, User.is_active).execution_options(populate_existing=True))
    row = (await db.execute(query.with_for_update(of=ReadingRun) if lock else query)).one_or_none()
    if not row:
        raise HTTPException(404, "Run not found")
    run, epoch, project_only = row
    if validate:
        if project_only != (run.snapshot["stamp"]["revision_id"] is None):
            raise HTTPException(404, "Story not found")
        await _validate_source(db, run, epoch, lock=lock)
    return run


async def owned_run(db: AsyncSession, owner_id: str, run_id: str, *, lock=False) -> ReadingRun:
    return await find_run(db, owner_id, run_id, lock=lock, validate=True)


async def start_run(db: AsyncSession, owner_id: str, request: StartRun) -> str:
    if not settings.OUKI_READER_ENABLED:
        raise HTTPException(403, "Reader disabled")
    payload = request.model_dump(exclude={"request_id"})
    if request.mode == "serial":
        default = await db.scalar(select(ProjectBinding.mode).join(Project, Project.id == ProjectBinding.project_id)
                                  .where(Project.id == request.project_id, Project.owner_id == owner_id))
        if default == "short":
            if "mode" in request.model_fields_set:
                raise HTTPException(409, "短篇作品不能按连载发起")
            payload["mode"] = default
    if request.opening_id is None:
        payload.pop("opening_id")
    run_id = await reading_jobs.enqueue(db, "reader", owner_id, request.request_id, payload)
    if await db.get(ReadingRun, run_id):
        await owned_run(db, owner_id, run_id)
        return run_id
    ctx = await resolve_context(db, owner_id, StoryPoint(**payload), mode=payload["mode"])
    db.add(ReadingRun(id=run_id, owner_id=owner_id, project_id=request.project_id,
                      chapter_id=request.chapter_id, snapshot=ctx.model_dump(mode="json")))
    await db.flush()
    if ctx.opening:
        # Revision zero is a seed. Until edited, visible generated segments follow it.
        db.add(ReaderDraft(run_id=run_id, draft_version=0, visible_seq=0, text=ctx.opening))
        await db.flush()
    return run_id


def draft_view(draft: ReaderDraft) -> DraftView:
    return DraftView(draft_id=draft.id, draft_version=draft.draft_version,
                     visible_seq=draft.visible_seq, text=draft.text)


async def read_run(db: AsyncSession, owner_id: str, run_id: str, *, after=0, limit=None) -> RunView:
    run = await owned_run(db, owner_id, run_id)
    query = (select(ReadingEvent.payload).where(
        ReadingEvent.run_id == run_id, ReadingEvent.seq > after, ReadingEvent.seq <= run.last_seq,
    ).order_by(ReadingEvent.seq).limit(limit))
    events = (await db.scalars(query)).all()
    draft = result = None
    if limit is None:
        draft = await db.scalar(select(ReaderDraft).filter_by(run_id=run_id))
        result = await db.scalar(select(ReaderReceipt.result).filter_by(run_id=run_id)
                                 .order_by((ReaderReceipt.result["kind"].as_string() == "undo").desc()))
    return RunView(run_id=run_id, status=run.status, project_id=run.project_id, chapter_id=run.chapter_id,
                   mode=run.snapshot.get("mode", "serial"),
                   stamp=run.snapshot["stamp"], last_seq=run.last_seq, events=events, action=result,
                   draft=draft_view(draft) if draft else None)


def _append(db, run, event):
    if run.status in TERMINAL or run.last_seq + 1 != event.seq:
        raise HTTPException(409, "Run has advanced")
    run.last_seq = event.seq
    run.status = event.kind if event.kind in TERMINAL else "running"
    db.add(ReadingEvent(run_id=run.id, seq=event.seq, payload=event.model_dump(mode="json")))


async def cancel_run(db: AsyncSession, owner_id: str, run_id: str) -> str:
    job = await db.scalar(select(ReadingJob).filter_by(id=run_id, owner_id=owner_id, kind="reader").with_for_update())
    if not job:
        raise HTTPException(404, "Run not found")
    run = await owned_run(db, owner_id, run_id, lock=True)
    if run.status not in TERMINAL:
        job.status = "cancelled"
        _append(db, run, ReaderEvent(seq=run.last_seq + 1, kind="cancelled", review_status="cancelled"))
    return run.status


async def _publish(job, event):
    # All publishers and cancellation acquire the job before the candidate.
    # Check the database clock again after any waits for the run/library.
    async with async_session.begin() as db:
        active = select(ReadingJob.id).where(*reading_jobs.active_attempt(job))
        if not await db.scalar(active.with_for_update()):
            return False
        run = await owned_run(db, job.owner_id, job.id, lock=True)
        if not await db.scalar(active):
            return False
        _append(db, run, event)
        return True


async def _produce(job, context, config):
    async def guard():
        await _check_attempt(job)

    short = context.mode == "short"
    prompt = reading_prompt(context)
    stream = ai_service.generate_plain_text_stream(
        None, text=prompt if short else writer_prompt(prompt, "每段独占一行。直接写下一句，禁止复述承接点。", {}),
        instruction=SHORT_WRITER_PROMPT if short else WRITER_SYSTEM_PROMPT, runtime_config=config, retry=False,
        **writer_options({"owner_id": job.owner_id, "max_tokens": 4000 if short else 2000}),
    )
    checked = checked_segments(stream, context, runtime_config=config, guard=guard)
    async with aclosing(stream), aclosing(checked) as events:
        async for event in events:
            if not await _publish(job, event):
                return


async def _check_attempt(job):
    async with async_session() as read:
        if not await read.scalar(select(ReadingJob.id).where(*reading_jobs.active_attempt(job))):
            raise HTTPException(409, "Inactive attempt")
        await owned_run(read, job.owner_id, job.id)


async def _failed(db, job):
    """Called only with the failed queue row locked, including on lease exhaustion."""
    run = await db.scalar(select(ReadingRun).filter_by(id=job.id, owner_id=job.owner_id).with_for_update())
    if run and run.status not in TERMINAL:
        _append(db, run, _interrupted(run.last_seq + 1, run.snapshot.get("mode")))


@reading_jobs.register("reader", timeout=185, on_failure=_failed)
async def generate_run(db: AsyncSession, job: ReadingJob) -> dict:
    async with async_session() as read:
        run = await owned_run(read, job.owner_id, job.id)
        if run.status in TERMINAL:
            return {}
        context = ReadingContext.model_validate(run.snapshot)
    if not settings.OUKI_READER_ENABLED:
        await _publish(job, ReaderEvent(seq=run.last_seq + 1, kind="cancelled", review_status="cancelled"))
        return {}
    if run.last_seq:
        # Never splice a new generation onto a committed prefix after a crash.
        await _publish(job, _interrupted(run.last_seq + 1, context.mode))
        return {}

    try:
        async with async_session() as read:
            config = await ai_service.resolve_runtime_config(read, None, None, job.owner_id)
    except HTTPException:
        await _publish(job, ReaderEvent(seq=1, kind="blocked", review_status="blocked", reason="configuration"))
        return {}
    except Exception:
        await _publish(job, _interrupted(1, context.mode))
        return {}
    task = asyncio.create_task(_produce(job, context, config))
    try:
        async with asyncio.timeout(180):
            while not task.done():
                # Cross-process cancellation also interrupts a stalled upstream read.
                await asyncio.wait({task}, timeout=0.4)
                if not task.done():
                    await _check_attempt(job)
            await task
    except TimeoutError:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        async with async_session() as read:
            run = await owned_run(read, job.owner_id, job.id)
        if run.status not in TERMINAL:
            await _publish(job, _interrupted(run.last_seq + 1, context.mode))
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    return {}
