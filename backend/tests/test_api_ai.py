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


# -- Fixtures --

@pytest.fixture
def mock_user():
    return MockUser()


@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.get = AsyncMock(return_value=MockUser())
    return db


def _make_app(*, with_auth=True, mock_db=None, mock_user=None):
    test_app = FastAPI()
    test_app.include_router(ai_router, prefix="/ai")

    async def override_get_db():
        db = mock_db or AsyncMock()
        db.execute.return_value = MagicMock()
        db.execute.return_value.scalar_one_or_none.return_value = None
        yield db

    from app.core.database import get_db
    test_app.dependency_overrides[get_db] = override_get_db

    if with_auth:
        async def override_get_current_user():
            return mock_user or MockUser()
        from app.api.deps import get_current_user
        test_app.dependency_overrides[get_current_user] = override_get_current_user

    return test_app


@pytest.fixture
def client():
    return TestClient(_make_app(with_auth=True), raise_server_exceptions=False)


@pytest.fixture
def no_auth_client():
    return TestClient(_make_app(with_auth=False), raise_server_exceptions=False)


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-token"}


# -- Tests --

class TestGenerateEndpoint:
    """Test POST /ai/continuation/generate — fire-and-forget."""

    def test_generate_returns_202(self, client, auth_headers):
        """Should return 202 Accepted with request_id."""
        response = client.post(
            "/ai/continuation/generate",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 202
        data = response.json()
        assert "request_id" in data
        assert data["status"] == "processing"

    def test_generate_missing_project_id(self, client, auth_headers):
        response = client.post(
            "/ai/continuation/generate",
            json={"text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_generate_no_auth(self, no_auth_client):
        response = no_auth_client.post(
            "/ai/continuation/generate",
            json={"project_id": "proj-001", "text": "测试"},
        )
        assert response.status_code in (401, 403)


class TestResultEndpoint:
    """Test GET /ai/continuation/result/{request_id}."""

    def test_result_not_found(self, client, auth_headers):
        response = client.get("/ai/continuation/result/nonexistent", headers=auth_headers)
        assert response.status_code == 404


class TestStreamEndpoint:
    """Test POST /ai/continuation/stream endpoint."""

    @patch("app.services.continuation_pipeline_service.continuation_pipeline_service.run", new_callable=AsyncMock)
    def test_stream_returns_sse(self, mock_run, client, auth_headers):
        """Stream endpoint should return SSE events."""
        mock_run.return_value = {
            "final_content": "流式内容。",
            "continuity_report": {"severity": "low", "summary": "", "overall_score": 95},
            "aigc_detection": {"ai_score": 20, "verdict": "likely_human"},
            "revision_applied": False,
            "revision_info": None,
            "warnings": [],
            "fallbacks": [],
            "trace": [],
            "metadata": {},
        }

        response = client.post(
            "/ai/continuation/stream",
            json={"project_id": "proj-001", "text": "测试"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert "text/event-stream" in response.headers.get("content-type", "")


class TestContextPreviewEndpoint:
    """Test POST /ai/context-preview endpoint."""

    def test_context_preview_no_auth(self, no_auth_client):
        response = no_auth_client.post(
            "/ai/context-preview",
            json={"project_id": "proj-001", "text": "测试"},
        )
        assert response.status_code in (401, 403)


class TestRetrievalPreviewEndpoint:
    """Test POST /ai/retrieval-preview endpoint."""

    def test_retrieval_preview_no_auth(self, no_auth_client):
        response = no_auth_client.post(
            "/ai/retrieval-preview",
            json={"project_id": "proj-001", "text": "测试"},
        )
        assert response.status_code in (401, 403)


class TestStoryQAEndpoint:
    """Test POST /ai/story-qa endpoint."""

    def test_story_qa_no_auth(self, no_auth_client):
        response = no_auth_client.post(
            "/ai/story-qa",
            json={"project_id": "proj-001", "question": "这是什么？"},
        )
        assert response.status_code in (401, 403)
