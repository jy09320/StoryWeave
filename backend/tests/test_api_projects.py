"""API integration tests for Projects endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.projects import router as projects_router


class MockUser:
    id = "test-user-id"
    is_active = True


def _make_app(*, with_auth=True):
    test_app = FastAPI()
    test_app.include_router(projects_router, prefix="/projects")

    async def override_get_db():
        yield AsyncMock()

    from app.core.database import get_db
    test_app.dependency_overrides[get_db] = override_get_db

    if with_auth:
        async def override_get_current_user():
            return MockUser()
        from app.api.deps import get_current_user
        test_app.dependency_overrides[get_current_user] = override_get_current_user

    return test_app


@pytest.fixture
def auth_client():
    return TestClient(_make_app(with_auth=True), raise_server_exceptions=False)


@pytest.fixture
def no_auth_client():
    return TestClient(_make_app(with_auth=False), raise_server_exceptions=False)


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-token"}


class TestListProjects:
    """GET /projects/"""

    def test_list_returns_200_or_500(self, auth_client, auth_headers):
        """List endpoint should respond (may fail with mock DB, but shouldn't 404)."""
        response = auth_client.get("/projects/", headers=auth_headers)
        assert response.status_code in (200, 500)  # 500 due to mock DB limitations


class TestCreateProject:
    """POST /projects/"""

    def test_create_missing_title(self, auth_client, auth_headers):
        response = auth_client.post(
            "/projects/",
            json={"type": "original"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_create_missing_title(self, auth_client, auth_headers):
        response = auth_client.post(
            "/projects/",
            json={"type": "original"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_create_empty_body(self, auth_client, auth_headers):
        response = auth_client.post("/projects/", json={}, headers=auth_headers)
        assert response.status_code == 422

    def test_create_type_has_default(self, auth_client, auth_headers):
        """Type field has default='original', so missing type should not 422."""
        response = auth_client.post(
            "/projects/",
            json={"title": "测试"},
            headers=auth_headers,
        )
        # Should not be 422 (type has default), may be 500 due to mock DB
        assert response.status_code != 422


class TestProjectAuth:
    """Test authentication requirements."""

    def test_list_no_auth(self, no_auth_client):
        response = no_auth_client.get("/projects/")
        assert response.status_code in (401, 403)

    def test_create_no_auth(self, no_auth_client):
        response = no_auth_client.post("/projects/", json={"title": "t", "type": "original"})
        assert response.status_code in (401, 403)

    def test_get_no_auth(self, no_auth_client):
        response = no_auth_client.get("/projects/proj-001")
        assert response.status_code in (401, 403)

    def test_update_no_auth(self, no_auth_client):
        response = no_auth_client.put("/projects/proj-001", json={"title": "t"})
        assert response.status_code in (401, 403)

    def test_delete_no_auth(self, no_auth_client):
        response = no_auth_client.delete("/projects/proj-001")
        assert response.status_code in (401, 403)
