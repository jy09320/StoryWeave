import asyncio
import json
import logging
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user
from app.core.database import async_session, get_db
from app.models.user import User
from app.schemas.project import (
    AIContextPreviewResponse,
    AIContinuationDebugResponse,
    AIContinuationGenerateResponse,
    AIRetrievalPreviewResponse,
    StoryQARequest,
    StoryQAResponse,
)
from app.schemas.reading import ReadingGenerateRequest
from app.services.ai_service import ai_service
from app.services.continuation_pipeline_service import continuation_pipeline_service
from app.services.context_retrieval_service import context_retrieval_service
from app.services.run_store import run_store
from app.services.byok import pinned_config
from app.services.runtime_ai_config import runtime_ai_config_service
from app.services.llm_error_wrapper import public_error

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/generate")
async def generate_text(
    req: ReadingGenerateRequest,
    current_user: User = Depends(get_current_user),
):
    async def event_generator():
        try:
            async with async_session() as db:
                async for chunk in ai_service.generate_stream(
                    db,
                    project_id=req.project_id,
                    chapter_id=req.chapter_id,
                    cursor=req.cursor, pov_id=req.pov_id,
                    text=req.text,
                    instruction=req.instruction,
                    model_provider=req.model_provider,
                    model_id=req.model_id,
                    temperature=req.temperature,
                    max_tokens=req.max_tokens,
                    owner_id=current_user.id,
                ):
                    yield {"event": "message", "data": json.dumps({"content": chunk})}
            yield {"event": "done", "data": json.dumps({"status": "complete"})}
        except Exception as e:
            yield {"event": "error", "data": json.dumps({"error": public_error(e)})}

    return EventSourceResponse(event_generator())


