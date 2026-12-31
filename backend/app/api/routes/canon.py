from fastapi import APIRouter, Depends, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routes.projects import prepare_project
from app.core.database import get_db
from app.models import ProjectBinding, User
from app.models.canon import StoryStartRequest
from app.schemas.canon import ImportPreview, ImportRequest, ImportScope, LibraryChoice, StartStory, StoryStart
from app.schemas.project import ProjectCreate
from app.services.canon_library import library_choices, parse_wish, payload_hash, replay_start, resolve_revision
from app.services.canon_ingest import apply_import, get_import, ingest, ingest_upload

router = APIRouter()


@router.get("/libraries")
async def list_libraries(
    title: str = Query(min_length=1, max_length=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[LibraryChoice]:
    return await library_choices(db, current_user.id, title.strip())


@router.post("/stories")
async def start_story(
    data: StartStory,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StoryStart:
    owner_id = current_user.id
    if previous := await replay_start(db, owner_id, data):
        return previous

    choice = await resolve_revision(db, owner_id, data)
    rules = parse_wish(data)
    project, first = await prepare_project(
        db, owner_id, ProjectCreate(title=data.title, type="fanfiction", source_work=data.title, premise=data.wish)
    )
    binding = ProjectBinding(project_id=project.id, revision_id=choice.revision_id,
                             canon_cutoff=data.canon_cutoff or 0, divergence_at=data.divergence_at, state_version=0)
    db.add(binding)
    for rule in rules:
        rule.project_id = project.id
    db.add_all(rules)
    result = StoryStart(project_id=project.id, chapter_id=first.id, revision_id=binding.revision_id,
                        state_version=binding.state_version, lookup_pending=choice.status == "empty")
    db.add(StoryStartRequest(owner_id=owner_id, request_id=data.request_id, payload_hash=payload_hash(data),
                             **result.model_dump()))
    await db.commit()
    return result


@router.post("/imports")
async def preview_import(
    data: ImportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImportPreview:
    preview = await ingest(db, current_user.id, data)
    await db.commit()
    return preview


@router.post("/imports/file")
async def preview_file(
    file: UploadFile,
    project_id: str = Form(...),
    scope: ImportScope = Form("project"),
    source_version: str = Form("1", min_length=1, max_length=200),
    revision_id: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImportPreview:
    preview = await ingest_upload(db, current_user.id, project_id, file, scope, source_version, revision_id)
    await db.commit()
    return preview


@router.get("/imports/{import_id}")
async def read_import(
    import_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImportPreview:
    source = await get_import(db, current_user.id, import_id)
    return ImportPreview.model_validate(source.preview)


@router.post("/imports/{import_id}/apply")
async def confirm_rules(
    import_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImportPreview:
    preview = await apply_import(db, current_user.id, import_id)
    await db.commit()
    return preview
