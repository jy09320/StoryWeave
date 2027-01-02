from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, UploadFile
from starlette.datastructures import UploadFile as MultipartFile
from starlette.formparsers import MultiPartException, MultiPartParser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routes.projects import prepare_project
from app.core.database import get_db
from app.models import ProjectBinding, ReadingJob, User
from app.models.canon import StoryStartRequest
from app.schemas.canon import (
    ApplyAsset, AssetPreview, AssetReceipt, AssetSelection,
    EvidenceView, ImportPreview, ImportRequest, ImportScope, JobView, LibraryChoice, RefreshJobs,
    RefreshRequest, RevisionDiff, StartStory, StoryStart, StoryState, SwitchRevision,
)
from app.schemas.project import ProjectCreate
from app.services import canon_refresh, card_import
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


@router.post("/stories", response_model_exclude_defaults=True)
async def start_story(
    data: StartStory,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StoryStart:
    owner_id = current_user.id
    if previous := await replay_start(db, owner_id, data):
        return previous

    result = await _prepare_story(db, owner_id, data)
    await db.commit()
    return result


async def _prepare_story(db, owner_id, data):
    if data.project_only and (data.revision_id or data.edition or data.canon_cutoff or data.divergence_at is not None):
        raise HTTPException(422, "仅本篇不能指定原作版本或进度")
    choice = None if data.project_only else await resolve_revision(db, owner_id, data)
    rules = parse_wish(data)
    project, first = await prepare_project(
        db, owner_id, ProjectCreate(title=data.title, type="fanfiction",
                                    source_work=data.title if choice else None, premise=data.wish),
        single_chapter=data.mode == "short",
    )
    binding = ProjectBinding(project_id=project.id, revision_id=choice.revision_id if choice else None,
                             project_only=data.project_only, mode=data.mode,
                             canon_cutoff=data.canon_cutoff or 0, divergence_at=data.divergence_at, state_version=0)
    db.add(binding)
    for rule in rules:
        rule.project_id = project.id
    db.add_all(rules)
    result = StoryStart(project_id=project.id, chapter_id=first.id, revision_id=binding.revision_id,
                        project_only=data.project_only, state_version=binding.state_version, mode=data.mode,
                        lookup_pending=bool(choice and choice.status == "empty"))
    db.add(StoryStartRequest(owner_id=owner_id, request_id=data.request_id, payload_hash=payload_hash(data),
                             **result.model_dump(exclude={"mode"})))
    if choice:
        await queue_initial_lookup(db, owner_id, choice)
    await db.flush()
    return result


async def _upload(request: Request, schema):
    # Bound the entire request before the multipart parser can spool a file to disk.
    limit = card_import.MAX_UPLOAD + 65536

    async def bounded_body():
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise MultiPartException("too large")
            yield chunk

    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "multipart/form-data":
        raise HTTPException(422, "请上传角色卡或世界书文件")
    parser = MultiPartParser(request.headers, bounded_body(), max_files=1, max_fields=2)
    parser.max_file_size = parser.spool_max_size = limit
    try:
        form = await parser.parse()
    except MultiPartException as exc:
        if exc.message == "too large":
            raise HTTPException(413, "文件不能超过 8 MiB")
        raise HTTPException(422, "上传表单无效")
    except (ValueError, KeyError):
        raise HTTPException(422, "上传表单损坏")
    try:
        project_id, file = form.get("project_id"), form.get("file")
        if (len(form.multi_items()) != len(form) or set(form) - {"project_id", "file", "selection"}
                or not isinstance(file, MultipartFile) or (project_id is not None and (
                    not isinstance(project_id, str) or len(project_id) != 26 or not project_id.isalnum()))):
            raise HTTPException(422, "本篇编号无效或文件缺失")
        try:
            selection = schema.model_validate_json(form["selection"]) if "selection" in form else None
        except ValueError:
            raise HTTPException(422, "选择或摘要无效")
        raw = await file.read(card_import.MAX_UPLOAD + 1)
    finally:
        await form.close()
    return project_id, raw, selection


@router.post("/assets/preview")
async def preview_asset(request: Request, db: AsyncSession = Depends(get_db),
                        current_user: User = Depends(get_current_user)) -> AssetPreview:
    project_id, raw, selection = await _upload(request, AssetSelection)
    return await card_import.preview_asset(db, current_user.id, project_id, raw, selection)


@router.post("/assets/apply")
async def apply_asset(request: Request, db: AsyncSession = Depends(get_db),
                      current_user: User = Depends(get_current_user)) -> AssetReceipt:
    project_id, raw, selection = await _upload(request, ApplyAsset)
    if not selection or bool(project_id) == bool(selection.story):
        raise HTTPException(422, "请指定现有作品或填写新故事")
    owner = current_user.id
    fingerprint, previous = await card_import.claim_import(db, owner, project_id, raw, selection)
    if previous:
        return previous
    preview = await card_import.preview_asset(db, owner, project_id, raw, selection, lock=True)
    new = None
    if selection.story:
        data = StartStory(**selection.story.model_dump(), project_only=True, request_id=selection.request_id)
        if await replay_start(db, owner, data):
            raise HTTPException(409, "建篇编号已使用")
        new = await _prepare_story(db, owner, data)
    receipt = await card_import.save_asset(db, owner, preview, selection, fingerprint, new)
    await db.commit()
    return receipt


@router.get("/assets")
async def list_assets(project_id: str, db: AsyncSession = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    return await card_import.list_assets(db, current_user.id, project_id)


@router.delete("/assets/{asset_id}")
async def remove_asset(asset_id: str, project_id: str, expected_version: int, db: AsyncSession = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    version = await card_import.remove_asset(db, current_user.id, project_id, asset_id, expected_version)
    await db.commit()
    return {"state_version": version}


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
