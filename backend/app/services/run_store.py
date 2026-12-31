"""In-memory run store for async pipeline lifecycle tracking.

Ported from InkOS packages/studio/src/api/lib/run-store.ts

Provides fire-and-forget pattern:
1. POST /generate → returns { request_id, status: "processing" }
2. Pipeline runs in background
3. GET /generate/result/{request_id} → polls for result
4. GET /generate/stream/{request_id} → SSE for real-time progress
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)


class RunStore:
    """In-memory store for pipeline run lifecycle."""

    def __init__(self) -> None:
        self._runs: dict[str, dict[str, Any]] = {}
        self._subscribers: dict[str, list[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()

    async def create(self, *, project_id: str, chapter_id: str | None, instruction: str, owner_id: str | None = None) -> str:
        """Create a new run and return its request_id."""
        request_id = str(uuid.uuid4())
        now = datetime.now(UTC).isoformat()
        run = {
            "request_id": request_id,
            "project_id": project_id,
            "owner_id": owner_id,
            "chapter_id": chapter_id,
            "instruction": instruction,
            "status": "queued",
            "stage": None,
            "created_at": now,
            "started_at": None,
            "finished_at": None,
            "result": None,
            "error": None,
            "trace": [],
        }
        async with self._lock:
            self._runs[request_id] = run
            self._subscribers[request_id] = []
        return request_id

    async def mark_running(self, request_id: str, stage: str) -> None:
        """Mark a run as running with current stage."""
        async with self._lock:
            run = self._runs.get(request_id)
            if not run:
                return
            run["status"] = "running"
            run["stage"] = stage
            if not run["started_at"]:
                run["started_at"] = datetime.now(UTC).isoformat()
        await self._publish(request_id, {"type": "stage", "stage": stage})

    async def update_stage(self, request_id: str, stage: str) -> None:
        """Update the current stage."""
        async with self._lock:
            run = self._runs.get(request_id)
            if run:
                run["stage"] = stage
        await self._publish(request_id, {"type": "stage", "stage": stage})

    async def append_trace(self, request_id: str, trace_step: dict[str, Any]) -> None:
        """Append a trace step."""
        async with self._lock:
            run = self._runs.get(request_id)
            if run:
                run["trace"].append(trace_step)
        await self._publish(request_id, {"type": "trace", "step": trace_step})

    async def succeed(self, request_id: str, result: dict[str, Any]) -> None:
        """Mark a run as succeeded with result."""
        async with self._lock:
            run = self._runs.get(request_id)
            if not run:
                return
            run["status"] = "succeeded"
            run["stage"] = "completed"
            run["finished_at"] = datetime.now(UTC).isoformat()
            run["result"] = result
        await self._publish(request_id, {"type": "complete", "result": result})

    async def fail(self, request_id: str, error: str) -> None:
        """Mark a run as failed with error."""
        async with self._lock:
            run = self._runs.get(request_id)
            if not run:
                return
            run["status"] = "failed"
            run["stage"] = "failed"
            run["finished_at"] = datetime.now(UTC).isoformat()
            run["error"] = error
        await self._publish(request_id, {"type": "error", "error": error})

    async def get(self, request_id: str) -> dict[str, Any] | None:
        """Get a run by request_id."""
        async with self._lock:
            return self._runs.get(request_id)

    async def get_result(self, request_id: str) -> dict[str, Any] | None:
        """Get the result of a completed run."""
        run = await self.get(request_id)
        if not run:
            return None
        if run["status"] == "succeeded":
            return run["result"]
        if run["status"] == "failed":
            return {"error": run["error"]}
        return None

    async def subscribe(self, request_id: str) -> asyncio.Queue:
        """Subscribe to events for a run. Returns an asyncio.Queue."""
        queue: asyncio.Queue = asyncio.Queue()
        async with self._lock:
            subs = self._subscribers.get(request_id)
            if subs is not None:
                subs.append(queue)
            else:
                # Run already finished, put a terminal event
                run = self._runs.get(request_id)
                if run:
                    if run["status"] == "succeeded":
                        await queue.put({"type": "complete", "result": run["result"]})
                    elif run["status"] == "failed":
                        await queue.put({"type": "error", "error": run["error"]})
                    await queue.put(None)  # Terminal
        return queue

    async def unsubscribe(self, request_id: str, queue: asyncio.Queue) -> None:
        """Unsubscribe from events."""
        async with self._lock:
            subs = self._subscribers.get(request_id)
            if subs and queue in subs:
                subs.remove(queue)

    async def _publish(self, request_id: str, event: dict[str, Any]) -> None:
        """Publish an event to all subscribers of a run."""
        async with self._lock:
            subs = self._subscribers.get(request_id, [])
        for queue in subs:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass

    async def cleanup(self, max_age_seconds: int = 3600) -> int:
        """Remove completed runs older than max_age_seconds."""
        now = datetime.now(UTC)
        to_remove: list[str] = []
        async with self._lock:
            for rid, run in self._runs.items():
                if run["status"] in ("succeeded", "failed") and run["finished_at"]:
                    finished = datetime.fromisoformat(run["finished_at"])
                    if (now - finished).total_seconds() > max_age_seconds:
                        to_remove.append(rid)
            for rid in to_remove:
                del self._runs[rid]
                # Close all subscriber queues
                for queue in self._subscribers.pop(rid, []):
                    try:
                        queue.put_nowait(None)
                    except asyncio.QueueFull:
                        pass
        return len(to_remove)


# Global singleton
run_store = RunStore()
