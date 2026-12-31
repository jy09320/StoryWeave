"""All bound chapter changes are staged in the caller's transaction."""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Chapter, ChapterMemory, ChapterVersion, MemoryEvidenceLink, Project, ProjectBinding,
    StoryEntity, StoryEvent, StoryOpenLoop, StoryRelation,
)
from app.models.project import generate_ulid
from app.models.reading import StoryHead, StoryRevision
from app.services.reading_jobs import enqueue


@dataclass(frozen=True)
class StoryChange:
    project_id: str
    chapter_id: str
    expected_version: int | None
    operation: str
    content: str | None = None
    plain_text: str | None = None
    # The legacy editor supports partial updates, including an explicit null.
    patch: dict | None = None


@dataclass(frozen=True)
class SavedRevision:
    chapter_id: str
    revision_id: str
    state_version: int


async def lock_story(db, owner_id, project_id, expected_version) -> ProjectBinding:
    binding = await db.scalar(
        select(ProjectBinding).join(Project, Project.id == ProjectBinding.project_id)
        .where(Project.owner_id == owner_id, Project.id == project_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if not binding:
        raise HTTPException(404, "Story not found")
    if expected_version != binding.state_version:
        raise HTTPException(409, {"code": "stale_context", "state_version": binding.state_version})
    return binding


async def get_revision(db, owner_id, project_id, revision_id) -> StoryRevision:
    revision = await db.scalar(
        select(StoryRevision).join(Project)
        .where(Project.owner_id == owner_id, Project.id == project_id, StoryRevision.id == revision_id)
    )
    if not revision:
        raise HTTPException(404, "Revision not found")
    return revision


def _snapshot(db, chapter, operation, previous_id=None, archive=None):
    revision = StoryRevision(
        id=generate_ulid(), project_id=chapter.project_id, chapter_id=chapter.id,
        previous_id=previous_id, operation=operation, content=chapter.content,
        plain_text=chapter.plain_text, status=chapter.status, archive=archive,
    )
    db.add(revision)
    return revision.id


async def _archive_before_delete(db, chapter):
    """Keep originals and old graph endpoints before CASCADE and SET NULL fire."""
    async def rows(model, *conditions):
        return (await db.scalars(select(func.to_jsonb(model.__table__.table_valued()))
                                 .select_from(model).where(*conditions))).all()

    cid = chapter.id
    graph = {}
    for model in (StoryEntity, StoryOpenLoop, StoryEvent, StoryRelation):
        reference = (model.chapter_id == cid if hasattr(model, "chapter_id") else
                     (model.first_seen_chapter_id == cid) | (model.last_seen_chapter_id == cid))
        graph[model.__tablename__] = await rows(model, model.project_id == chapter.project_id, reference)
    return dict(chapter=(await rows(Chapter, Chapter.id == cid))[0],
                memory=next(iter(await rows(ChapterMemory, ChapterMemory.chapter_id == cid,
                                            ChapterMemory.project_id == chapter.project_id)), None),
                versions=await rows(ChapterVersion, ChapterVersion.chapter_id == cid),
                evidence=await rows(MemoryEvidenceLink, MemoryEvidenceLink.source_chapter_id == cid),
                graph=graph)


async def _advance(db, owner_id, binding, chapter_id):
    # A version mismatch invalidates the entire derived view immediately,
    # including the effects of this chapter on all following chapters.
    binding.state_version += 1
    await db.flush()
    await enqueue(db, "memory", owner_id, f"{binding.project_id}:{binding.state_version}",
                  dict(project_id=binding.project_id, state_version=binding.state_version, chapter_id=chapter_id))


async def register_empty_chapters(db, owner_id, binding, chapters):
    """A bulk append changes ordering once, with a baseline for each new chapter."""
    if not chapters:
        return []
    saved = await write_revision(db, owner_id, StoryChange(
        binding.project_id, chapters[0].id, binding.state_version, "create", patch={}))
    heads = [StoryHead(chapter_id=c.id, revision_id=_snapshot(db, c, "baseline")) for c in chapters[1:]]
    await db.flush()
    db.add_all(heads)
    return [saved.revision_id, *(head.revision_id for head in heads)]


async def _delete_chapter(db, chapter, previous_id):
    archive = await _archive_before_delete(db, chapter)
    revision_id = _snapshot(db, chapter, "delete", previous_id, archive)
    await db.delete(chapter)
    await db.flush()
    others = await db.scalars(select(Chapter).filter_by(project_id=chapter.project_id)
                              .order_by(Chapter.order_index, Chapter.id))
    for index, item in enumerate(others, 1):
        item.order_index = index
    return revision_id


async def _update_manual_memory(db, chapter, revision_id, patch):
    memory = await db.scalar(select(ChapterMemory).filter_by(project_id=chapter.project_id, chapter_id=chapter.id)
                             .execution_options(populate_existing=True))
    if not memory:
        memory = ChapterMemory(project_id=chapter.project_id, chapter_id=chapter.id)
        db.add(memory)
    else:
        if all(getattr(memory, key) == value for key, value in patch.items()):
            return False
        original = await db.scalar(select(func.to_jsonb(ChapterMemory.__table__.table_valued()))
                                   .select_from(ChapterMemory).where(ChapterMemory.id == memory.id))
        _snapshot(db, chapter, "manual", revision_id, {"memory": original})
    for key, value in patch.items():
        setattr(memory, key, [] if value is None and not key.startswith("summary_") else value)
    return True


async def _update_body(db, owner_id, chapter, head, change):
    if change.operation == "undo":
        current = await get_revision(db, owner_id, chapter.project_id, head.revision_id)
        if not current.previous_id:
            raise HTTPException(409, "No earlier chapter revision")
        previous = await get_revision(db, owner_id, chapter.project_id, current.previous_id)
        values = dict(content=previous.content, plain_text=previous.plain_text, status=previous.status)
    elif change.patch is None:
        values = dict(content=change.content, plain_text=change.plain_text, status="done")
    else:
        values = change.patch.copy()
        values.pop("word_count", None)
        # Never carry over the stale counterpart of a single-field edit.
        if "content" in values and "plain_text" not in values and values["content"] != chapter.content:
            values["plain_text"] = None
        if "plain_text" in values and "content" not in values and values["plain_text"] != chapter.plain_text:
            values["content"] = None
    changes = {key: value for key, value in values.items() if getattr(chapter, key) != value}
    if not changes and change.operation != "create":
        return False
    if {"content", "plain_text"} & changes.keys() and (chapter.content or chapter.plain_text):
        db.add(ChapterVersion(chapter_id=chapter.id, content=chapter.content or "",
                              plain_text=chapter.plain_text, word_count=chapter.word_count,
                              change_note="Auto-saved before update"))
    for key, value in changes.items():
        setattr(chapter, key, value)
    if {"content", "plain_text", "status"} & changes.keys():
        chapter.word_count = len(chapter.plain_text or "")
        revision_id = _snapshot(db, chapter, change.operation, head.revision_id)
        await db.flush()
        head.revision_id = revision_id
    return True


async def write_revision(db: AsyncSession, owner_id: str, change: StoryChange) -> SavedRevision:
    binding = await lock_story(db, owner_id, change.project_id, change.expected_version)
    chapter = await db.scalar(select(Chapter).filter_by(project_id=change.project_id, id=change.chapter_id)
                              .execution_options(populate_existing=True))
    if not chapter:
        raise HTTPException(404, "Chapter not found")
    head = await db.get(StoryHead, chapter.id, populate_existing=True)
    if head is None:
        head = StoryHead(chapter_id=chapter.id, revision_id=_snapshot(db, chapter, "baseline"))
    changed = True
    operation = change.operation
    if operation == "delete":
        revision_id = await _delete_chapter(db, chapter, head.revision_id)
    else:
        if operation in {"save", "accept", "undo", "create"}:
            changed = await _update_body(db, owner_id, chapter, head, change)
        elif operation == "reorder":
            chapters = list(await db.scalars(select(Chapter).filter_by(project_id=change.project_id)
                                              .execution_options(populate_existing=True)))
            order = change.patch
            if set(order) != {c.id for c in chapters} or len(set(order.values())) != len(chapters):
                raise HTTPException(400, "Invalid chapter order")
            changed = any(c.order_index != order[c.id] for c in chapters)
            for item in chapters:
                item.order_index = order[item.id]
        elif operation == "manual":
            changed = await _update_manual_memory(db, chapter, head.revision_id, change.patch)
        elif operation != "refresh":
            raise HTTPException(422, "Unknown revision operation")
        revision_id = head.revision_id
        await db.flush()
        db.add(head)
    if changed:
        await _advance(db, owner_id, binding, chapter.id)
    return SavedRevision(chapter.id, revision_id, binding.state_version)
