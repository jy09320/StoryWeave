"""A PostgreSQL work queue. Register handlers before starting the application."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session
from app.models import ReadingJob
from app.services.byok import MISSING_KEY, STALE_CONFIG, pinned_config
from app.services.runtime_ai_config import runtime_ai_config_service

Handler = Callable[[AsyncSession, ReadingJob], Awaitable[dict]]
_handlers: dict[str, tuple[Handler, float]] = {}
_on_failure: dict[str, Callable[[AsyncSession, ReadingJob], Awaitable[None]]] = {}
MAX_ATTEMPTS = 3
logger = logging.getLogger(__name__)


def register(kind: str, *, timeout: float = 30, on_failure=None):
    """A handler stages its writes in db. The worker owns commit and rollback."""
    def decorator(handler: Handler) -> Handler:
        _handlers[kind] = (handler, timeout)
        if on_failure:
            _on_failure[kind] = on_failure
        return handler
    return decorator


async def enqueue(db: AsyncSession, kind: str, owner_id: str, key: str, payload: dict) -> str:
    # A replay of the same request keeps its original reference even after a settings change.
    stored = payload
    if kind in {"reader", "memory", "hypothesis"}:
        stored = {**payload, "_config": await runtime_ai_config_service.reference(db, owner_id)}
    job_id = await db.scalar(
        insert(ReadingJob).values(kind=kind, owner_id=owner_id, key=key, payload=stored)
        .on_conflict_do_nothing(index_elements=["owner_id", "kind", "key"]).returning(ReadingJob.id)
    )
    if job_id:
        return job_id
    existing = (await db.execute(select(ReadingJob.id, ReadingJob.payload).filter_by(
        kind=kind, owner_id=owner_id, key=key,
    ))).one()
    previous = {k: v for k, v in existing.payload.items() if k != "_config"}
    if kind == "reader" and "mode" in payload:
        previous.setdefault("mode", "serial")
    if previous != payload:
        raise HTTPException(409, "Job key already used with a different request")
    return existing.id


async def claim() -> ReadingJob | None:
    async with async_session.begin() as db:
        job = await db.scalar(
            select(ReadingJob)
            .where(ReadingJob.kind.in_(_handlers), ReadingJob.status.in_(("queued", "running")),
                   ReadingJob.lease_until <= func.now())
            .order_by(ReadingJob.lease_until, ReadingJob.id).limit(1).with_for_update(skip_locked=True)
        )
        if not job:
            return None
        if job.attempts >= MAX_ATTEMPTS:
            job.status, job.error = "failed", "lease_expired"
            if job.kind in _on_failure:
                await _on_failure[job.kind](db, job)
            return None
        job.status, job.error = "running", None
        job.attempts += 1
        job.lease_until = await db.scalar(select(func.now())) + timedelta(seconds=_handlers[job.kind][1] + 5)
        return job


def active_attempt(job: ReadingJob):
    """Fence both the final commit and any independently committed progress."""
    return (
        ReadingJob.id == job.id, ReadingJob.attempts == job.attempts,
        ReadingJob.status == "running", ReadingJob.lease_until > func.clock_timestamp(),
    )


async def run_once() -> bool:
    job = await claim()
    if not job:
        return False
    handler, timeout = _handlers[job.kind]
    finish = update(ReadingJob).where(*active_attempt(job)).returning(ReadingJob.id)
    async with async_session() as db:
        try:
            async with asyncio.timeout(timeout):
                with pinned_config(job.payload.get("_config", {})):
                    result = await handler(db, job)
            if await db.scalar(finish.values(status="done", result=result)):
                await db.commit()
            # Lost lease: the session context rolls back all staged work.
            return True
        except TimeoutError:
            error = "timeout"
        except HTTPException as exc:
            error = "configuration" if exc.detail in (MISSING_KEY, STALE_CONFIG) else "invalid_input"
        except Exception as exc:
            # Avoid exposing provider URLs, credentials or private content.
            logger.warning("Reading job %s failed (%s)", job.id, type(exc).__name__)
            error = "unavailable"
        await db.rollback()
        retry = job.attempts < MAX_ATTEMPTS and error not in ("invalid_input", "configuration")
        updated = await db.scalar(finish.values(
            status="queued" if retry else "failed", error=error,
            lease_until=func.now() + timedelta(seconds=2 ** (job.attempts - 1)),
        ))
        if updated and not retry and job.kind in _on_failure:
            await _on_failure[job.kind](db, job)
        await db.commit()
        return True


async def _consume() -> None:
    while True:
        try:
            if await run_once():
                continue
        except Exception as exc:
            logger.warning("Reading queue unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(0.5)


@asynccontextmanager
async def workers():
    # Leave capacity for interactive work while a lookup waits on its provider.
    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(_consume()) for _ in range(2)]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