@router.post("/generate-once")
async def generate_text_once(
    req: ReadingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    content = await ai_service.generate_text(
        db,
        project_id=req.project_id,
        chapter_id=req.chapter_id,
        cursor=req.cursor, pov_id=req.pov_id,
        text=req.text,
        instruction=req.instruction,
        model_provider=req.model_provider,
        model_id=req.model_id,
        temperature=req.temperature,
        max_tokens=req.max_tokens,
        owner_id=current_user.id,
    )
    return {"content": content}


@router.post("/context-preview", response_model=AIContextPreviewResponse)
async def generate_context_preview(
    req: ReadingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    preview = await ai_service.build_generation_context_preview(
        db,
        project_id=req.project_id,
        chapter_id=req.chapter_id,
        cursor=req.cursor, pov_id=req.pov_id,
        text=req.text,
        instruction=req.instruction,
        owner_id=current_user.id,
    )
    return AIContextPreviewResponse(**preview)


@router.post("/retrieval-preview", response_model=AIRetrievalPreviewResponse)
async def generate_retrieval_preview(
    req: ReadingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    loaded = await ai_service.load_generation_context(
        db,
        project_id=req.project_id,
        chapter_id=req.chapter_id,
        cursor=req.cursor, pov_id=req.pov_id,
        owner_id=current_user.id,
    )
    if not loaded:
        return AIRetrievalPreviewResponse(query_terms=[], chunks=[], metadata={"project_found": False})

    if ctx := loaded.get("reading"):
        return AIRetrievalPreviewResponse(**context_retrieval_service.reading_retrieval(ctx))

    retrieval = await context_retrieval_service.retrieve_for_generation(
        db,
        project_id=req.project_id,
        chapter=loaded["chapter"],
        text=req.text,
        instruction=req.instruction,
        recent_memories=loaded["recent_memories"],
        story_memory=loaded["story_memory"],
        limit=8,
    )
    retrieval["metadata"] = {
        **retrieval.get("metadata", {}),
        "project_found": True,
        "chapter_found": loaded["chapter"] is not None,
    }
    return AIRetrievalPreviewResponse(**retrieval)


@router.post("/continuation/generate")
async def generate_with_continuation_pipeline(
    req: ReadingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fire-and-forget pipeline generation.

    Returns immediately with { request_id, status: "processing" }.
    Poll GET /continuation/result/{request_id} for the result,
    or GET /continuation/stream/{request_id} for SSE progress.
    """
    reference = await runtime_ai_config_service.reference(db, current_user.id)
    request_id = await run_store.create(
        owner_id=current_user.id,
        project_id=req.project_id,
        chapter_id=req.chapter_id,
        instruction=req.instruction,
    )

    async def _run():
        async with async_session() as bg_db:
            try:
                await run_store.mark_running(request_id, "planner")

                async def progress_cb(payload):
                    if payload.get("type") == "trace":
                        step_key = payload.get("step_key")
                        if step_key:
                            await run_store.update_stage(request_id, step_key)
                        for step in payload.get("trace", []):
                            await run_store.append_trace(request_id, step)

                result = await continuation_pipeline_service.run(
                    bg_db,
                    project_id=req.project_id,
                    chapter_id=req.chapter_id,
                    cursor=req.cursor, pov_id=req.pov_id,
                    user_text=req.text,
                    user_instruction=req.instruction,
                    model_provider=req.model_provider,
                    model_id=req.model_id,
                    temperature=req.temperature,
                    max_tokens=req.max_tokens,
                    owner_id=current_user.id,
                    debug=False,
                    progress_callback=progress_cb,
                    revision_mode=req.revision_mode,
                )
                await run_store.succeed(request_id, result)
            except Exception as exc:
                logger.warning("Pipeline failed for request %s (%s)", request_id, type(exc).__name__)
                await run_store.fail(request_id, public_error(exc))

    with pinned_config(reference):
        asyncio.create_task(_run())

    return JSONResponse(
        status_code=202,
        content={"request_id": request_id, "status": "processing"},
    )


@router.get("/continuation/result/{request_id}")
async def get_pipeline_result(
    request_id: str,
    current_user: User = Depends(get_current_user),
):
    """Poll for pipeline result. Returns 200 with result, 202 if still processing, 404 if not found."""
    run = await run_store.get(request_id)
    if not run or run.get("owner_id") != current_user.id:
        raise HTTPException(status_code=404, detail="Request not found")

    if run["status"] == "succeeded":
        result = run["result"]
        return AIContinuationGenerateResponse(
            final_content=result["final_content"],
            continuity_report=result["continuity_report"],
            aigc_detection=result.get("aigc_detection"),
            revision_applied=result.get("revision_applied", False),
            revision_info=result.get("revision_info"),
            warnings=result["warnings"],
            fallbacks=result["fallbacks"],
            trace=result["trace"],
            metadata=result["metadata"],
        )

    if run["status"] == "failed":
        return JSONResponse(
            status_code=500,
            content={"error": run["error"], "request_id": request_id},
        )

    # Still running
    return JSONResponse(
        status_code=202,
        content={
            "request_id": request_id,
            "status": run["status"],
            "stage": run["stage"],
        },
    )


@router.get("/continuation/stream/{request_id}")
async def stream_pipeline_progress(
    request_id: str,
    current_user: User = Depends(get_current_user),
):
    """SSE stream for real-time pipeline progress."""
    run = await run_store.get(request_id)
    if not run or run.get("owner_id") != current_user.id:
        raise HTTPException(status_code=404, detail="Request not found")

    async def event_generator():
        queue = await run_store.subscribe(request_id)
        try:
            # If already finished, send result immediately
            if run["status"] in ("succeeded", "failed"):
                if run["status"] == "succeeded":
                    yield {"event": "complete", "data": json.dumps(run["result"])}
                else:
                    yield {"event": "error", "data": json.dumps({"error": run["error"]})}
                return

            while True:
                event = await queue.get()
                if event is None:
                    break
                event_type = event.pop("type", "message")
                yield {"event": event_type, "data": json.dumps(event)}
        finally:
            await run_store.unsubscribe(request_id, queue)

    return EventSourceResponse(event_generator())


@router.post("/continuation/stream")
async def stream_continuation_pipeline(
    req: ReadingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    reference = await runtime_ai_config_service.reference(db, current_user.id)
    queue: asyncio.Queue[dict[str, str] | None] = asyncio.Queue()

    async def push_progress(payload: dict):
        await queue.put({"event": "progress", "data": json.dumps(payload)})

    async def run_pipeline():
        try:
            async with async_session() as db:
                result = await continuation_pipeline_service.run(
                    db,
                    project_id=req.project_id,
                    chapter_id=req.chapter_id,
                    cursor=req.cursor, pov_id=req.pov_id,
                    user_text=req.text,
                    user_instruction=req.instruction,
                    model_provider=req.model_provider,
                    model_id=req.model_id,
                    temperature=req.temperature,
                    max_tokens=req.max_tokens,
                    owner_id=current_user.id,
                    debug=False,
                    progress_callback=push_progress,
                    revision_mode=req.revision_mode,
                )
            response_payload = AIContinuationGenerateResponse(
                final_content=result["final_content"],
                continuity_report=result["continuity_report"],
                aigc_detection=result.get("aigc_detection"),
                revision_applied=result.get("revision_applied", False),
                revision_info=result.get("revision_info"),
                warnings=result["warnings"],
                fallbacks=result["fallbacks"],
                trace=result["trace"],
                metadata=result["metadata"],
            )
            await queue.put({"event": "complete", "data": response_payload.model_dump_json()})
        except Exception as exc:
            await queue.put({"event": "error", "data": json.dumps({"error": public_error(exc)})})
        finally:
            await queue.put(None)

    async def event_generator():
        with pinned_config(reference):
            task = asyncio.create_task(run_pipeline())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield item
        finally:
            if not task.done():
                task.cancel()

    return EventSourceResponse(event_generator())


@router.post("/continuation/debug")
async def debug_continuation_pipeline(
    req: ReadingGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    import asyncio
    try:
        result = await asyncio.wait_for(
            continuation_pipeline_service.run(
                db,
                project_id=req.project_id,
                chapter_id=req.chapter_id,
                cursor=req.cursor, pov_id=req.pov_id,
                user_text=req.text,
                user_instruction=req.instruction,
                model_provider=req.model_provider,
                model_id=req.model_id,
                temperature=req.temperature,
                max_tokens=req.max_tokens,
                owner_id=current_user.id,
                debug=True,
            ),
            timeout=80,
        )
        return result
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Pipeline 调试超时（80秒）：模型响应过慢，请尝试切换到更快的模型（如 deepseek-v3）后重试。",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, public_error(exc)) from None


@router.post("/story-qa", response_model=StoryQAResponse)
async def story_qa(
    req: StoryQARequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await ai_service.story_qa(
        db,
        project_id=req.project_id,
        question=req.question,
        model_provider=req.model_provider,
        model_id=req.model_id,
        owner_id=current_user.id,
    )
    return StoryQAResponse(**result)
