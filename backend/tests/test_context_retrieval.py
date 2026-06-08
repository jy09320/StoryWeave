"""Tests for ContextRetrievalService._retrieve_graph_evidence parallelization.

Verifies that the 4 graph queries (entities, events, relations, open_loops)
run concurrently via asyncio.gather().
"""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.context_retrieval_service import ContextRetrievalService


# ---------------------------------------------------------------------------
# Helpers to build mock ORM objects
# ---------------------------------------------------------------------------

def _make_entity(
    *,
    canonical_name="Alice",
    description="A brave adventurer",
    tags=None,
    mention_count=3,
    last_seen_chapter_order=2,
    entity_type="character",
    aliases=None,
):
    obj = MagicMock()
    obj.canonical_name = canonical_name
    obj.description = description
    obj.tags = tags or []
    obj.mention_count = mention_count
    obj.last_seen_chapter_order = last_seen_chapter_order
    obj.entity_type = entity_type
    obj.aliases = aliases or []
    return obj


def _make_event(
    *,
    title="Battle at the Bridge",
    summary="A fierce battle",
    location="bridge",
    participants=None,
    tags=None,
    chapter_order=2,
    event_type="conflict",
):
    obj = MagicMock()
    obj.title = title
    obj.summary = summary
    obj.location = location
    obj.participants = participants or ["Alice", "Bob"]
    obj.tags = tags or []
    obj.chapter_order = chapter_order
    obj.event_type = event_type
    return obj


def _make_relation(
    *,
    source_entity_name="Alice",
    target_entity_name="Bob",
    relation_type="ally",
    status_after="strong bond",
    chapter_order=2,
):
    obj = MagicMock()
    obj.source_entity_name = source_entity_name
    obj.target_entity_name = target_entity_name
    obj.relation_type = relation_type
    obj.status_after = status_after
    obj.chapter_order = chapter_order
    return obj


def _make_open_loop(
    *,
    label="The lost artifact",
    description="An ancient artifact yet to be found",
    related_entities=None,
    mention_count=2,
    last_seen_chapter_order=2,
    status="open",
):
    obj = MagicMock()
    obj.label = label
    obj.description = description
    obj.related_entities = related_entities or ["Alice"]
    obj.mention_count = mention_count
    obj.last_seen_chapter_order = last_seen_chapter_order
    obj.status = status
    return obj


def _make_chapter(*, order_index=2):
    ch = MagicMock()
    ch.order_index = order_index
    return ch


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

