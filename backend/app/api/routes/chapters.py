import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.project import Chapter, ChapterMemory, ChapterVersion, DocumentChunk, Project
from app.models.user import User
from app.models.canon import ProjectBinding
from app.models.reading import StoryHead
from app.schemas.project import (
    ChapterCreate,
    ChapterMemoryResponse,
    ChapterMemoryUpdate,
    ChapterReorderItem,
    ChapterResponse,
    ChapterUpdate,
    ChapterVersionResponse,
)
from app.services.chapter_chunk_service import chapter_chunk_service
from app.services.chapter_memory_service import chapter_memory_service
from app.services.story_graph_service import story_graph_service
from app.services.story_memory_service import story_memory_service
from app.services.reading_context import is_bound
from app.services.reading_memory import current_memory
from app.services.story_revisions import StoryChange, lock_story, write_revision

router = APIRouter()
logger = logging.getLogger(__name__)


async def _require_project(project_id: str, user_id: str, db: AsyncSession) -> Project:
    result = await db.execute(
        select(Project).where(Project.id == project_id, Project.owner_id == user_id)
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


async def _chapters(db, owner_id, condition):
    rows = await db.execute(
        select(Chapter, ProjectBinding.state_version, StoryHead.revision_id)
        .join_from(Chapter, Project, Project.id == Chapter.project_id)
        .outerjoin(ProjectBinding, ProjectBinding.project_id == Project.id)
        .outerjoin(StoryHead, StoryHead.chapter_id == Chapter.id)
        .where(condition, Project.owner_id == owner_id).order_by(Chapter.order_index, Chapter.id)
        .execution_options(populate_existing=True)
    )
    chapters = []
    for chapter, version, revision_id in rows:
        chapter.state_version = version
        chapter.revision_id = revision_id
        chapters.append(chapter)
    return chapters


async def _require_chapter(chapter_id: str, user_id: str, db: AsyncSession) -> Chapter:
    chapters = await _chapters(db, user_id, Chapter.id == chapter_id)
    if not chapters:
        raise HTTPException(status_code=404, detail="Chapter not found")
    return chapters[0]


async def _save(db, owner_id, chapter, version, operation, patch):
    saved = await write_revision(db, owner_id, StoryChange(
        chapter.project_id, chapter.id, version, operation, patch=patch))
    await db.refresh(chapter)
    chapter.state_version, chapter.revision_id = saved.state_version, saved.revision_id
    await db.commit()
    return chapter


async def _refresh_story_memory_for_chapter(
    db: AsyncSession,
    chapter: Chapter,
    *,
    raise_on_error: bool = False,
) -> None:
    if await is_bound(db, chapter.project_id):
        return
    try:
        await chapter_chunk_service.refresh_for_chapter(db, chapter_id=chapter.id)
        memory = await chapter_memory_service.refresh_for_chapter(db, chapter_id=chapter.id)
        await story_memory_service.refresh_for_project(
            db,
            project_id=chapter.project_id,
            updated_from_chapter_id=chapter.id if memory is not None else None,
        )
        await story_graph_service.refresh_for_project(db, project_id=chapter.project_id)
    except Exception:
        await db.rollback()
        # Context refresh is best-effort in Phase 2 and should not block chapter writes.
        logger.exception("Context refresh failed for chapter=%s", chapter.id)
        if raise_on_error:
            raise
        return


@router.get("/by-project/{project_id}", response_model=list[ChapterResponse])
async def list_chapters(
    project_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _require_project(project_id, current_user.id, db)
    return await _chapters(db, current_user.id, Chapter.project_id == project_id)


@router.post("/", response_model=ChapterResponse)
async def create_chapter(
    data: ChapterCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = await _require_project(data.project_id, current_user.id, db)
    if project.binding:
        await lock_story(db, current_user.id, project.id, data.expected_version)

    payload = data.model_dump(exclude={"expected_version"})
    if payload["order_index"] == 0:
        result = await db.execute(
            select(Chapter.order_index)
            .where(Chapter.project_id == data.project_id)
            .order_by(Chapter.order_index.desc())
            .limit(1)
        )
        last_index = result.scalar_one_or_none()
        payload["order_index"] = 1 if last_index is None else last_index + 1

    if project.binding:
        body = {key: payload.pop(key) for key in ("plain_text", "content")}
        chapter = Chapter(**payload)
        db.add(chapter)
        await db.flush()
        return await _save(db, current_user.id, chapter, data.expected_version, "create", body)
    chapter = Chapter(**payload)
    if data.plain_text:
        chapter.word_count = len(data.plain_text)
    db.add(chapter)
    await db.commit()
    await db.refresh(chapter)
    await _refresh_story_memory_for_chapter(db, chapter)
    await db.refresh(chapter)
    return chapter


@router.get("/{chapter_id}", response_model=ChapterResponse)
async def get_chapter(
    chapter_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await _require_chapter(chapter_id, current_user.id, db)


@router.put("/{chapter_id}", response_model=ChapterResponse)
async def update_chapter(
    chapter_id: str,
    data: ChapterUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chapter = await _require_chapter(chapter_id, current_user.id, db)

    update_data = data.model_dump(exclude_unset=True, exclude={"expected_version"})
    if chapter.state_version is not None:
        return await _save(db, current_user.id, chapter, data.expected_version, "save", update_data)
    if "plain_text" in update_data:
        update_data["word_count"] = len(update_data["plain_text"] or "")

    if chapter.content and "content" in update_data and update_data["content"] != chapter.content:
        version = ChapterVersion(
            chapter_id=chapter_id,
            content=chapter.content,
            plain_text=chapter.plain_text,
            word_count=chapter.word_count,
            change_note="Auto-saved before update",
        )
        db.add(version)

    for key, value in update_data.items():
        setattr(chapter, key, value)

    await db.commit()
    await db.refresh(chapter)
    if any(field in update_data for field in {"content", "plain_text", "summary", "notes", "status", "title"}):
        await _refresh_story_memory_for_chapter(db, chapter)
        await db.refresh(chapter)
    return chapter


@router.put("/reorder/{project_id}", response_model=list[ChapterResponse])
async def reorder_chapters(
    project_id: str,
    data: list[ChapterReorderItem],
    expected_version: int | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = await _require_project(project_id, current_user.id, db)
    if project.binding:
        order = {item.id: item.order_index for item in data}
        if not order or len(order) != len(data):
            raise HTTPException(400, "Invalid chapter order")
        await write_revision(db, current_user.id, StoryChange(
            project_id, data[0].id, expected_version, "reorder", patch=order))
        await db.commit()
        return await _chapters(db, current_user.id, Chapter.project_id == project_id)

    result = await db.execute(select(Chapter).where(Chapter.project_id == project_id))
    chapters = {chapter.id: chapter for chapter in result.scalars().all()}

    if len(chapters) != len(data):
        raise HTTPException(status_code=400, detail="Reorder payload does not match chapter count")

    for item in data:
        chapter = chapters.get(item.id)
        if not chapter:
            raise HTTPException(status_code=404, detail=f"Chapter not found: {item.id}")
        chapter.order_index = item.order_index

        chunk_result = await db.execute(select(DocumentChunk).where(DocumentChunk.chapter_id == item.id))
        for chunk in chunk_result.scalars().all():
            chunk.chapter_order = item.order_index

    await db.commit()

    updated = await db.execute(
        select(Chapter).where(Chapter.project_id == project_id).order_by(Chapter.order_index)
    )
    return updated.scalars().all()


@router.get("/{chapter_id}/versions", response_model=list[ChapterVersionResponse])
async def list_chapter_versions(
    chapter_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _require_chapter(chapter_id, current_user.id, db)

    result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.chapter_id == chapter_id)
        .order_by(ChapterVersion.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{chapter_id}/memory", response_model=ChapterMemoryResponse)
async def get_chapter_memory(
    chapter_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chapter = await _require_chapter(chapter_id, current_user.id, db)
    result = await db.execute(select(ChapterMemory).filter_by(chapter_id=chapter_id, project_id=chapter.project_id))
    memory = result.scalar_one_or_none()
    if chapter.state_version is not None:
        if memory:
            memory.state_version = chapter.state_version
        else:
            view = await current_memory(db, current_user.id, chapter.project_id, chapter_id)
            if view.available:
                return dict(id=view.revision_id, chapter_id=chapter_id, updated_at=view.updated_at,
                            state_version=view.state_version, **view.payload)
    if not memory:
        raise HTTPException(status_code=404, detail="Chapter memory not found")
    return memory


@router.put("/{chapter_id}/memory", response_model=ChapterMemoryResponse)
async def update_chapter_memory(
    chapter_id: str,
    data: ChapterMemoryUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chapter = await _require_chapter(chapter_id, current_user.id, db)
    patch = data.model_dump(exclude_unset=True, exclude={"expected_version"})
    if chapter.state_version is not None:
        saved = await write_revision(db, current_user.id, StoryChange(
            chapter.project_id, chapter_id, data.expected_version, "manual", patch=patch))
        memory = await db.scalar(select(ChapterMemory).filter_by(chapter_id=chapter_id, project_id=chapter.project_id))
        await db.refresh(memory)
        memory.state_version = saved.state_version
        await db.commit()
        return memory
    result = await db.execute(select(ChapterMemory).where(ChapterMemory.chapter_id == chapter_id))
    memory = result.scalar_one_or_none()
    if not memory:
        raise HTTPException(status_code=404, detail="Chapter memory not found")
    for key, value in patch.items():
        setattr(memory, key, value)
    await db.commit()
    await db.refresh(memory)
    try:
        await story_memory_service.refresh_for_project(
            db,
            project_id=chapter.project_id,
            updated_from_chapter_id=chapter.id,
        )
        await story_graph_service.refresh_for_project(db, project_id=chapter.project_id)
    except Exception:
        await db.rollback()
        logger.exception("Story memory refresh failed after manual memory update for chapter=%s", chapter_id)
    return memory


@router.post("/{chapter_id}/memory/refresh", response_model=ChapterMemoryResponse)
async def refresh_chapter_memory(
    chapter_id: str,
    expected_version: int | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chapter = await _require_chapter(chapter_id, current_user.id, db)
    if chapter.state_version is not None:
        saved = await write_revision(db, current_user.id, StoryChange(
            chapter.project_id, chapter_id, expected_version, "refresh"))
        await db.commit()
        return JSONResponse({"status": "queued", "state_version": saved.state_version}, status_code=202)
    try:
        await _refresh_story_memory_for_chapter(db, chapter, raise_on_error=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to refresh chapter memory") from exc
    result = await db.execute(select(ChapterMemory).where(ChapterMemory.chapter_id == chapter_id))
    memory = result.scalar_one_or_none()
    if not memory:
        raise HTTPException(status_code=422, detail="Chapter has no content to extract memory from")
    return memory


@router.delete("/{chapter_id}")
async def delete_chapter(
    chapter_id: str,
    expected_version: int | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chapter = await _require_chapter(chapter_id, current_user.id, db)

    project_id = chapter.project_id
    if chapter.state_version is not None:
        saved = await write_revision(db, current_user.id, StoryChange(project_id, chapter_id, expected_version, "delete"))
        await db.commit()
        return {"detail": "Deleted", "state_version": saved.state_version}
    await db.delete(chapter)
    await db.commit()

    result = await db.execute(
        select(Chapter).where(Chapter.project_id == project_id).order_by(Chapter.order_index)
    )
    chapters = result.scalars().all()
    for index, item in enumerate(chapters, start=1):
        item.order_index = index
    await db.commit()

    try:
        await story_memory_service.refresh_for_project(db, project_id=project_id, updated_from_chapter_id=None)
        await story_graph_service.refresh_for_project(db, project_id=project_id)
    except Exception:
        logger.exception("Story memory refresh failed after deleting chapter=%s", chapter_id)

    return {"detail": "Deleted"}
