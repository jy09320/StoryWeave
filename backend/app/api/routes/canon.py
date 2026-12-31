from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routes.projects import prepare_project
from app.core.database import get_db
from app.models import ProjectBinding, ReadingJob, User
from app.models.canon import StoryStartRequest
from app.schemas.canon import (
    EvidenceView, ImportPreview, ImportRequest, ImportScope, JobView, LibraryChoice, RefreshJobs,
    RefreshRequest, RevisionDiff, StartStory, StoryStart, StoryState, SwitchRevision,
)
from app.schemas.project import ProjectCreate
from app.services import canon_refresh
from app.services.canon_library import (
    library_choices, parse_wish, payload_hash, queue_initial_lookup, replay_start, resolve_revision,
)
from app.services.canon_ingest import apply_import, get_import, ingest, ingest_upload

def _private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(dependencies=[Depends(_private)])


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
    await queue_initial_lookup(db, owner_id, choice)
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
    _, preview = await get_import(db, current_user.id, import_id)
    return preview


@router.post("/imports/{import_id}/apply")
async def confirm_rules(
    import_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ImportPreview:
    preview = await apply_import(db, current_user.id, import_id)
    await db.commit()
    return preview


@router.get("/stories/{project_id}")
async def current_story(
    project_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> StoryState:
    return await canon_refresh.story_state(db, current_user.id, project_id)


@router.get("/jobs/{job_id}")
async def job_status(
    job_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> JobView:
    job = await db.scalar(select(ReadingJob).filter_by(id=job_id, owner_id=current_user.id))
    if not job:
        raise HTTPException(404, "Job not found")
    return JobView.model_validate(job)


@router.post("/libraries/{library_id}/refresh")
async def refresh_library(
    library_id: str, data: RefreshRequest | None = None,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> RefreshJobs:
    result = await canon_refresh.request_refresh(db, current_user.id, library_id, data or RefreshRequest())
    await db.commit()
    return result


@router.get("/revisions/{revision_id}/diff")
async def revision_diff(
    revision_id: str, project_id: str | None = None,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> RevisionDiff:
    return await canon_refresh.revision_diff(db, current_user.id, revision_id, project_id)


@router.post("/revisions/{revision_id}/confirm")
async def confirm_revision(
    revision_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> dict:
    revision = await canon_refresh.confirm_revision(db, current_user.id, revision_id)
    await db.commit()
    return {"revision_id": revision.id, "status": revision.status}


@router.post("/stories/{project_id}/switch")
async def switch_revision(
    project_id: str, data: SwitchRevision,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> StoryStart:
    result = await canon_refresh.switch_revision(db, current_user.id, project_id, data)
    await db.commit()
    return result


@router.post("/sources/{source_id}/revoke")
async def revoke_source(
    source_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> dict:
    await canon_refresh.revoke_source(db, current_user.id, source_id)
    await db.commit()
    return {"source_id": source_id, "revoked": True}


@router.get("/evidence/{evidence_id}")
async def read_evidence(
    evidence_id: str, project_id: str | None = None,
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user),
) -> EvidenceView:
    return await canon_refresh.evidence_view(db, current_user.id, evidence_id, project_id)
