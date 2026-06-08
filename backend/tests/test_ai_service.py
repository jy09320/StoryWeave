"""Tests for AIService._load_generation_context parallelization.

Verifies that after project and chapter are loaded, the previous_chapter
and memories queries run concurrently via asyncio.gather().
"""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.ai_service import AIService


# ---------------------------------------------------------------------------
# Helpers to build mock ORM objects
# ---------------------------------------------------------------------------

def _make_project(*, project_id="proj-1", story_memory=None):
    proj = MagicMock()
    proj.id = project_id
    proj.story_memory = story_memory
    return proj


def _make_chapter(*, chapter_id="ch-2", project_id="proj-1", order_index=2):
    ch = MagicMock()
    ch.id = chapter_id
    ch.project_id = project_id
    ch.order_index = order_index
    return ch


def _make_memory(*, chapter_id="ch-1", project_id="proj-1"):
    mem = MagicMock()
    mem.chapter_id = chapter_id
    mem.project_id = project_id
    return mem


class _FakeScalarResult:
    """Minimal mock for SQLAlchemy ScalarResult."""

    def __init__(self, value=None):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalars(self):
        inner = MagicMock()
        inner.all.return_value = self._value if isinstance(self._value, list) else []
        return inner


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestLoadGenerationContext:
    """Tests for _load_generation_context."""

    @pytest.fixture
    def service(self):
        return AIService()

    # -- basic / edge-case tests ------------------------------------------------

    @pytest.mark.asyncio
    async def test_project_not_found_returns_none(self, service):
        """When project doesn't exist, method returns None immediately."""
        db = AsyncMock()
        db.execute = AsyncMock(return_value=_FakeScalarResult(None))

        result = await service._load_generation_context(
            db, project_id="missing", chapter_id=None
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_no_chapter_id_returns_project_only(self, service):
        """When chapter_id is None, only project query is executed."""
        project = _make_project()
        db = AsyncMock()
        db.execute = AsyncMock(return_value=_FakeScalarResult(project))

        result = await service._load_generation_context(
            db, project_id="proj-1", chapter_id=None
        )

        assert result is not None
        assert result["project"] is project
        assert result["chapter"] is None
        assert result["previous_chapter"] is None
        assert result["recent_memories"] == []
        # Only one DB call (project query)
        assert db.execute.await_count == 1

    @pytest.mark.asyncio
    async def test_chapter_not_found_returns_without_parallel_queries(self, service):
        """When chapter_id is given but chapter doesn't exist, no parallel queries run."""
        project = _make_project()
        db = AsyncMock()
        # First call returns project, second call returns None for chapter
        db.execute = AsyncMock(side_effect=[
            _FakeScalarResult(project),
            _FakeScalarResult(None),
        ])

        result = await service._load_generation_context(
            db, project_id="proj-1", chapter_id="missing-ch"
        )

        assert result is not None
        assert result["chapter"] is None
        assert db.execute.await_count == 2  # project + chapter lookups only

    @pytest.mark.asyncio
    async def test_owner_id_filter_applied(self, service):
        """When owner_id is passed, it's added to the project query."""
        project = _make_project()
        db = AsyncMock()
        db.execute = AsyncMock(return_value=_FakeScalarResult(project))

        result = await service._load_generation_context(
            db, project_id="proj-1", chapter_id=None, owner_id="user-1"
        )
        assert result is not None
        # Should have been called once (project query with owner filter)
        assert db.execute.await_count == 1

    # -- parallelization tests --------------------------------------------------

    @pytest.mark.asyncio
    async def test_parallel_queries_with_gather(self, service):
        """Verify asyncio.gather is used to run previous_chapter and memories in parallel."""
        project = _make_project()
        chapter = _make_chapter()
        prev_chapter = _make_chapter(chapter_id="ch-1", order_index=1)
        memory = _make_memory()

        db = AsyncMock()
        # Build side_effect: project query, chapter query, then two parallel queries
        call_results = [
            _FakeScalarResult(project),    # project query
            _FakeScalarResult(chapter),    # chapter query
            _FakeScalarResult(prev_chapter),  # previous_chapter query
            _FakeScalarResult([memory]),      # memories query
        ]
        db.execute = AsyncMock(side_effect=call_results)

        with patch("app.services.ai_service.asyncio.gather", wraps=asyncio.gather) as mock_gather:
            result = await service._load_generation_context(
                db, project_id="proj-1", chapter_id="ch-2"
            )

            # gather should have been called once with exactly 2 coroutines
            mock_gather.assert_called_once()
            args = mock_gather.call_args[0]
            assert len(args) == 2, "asyncio.gather should be called with 2 coroutines"

        assert result["project"] is project
        assert result["chapter"] is chapter
        assert result["previous_chapter"] is prev_chapter
        assert result["recent_memories"] == [memory]

    @pytest.mark.asyncio
    async def test_parallel_queries_run_concurrently(self, service):
        """Verify that the two parallel queries overlap in time, not run sequentially."""
        project = _make_project()
        chapter = _make_chapter()
        prev_chapter = _make_chapter(chapter_id="ch-1", order_index=1)
        memory = _make_memory()

        delay = 0.1  # 100ms per "query"
        overlap_detected = False

        async def slow_execute(query):
            nonlocal overlap_detected
            call = slow_execute.call_count
            slow_execute.call_count += 1
            if call == 0:
                return _FakeScalarResult(project)
            if call == 1:
                return _FakeScalarResult(chapter)
            # Parallel calls: detect overlap via concurrency counter
            slow_execute.active += 1
            if slow_execute.active > 1:
                overlap_detected = True
            try:
                await asyncio.sleep(delay)
            finally:
                slow_execute.active -= 1
            if call == 2:
                return _FakeScalarResult(prev_chapter)
            return _FakeScalarResult([memory])

        slow_execute.call_count = 0
        slow_execute.active = 0

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=slow_execute)

        start = time.monotonic()
        result = await service._load_generation_context(
            db, project_id="proj-1", chapter_id="ch-2"
        )
        elapsed = time.monotonic() - start

        # If sequential: ~0.2s (2 * 100ms). If parallel: ~0.1s (max of two 100ms).
        # Use 0.18s as threshold with margin for CI jitter.
        assert elapsed < 0.18, (
            f"Queries appear sequential (elapsed={elapsed:.3f}s). "
            f"Expected < 0.18s if parallel."
        )
        assert overlap_detected, "Expected concurrent execution of the two parallel queries"

        assert result["project"] is project
        assert result["chapter"] is chapter

    @pytest.mark.asyncio
    async def test_full_context_returned(self, service):
        """Verify all expected keys are returned in the result dict."""
        story_mem = MagicMock()
        story_mem.updated_from_chapter_id = None
        project = _make_project(story_memory=story_mem)
        chapter = _make_chapter()
        prev_chapter = _make_chapter(chapter_id="ch-1", order_index=1)

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=[
            _FakeScalarResult(project),
            _FakeScalarResult(chapter),
            _FakeScalarResult(prev_chapter),
            _FakeScalarResult([]),
        ])

        result = await service._load_generation_context(
            db, project_id="proj-1", chapter_id="ch-2"
        )

        assert set(result.keys()) == {
            "project", "chapter", "previous_chapter", "recent_memories", "story_memory"
        }
