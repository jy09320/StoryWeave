"""Derived reading views never replace manual memories or become canon facts."""

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select

from app.core.database import async_session
from app.models import Chapter, ChapterMemory, ProjectBinding, ProjectRule
from app.models.reading import ReadingJob, ReadingMemory
from app.schemas.reading import StoryPoint
from app.services.ai_service import ai_service
from app.services.canon_refresh import source_epoch
from app.services.chapter_chunk_service import chapter_chunk_service
from app.services.chapter_memory_service import _MEMORY_EXTRACTION_PROMPT, chapter_memory_service
from app.services.reading_context import ACCEPTED, active_chapters, reading_prompt, resolve_context
from app.services.reading_jobs import register
from app.services.story_memory_service import story_memory_service
from app.services.story_revisions import lock_story

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MemoryView:
    available: bool = False
    revision_id: str | None = None
    state_version: int | None = None
    updated_at: datetime | None = None
    payload: dict = field(default_factory=dict)
    chunks: list[dict] = field(default_factory=list)

    @property
    def fact_ids(self):
        return [chunk["id"] for chunk in self.chunks]


async def current_memory(db, owner_id, project_id, chapter_id) -> MemoryView:
    epoch = await source_epoch(db, owner_id, project_id)
    row = (await db.execute(
        select(ReadingMemory.chapters[chapter_id], ReadingMemory.updated_at, ReadingMemory.state_version)
        .join(ProjectBinding, ProjectBinding.project_id == ReadingMemory.project_id)
        .where(ReadingMemory.project_id == project_id, ReadingMemory.source_epoch == epoch,
               ReadingMemory.state_version == ProjectBinding.state_version)
    )).one_or_none()
    if not row or not row[0]:
        return MemoryView()
    item = row[0]
    return MemoryView(available=True, updated_at=row.updated_at, state_version=row.state_version,
                      revision_id=item["revision_id"], payload=item["payload"], chunks=item["chunks"])


async def _extract(config, context, plain_text):
    from app.services.llm_providers import get_provider

    provider = get_provider(ai_service._resolve_provider_id(config.get("service"), config["provider"]))
    prompt = reading_prompt(context) + "\n只从本章正文抽取记忆，跳过未来安排和参考设定。\n" + plain_text[:8000]
    raw = await provider.generate_text(
        api_key=config["api_key"], base_url=config["base_url"], model=config["model_id"],
        messages=ai_service._build_messages(_MEMORY_EXTRACTION_PROMPT, prompt),
        temperature=0.2, max_tokens=1800,
    )
    try:
        result = json.loads(raw)
        return result if isinstance(result, dict) else {}
    except ValueError:
        return {}


async def _prefix_keys(db, binding, epoch, rows):
    """Only reuse an extraction if the pin, rules and entire preceding story still match."""
    rules = await db.execute(
        select(ProjectRule.id, ProjectRule.subject_id, ProjectRule.field, ProjectRule.value,
               ProjectRule.valid_from, ProjectRule.locked)
        .filter_by(project_id=binding.project_id).order_by(ProjectRule.id)
    )
    inputs = [binding.project_only, binding.revision_id, binding.canon_cutoff, binding.divergence_at,
              binding.asset_epoch, epoch, [tuple(r) for r in rules]]
    digest = hashlib.sha256(json.dumps(inputs).encode())
    keys = {}
    for row in rows:
        digest.update(json.dumps([row.id, row.order_index, row.revision_id]).encode())
        keys[row.id] = digest.hexdigest()
    return keys


def _located_chunks(row, names):
    chunks = chapter_chunk_service._build_chunk_payloads(
        plain_text=row.plain_text, chapter_title="", chapter_order=row.order_index, character_names=names)
    located = []
    cursor = 0
    for chunk in chunks:
        # The legacy splitter normalizes spaces. Re-anchor the whole excerpt
        # against this revision in order, never trust guessed offsets.
        pattern = r"\s+".join(map(re.escape, chunk["content"].split()))
        match = re.compile(pattern).search(row.plain_text, cursor)
        if match:
            cursor = match.end()
            located.append(dict(chunk, id=f"{row.revision_id}:{match.start()}:{cursor}",
                                content=match.group(), start_offset=match.start(), end_offset=cursor))
    return located


def _derive(rows, target, extracted, names, keys, previous):
    chapters, memories, orders = {}, [], {}
    for row in rows:
        old = previous.get(row.id, {})
        if old.get("prefix") == keys[row.id] and not (row.id == target and extracted):
            chapters[row.id] = old
        else:
            chapter = Chapter(id=row.id, title="", plain_text=row.plain_text)
            visible_names = names if row.id == target else []
            payload = chapter_memory_service._normalize_payload(
                extracted if row.id == target else {}, chapter=chapter, character_names=visible_names)
            chapters[row.id] = dict(revision_id=row.revision_id, payload=payload,
                                    prefix=keys[row.id], chunks=_located_chunks(row, visible_names))
        memories.append(ChapterMemory(chapter_id=row.id, **chapters[row.id]["payload"]))
        orders[row.id] = row.order_index
    story = story_memory_service._build_story_payload(memories, chapter_index_map=orders)
    return chapters, story


@register("memory", timeout=90)
async def rebuild(db, job: ReadingJob) -> dict:
    project_id = job.payload["project_id"]
    version = job.payload["state_version"]
    target = job.payload["chapter_id"]
    config = context = None
    # Queue owns the final write transaction. Close this separate read
    # transaction before dispatching any external request.
    async with async_session() as read:
        epoch = await source_epoch(read, job.owner_id, project_id)
        binding = await read.get(ProjectBinding, project_id)
        if not binding or version != binding.state_version:
            return {"obsolete": True}
        active = active_chapters(project_id).c
        rows = (await read.execute(
            select(active.id, active.order_index, active.revision_id, active.plain_text)
            .where(active.status.in_(ACCEPTED), active.revision_id.is_not(None), active.plain_text != "")
            .order_by(active.order_index, active.id)
        )).all()
        keys = await _prefix_keys(read, binding, epoch, rows)
        previous = await read.scalar(select(ReadingMemory.chapters).filter_by(project_id=project_id)) or {}
        changed = next((row for row in rows if row.id == target), None)
        if changed:
            if len(changed.plain_text.strip()) >= 200:
                try:
                    config = await ai_service.resolve_runtime_config(read, None, None, job.owner_id)
                except HTTPException:
                    # Local derivation remains available without a model.
                    config = None
            try:
                context = await resolve_context(read, job.owner_id, StoryPoint(project_id=project_id, chapter_id=target))
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                return {"obsolete": True}
            stamp = context.stamp
            if (stamp.state_version, stamp.source_epoch, stamp.chapter_revision_id) != (version, epoch, changed.revision_id):
                return {"obsolete": True}

    extracted = {}
    if config:
        try:
            extracted = await _extract(config, context, changed.plain_text)
        except Exception as exc:
            logger.warning("Memory extraction unavailable (%s)", type(exc).__name__)
    names = sorted({fact.name for fact in context.facts}) if context else []
    chapters, story = await asyncio.to_thread(_derive, rows, target, extracted, names, keys, previous)
    try:
        await lock_story(db, job.owner_id, project_id, version)
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        return {"obsolete": True}
    if epoch != await source_epoch(db, job.owner_id, project_id, lock=True):
        return {"obsolete": True}
    await db.merge(ReadingMemory(project_id=project_id, state_version=version,
                                 source_epoch=epoch, chapters=chapters, story=story))
    return {"state_version": version}
