"""Private reading candidates. Subscriptions never drive generation."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import async_session, get_db
from app.models import Project, User
from app.models.reading import ReaderDraft, ReadingRun
from app.schemas.reading import (
    ActionResult, DraftUpdate, DraftView, NextInstruction, ReaderAction, ReviewPosition, RunView, StartRun,
)
from app.services import reader_actions, reader_stream

_PRIVATE = {"Cache-Control": "private, no-store"}


def _private(response: Response):
    response.headers.update(_PRIVATE)


router = APIRouter(dependencies=[Depends(_private)])


@router.get("/capabilities")
async def capabilities():
    return {"enabled": settings.OUKI_READER_ENABLED}


@router.get("/projects/{project_id}/resume")
async def resume(
    project_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
):
    if not await db.scalar(select(Project.id).filter_by(id=project_id, owner_id=user.id)):
        raise HTTPException(404, "Project not found")
    # Only a saved draft attests to a rendered prefix across devices.
    # Keep local scroll on-device, never substitute the published tail.
    row = (await db.execute(
        select(ReadingRun.id, ReadingRun.chapter_id, ReaderDraft.visible_seq, ReaderDraft.draft_version)
        .outerjoin(ReaderDraft, ReadingRun.id == ReaderDraft.run_id)
        .where(ReadingRun.project_id == project_id, ReadingRun.owner_id == user.id,
               ReadingRun.status != "superseded")
        .order_by(ReadingRun.created_at.desc(), ReadingRun.id.desc()).limit(1)
    )).first()
    if row:
        return dict(run_id=row.id, chapter_id=row.chapter_id, visible_seq=row.visible_seq or 0,
                    draft_version=row.draft_version or 0)
    return None


@router.post("/runs")
async def start(
    data: StartRun, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
):
    run_id = await reader_stream.start_run(db, user.id, data)
    await db.commit()
    return {"run_id": run_id}


@router.get("/runs/{run_id}")
async def result(
    run_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
) -> RunView:
    return await reader_stream.read_run(db, user.id, run_id)


@router.get("/runs/{run_id}/draft")
async def recover_draft(
    run_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
) -> DraftView:
    return await reader_actions.read_draft(db, user.id, run_id)


@router.put("/runs/{run_id}/draft")
async def draft(
    run_id: str, data: DraftUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
) -> DraftView:
    saved = await reader_actions.save_draft(db, user.id, run_id, data)
    await db.commit()
    return saved


@router.post("/runs/{run_id}/instructions")
async def instructions(
    run_id: str, data: NextInstruction, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
):
    instruction_id = await reader_actions.save_instruction(db, user.id, run_id, data)
    await db.commit()
    return {"instruction_id": instruction_id}


@router.post("/runs/{run_id}/review")
async def review(
    run_id: str, data: ReviewPosition, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
) -> dict[str, list[str]]:
    return {"suggestions": await reader_actions.review_candidate(db, user.id, run_id, data)}


@router.post("/runs/{run_id}/actions")
async def actions(
    run_id: str, data: ReaderAction, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
) -> ActionResult:
    result = await reader_actions.apply_action(db, user.id, run_id, data)
    await db.commit()
    return result


@router.post("/runs/{run_id}/cancel")
async def cancel(
    run_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
):
    status = await reader_stream.cancel_run(db, user.id, run_id)
    await db.commit()
    return {"status": status}


async def _events(owner_id: str, run_id: str, after: int):
    while True:
        try:
            async with async_session() as db:
                view = await reader_stream.read_run(db, owner_id, run_id, after=after, limit=1)
        except HTTPException:
            # Access changed after SSE headers were sent. Close without disclosure.
            return
        if view.events:
            event = view.events[0]
            after = event.seq
            yield f"id: {after}\nevent: {event.kind}\ndata: {event.model_dump_json()}\n\n"
        elif view.status in reader_stream.TERMINAL:
            return
        else:
            await asyncio.sleep(0.3)


@router.get("/runs/{run_id}/events")
async def subscribe(
    run_id: str, after: int = Query(default=0, ge=0), db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    owner_id = user.id
    await reader_stream.owned_run(db, owner_id, run_id)
    await db.close()
    return StreamingResponse(_events(owner_id, run_id, after), media_type="text/event-stream",
                             headers={**_PRIVATE, "X-Accel-Buffering": "no"})