class TestRetrieveGraphEvidence:
    """Tests for _retrieve_graph_evidence."""

    @pytest.fixture
    def service(self):
        return ContextRetrievalService()

    # -- edge cases -------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_empty_graph_terms_returns_empty(self, service):
        """When _build_graph_query_terms returns empty, no queries are executed."""
        db = AsyncMock()
        db.execute = AsyncMock()

        # _build_graph_query_terms filters out stop words; single-char terms are noise
        result = await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=_make_chapter(),
            query_terms=["的", "了", "是"],  # all filtered as noise
            limit=10,
        )

        assert result == []
        db.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_results_returns_empty(self, service):
        """When all 4 queries return empty, evidence is empty."""
        db = AsyncMock()
        db.execute = AsyncMock(return_value=_FakeScalarResult([]))

        result = await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=_make_chapter(),
            query_terms=["Alice", "bridge"],
            limit=10,
        )

        assert result == []
        # Should still have executed 4 queries via gather
        assert db.execute.await_count == 4

    # -- parallelization tests --------------------------------------------------

    @pytest.mark.asyncio
    async def test_gather_called_with_4_coroutines(self, service):
        """Verify asyncio.gather is used to run 4 queries in parallel."""
        entity = _make_entity()
        event = _make_event()
        relation = _make_relation()
        loop = _make_open_loop()

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=[
            _FakeScalarResult([entity]),
            _FakeScalarResult([event]),
            _FakeScalarResult([relation]),
            _FakeScalarResult([loop]),
        ])

        with patch(
            "app.services.context_retrieval_service.asyncio.gather",
            wraps=asyncio.gather,
        ) as mock_gather:
            result = await service._retrieve_graph_evidence(
                db,
                project_id="proj-1",
                chapter=_make_chapter(),
                query_terms=["Alice", "bridge"],
                limit=10,
            )

            # gather should have been called once with exactly 4 coroutines
            mock_gather.assert_called_once()
            args = mock_gather.call_args[0]
            assert len(args) == 4, "asyncio.gather should be called with 4 coroutines"

        # All 4 types should appear in results
        result_types = {e["type"] for e in result}
        assert result_types == {"entity", "event", "relation", "open_loop"}

    @pytest.mark.asyncio
    async def test_parallel_queries_run_concurrently(self, service):
        """Verify that the 4 queries overlap in time, not run sequentially."""
        delay = 0.1  # 100ms per "query"

        async def slow_execute(stmt):
            slow_execute.active += 1
            if slow_execute.active > 1:
                slow_execute.overlap_detected = True
            slow_execute.max_active = max(slow_execute.max_active, slow_execute.active)
            try:
                await asyncio.sleep(delay)
            finally:
                slow_execute.active -= 1
            return _FakeScalarResult([])

        slow_execute.active = 0
        slow_execute.max_active = 0
        slow_execute.overlap_detected = False

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=slow_execute)

        start = time.monotonic()
        await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=_make_chapter(),
            query_terms=["Alice", "bridge"],
            limit=10,
        )
        elapsed = time.monotonic() - start

        # If sequential: ~0.4s (4 * 100ms). If parallel: ~0.1s (max of four 100ms).
        # Use 0.35s as threshold with margin for CI jitter.
        assert elapsed < 0.35, (
            f"Queries appear sequential (elapsed={elapsed:.3f}s). "
            f"Expected < 0.35s if parallel."
        )
        assert slow_execute.overlap_detected, (
            "Expected concurrent execution — multiple queries should be active at the same time"
        )
        assert slow_execute.max_active == 4, (
            f"Expected all 4 queries to overlap, but max_active={slow_execute.max_active}"
        )

    # -- failure behavior tests -------------------------------------------------

    @pytest.mark.asyncio
    async def test_partial_failure_propagates_from_gather(self, service):
        """When one of the 4 concurrent queries raises, asyncio.gather propagates it (fail-fast).

        This documents the design choice: a single failing query aborts the
        entire _retrieve_graph_evidence call rather than silently returning
        partial results.
        """
        call_count = 0

        def side_effect(stmt):
            nonlocal call_count
            call_count += 1
            # Let the 3rd query (relation) fail
            if call_count == 3:
                raise RuntimeError("database connection lost")
            return _FakeScalarResult([])

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=side_effect)

        with pytest.raises(RuntimeError, match="database connection lost"):
            await service._retrieve_graph_evidence(
                db,
                project_id="proj-1",
                chapter=_make_chapter(),
                query_terms=["Alice", "bridge"],
                limit=10,
            )

    # -- correctness tests (scoring and sorting) -------------------------------

    @pytest.mark.asyncio
    async def test_results_scored_and_sorted(self, service):
        """Verify that results are scored and sorted by score descending."""
        entity_high = _make_entity(canonical_name="Alice", mention_count=10)
        entity_low = _make_entity(canonical_name="Bob", description="minor", mention_count=1)

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=[
            _FakeScalarResult([entity_high, entity_low]),
            _FakeScalarResult([]),
            _FakeScalarResult([]),
            _FakeScalarResult([]),
        ])

        result = await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=_make_chapter(),
            query_terms=["Alice"],
            limit=10,
        )

        assert len(result) >= 1
        # Scores should be in descending order
        scores = [e["score"] for e in result]
        assert scores == sorted(scores, reverse=True)

    @pytest.mark.asyncio
    async def test_limit_applied(self, service):
        """Verify that the limit parameter caps the returned results."""
        entities = [
            _make_entity(canonical_name=f"Char{i}", description="Alice related", mention_count=5)
            for i in range(10)
        ]

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=[
            _FakeScalarResult(entities),
            _FakeScalarResult([]),
            _FakeScalarResult([]),
            _FakeScalarResult([]),
        ])

        result = await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=_make_chapter(),
            query_terms=["Alice"],
            limit=3,
        )

        assert len(result) <= 3

    @pytest.mark.asyncio
    async def test_chapter_filter_applied(self, service):
        """Verify chapter_order filter is applied to all 4 queries when chapter is not None."""
        captured_stmts = []

        def capture_execute(stmt):
            captured_stmts.append(stmt)
            return _FakeScalarResult([])

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=capture_execute)

        chapter = _make_chapter(order_index=5)
        await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=chapter,
            query_terms=["Alice"],
            limit=10,
        )

        # All 4 queries should have been executed
        assert len(captured_stmts) == 4

        # Each statement must contain a <= filter on a chapter_order column
        # (either chapter_order or last_seen_chapter_order), proving the
        # chapter filter was actually applied to the SQL, not just that 4
        # queries ran.
        for stmt in captured_stmts:
            stmt_str = str(stmt.compile(compile_kwargs={"literal_binds": True}))
            assert "<=" in stmt_str, (
                f"Expected a chapter_order <= filter in statement, got: {stmt_str}"
            )

    @pytest.mark.asyncio
    async def test_no_chapter_skips_order_filter(self, service):
        """When chapter is None, no chapter_order filter is added."""
        entity = _make_entity(canonical_name="Alice")
        captured_stmts = []

        def capture_execute(stmt):
            captured_stmts.append(stmt)
            # Return entity data only for the first query (entity query)
            if len(captured_stmts) == 1:
                return _FakeScalarResult([entity])
            return _FakeScalarResult([])

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=capture_execute)

        result = await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=None,
            query_terms=["Alice"],
            limit=10,
        )

        assert len(result) >= 1
        assert len(captured_stmts) == 4

        # Without a chapter, the only WHERE clause should be project_id = ...;
        # there must be no <= filter (which would indicate a chapter_order bound).
        for stmt in captured_stmts:
            stmt_str = str(stmt.compile(compile_kwargs={"literal_binds": True}))
            assert "<=" not in stmt_str, (
                f"Expected no chapter_order filter when chapter is None, got: {stmt_str}"
            )

    @pytest.mark.asyncio
    async def test_evidence_fields_present(self, service):
        """Verify each evidence item contains the expected fields."""
        entity = _make_entity(canonical_name="Alice", description="hero", tags=["brave"])

        db = AsyncMock()
        db.execute = AsyncMock(side_effect=[
            _FakeScalarResult([entity]),
            _FakeScalarResult([]),
            _FakeScalarResult([]),
            _FakeScalarResult([]),
        ])

        result = await service._retrieve_graph_evidence(
            db,
            project_id="proj-1",
            chapter=_make_chapter(),
            query_terms=["Alice"],
            limit=10,
        )

        assert len(result) >= 1
        item = result[0]
        assert "type" in item
        assert "label" in item
        assert "summary" in item
        assert "score" in item
        assert "matched_terms" in item
        assert "match_reasons" in item
        assert "chapter_order" in item
