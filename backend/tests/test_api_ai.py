"""API integration tests for AI endpoints.

Tests the FastAPI routes with mocked dependencies (DB, auth, LLM).
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.ai import router as ai_router


# -- Mock objects --

class MockUser:
    id = "test-user-id"
    is_active = True
    username = "testuser"


# -- Fixtures --

@pytest.fixture
def mock_user():
    return MockUser()


@pytest.fixture
def mock_db():
    """Mock database session."""
    db = AsyncMock()
    db.get = AsyncMock(return_value=MockUser())
    return db


@pytest.fixture
def app(mock_db, mock_user):
    """Create test FastAPI app with mocked dependencies."""
    test_app = FastAPI()
    test_app.include_router(ai_router, prefix="/ai")

    async def override_get_db():
        yield mock_db

    async def override_get_current_user():
        return mock_user

    from app.core.database import get_db
    from app.api.deps import get_current_user

    test_app.dependency_overrides[get_db] = override_get_db
    test_app.dependency_overrides[get_current_user] = override_get_current_user

    return test_app


@pytest.fixture
def client(app):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-token"}


# -- Pipeline mock helper --

def _mock_pipeline_result(**overrides):
    """Build a default pipeline result dict."""
    result = {
        "final_content": "她拆开了信封。",
        "continuity_report": {
            "severity": "low",
            "summary": "无风险",
            "overall_score": 95,
            "timeline_conflicts": [],
            "character_conflicts": [],
            "world_rule_conflicts": [],
            "knowledge_boundary_conflicts": [],
            "open_loop_misalignment": [],
            "style_violations": [],
            "ai_tell_issues": [],
        },
        "aigc_detection": {"ai_score": 25, "verdict": "likely_human", "features": {}, "summary": ""},
        "revision_applied": False,
        "revision_info": None,
        "warnings": [],
        "fallbacks": [],
        "trace": [],
        "metadata": {"planner_used": True, "checker_used": True},
    }
    result.update(overrides)
    return result


# -- Tests --

class TestGenerateEndpoint:
    """Test POST /ai/continuation/generate endpoint."""

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_generate_basic(self, mock_run, client, auth_headers):
        """Basic generate request should return 200 with all fields."""
        mock_run.return_value = _mock_pipeline_result()

        response = client.post(
            "/ai/continuation/generate",
            json={
                "project_id": "proj-001",
                "chapter_id": "ch-001",
                "text": "她走进了房间。",
                "instruction": "继续写",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "final_content" in data
        assert "continuity_report" in data
        assert "aigc_detection" in data
        assert data["revision_applied"] is False

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_generate_with_revision_mode(self, mock_run, client, auth_headers):
        """Should accept revision_mode parameter."""
        mock_run.return_value = _mock_pipeline_result(
            final_content="修订后的内容。",
            revision_applied=True,
            revision_info={"mode_used": "anti-detect", "original_score": 60, "revised_score": 90},
        )

        response = client.post(
            "/ai/continuation/generate",
            json={
                "project_id": "proj-001",
                "text": "测试文本",
                "revision_mode": "anti-detect",
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["revision_applied"] is True
        assert data["revision_info"]["mode_used"] == "anti-detect"

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_generate_with_aigc_detection(self, mock_run, client, auth_headers):
        """Should return AIGC detection results."""
        mock_run.return_value = _mock_pipeline_result(
            aigc_detection={
                "ai_score": 65,
                "verdict": "likely_ai",
                "features": {"paragraph_uniformity": 80, "hedge_density": 70},
                "summary": "AI 生成概率较高",
            },
        )

        response = client.post(
            "/ai/continuation/generate",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["aigc_detection"]["ai_score"] == 65
        assert data["aigc_detection"]["verdict"] == "likely_ai"

    def test_generate_missing_project_id(self, client, auth_headers):
        """Should return 422 for missing required fields."""
        response = client.post(
            "/ai/continuation/generate",
            json={"text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 422


class TestStreamEndpoint:
    """Test POST /ai/continuation/stream endpoint."""

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_stream_returns_sse(self, mock_run, client, auth_headers):
        """Stream endpoint should return SSE events."""
        mock_run.return_value = _mock_pipeline_result()

        response = client.post(
            "/ai/continuation/stream",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert "text/event-stream" in response.headers.get("content-type", "")

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_stream_contains_complete_event(self, mock_run, client, auth_headers):
        """Stream should emit a 'complete' event with the result."""
        mock_run.return_value = _mock_pipeline_result()

        response = client.post(
            "/ai/continuation/stream",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        # Parse SSE events from response body
        body = response.text
        assert "complete" in body or "event:" in body


class TestPipelineResponseSchema:
    """Test that pipeline responses match the expected schema."""

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_response_has_all_new_fields(self, mock_run, client, auth_headers):
        """Response should include all new fields from InkOS optimizations."""
        mock_run.return_value = _mock_pipeline_result(
            continuity_report={
                "severity": "medium",
                "summary": "有风险",
                "overall_score": 70,
                "timeline_conflicts": [{"issue": "test", "reason": "r", "evidence": "", "suggestion": ""}],
                "character_conflicts": [],
                "world_rule_conflicts": [],
                "knowledge_boundary_conflicts": [],
                "open_loop_misalignment": [],
                "style_violations": [{"issue": "s", "reason": "r", "evidence": "", "suggestion": ""}],
                "ai_tell_issues": [{"severity": "warning", "category": "c", "description": "d", "suggestion": ""}],
            },
            aigc_detection={
                "ai_score": 45,
                "verdict": "uncertain",
                "features": {"paragraph_uniformity": 30, "hedge_density": 20},
                "summary": "无法确定",
            },
            revision_applied=True,
            revision_info={
                "classification": "mixed",
                "mode_used": "rewrite",
                "original_score": 50,
                "revised_score": 70,
                "fixed_issues": ["问题1"],
            },
        )

        response = client.post(
            "/ai/continuation/generate",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()

        # Top-level fields
        assert "aigc_detection" in data
        assert "revision_applied" in data
        assert "revision_info" in data

        # Continuity report new fields
        cr = data["continuity_report"]
        assert "overall_score" in cr
        assert "style_violations" in cr
        assert "ai_tell_issues" in cr
        assert len(cr["style_violations"]) == 1
        assert len(cr["ai_tell_issues"]) == 1

        # AIGC detection
        aigc = data["aigc_detection"]
        assert aigc["ai_score"] == 45
        assert aigc["verdict"] == "uncertain"

        # Revision info
        ri = data["revision_info"]
        assert ri["mode_used"] == "rewrite"
        assert ri["original_score"] == 50
        assert ri["revised_score"] == 70


class TestGenerateEndpointEdgeCases:
    """Test edge cases for the generate endpoint."""

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_generate_with_all_revision_modes(self, mock_run, client, auth_headers):
        """All revision modes should be accepted."""
        modes = ["auto", "polish", "rewrite", "rework", "anti-detect", "spot-fix"]
        for mode in modes:
            mock_run.return_value = _mock_pipeline_result()
            response = client.post(
                "/ai/continuation/generate",
                json={"project_id": "proj-001", "text": "测试", "revision_mode": mode},
                headers=auth_headers,
            )
            assert response.status_code == 200, f"Mode '{mode}' should be accepted"

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_generate_with_empty_text(self, mock_run, client, auth_headers):
        """Empty text should still be accepted (pipeline handles it)."""
        mock_run.return_value = _mock_pipeline_result(final_content="")
        response = client.post(
            "/ai/continuation/generate",
            json={"project_id": "proj-001", "text": ""},
            headers=auth_headers,
        )
        assert response.status_code == 200

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_generate_pipeline_error(self, mock_run, client, auth_headers):
        """Pipeline errors should return 500."""
        mock_run.side_effect = RuntimeError("Pipeline failed")
        response = client.post(
            "/ai/continuation/generate",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 500
