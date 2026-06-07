"""API integration tests for Chapters endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.chapters import router as chapters_router


class MockUser:
    id = "test-user-id"
    is_active = True


def _make_app(*, with_auth=True):
    test_app = FastAPI()
    test_app.include_router(chapters_router, prefix="/chapters")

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


class TestChaptersValidation:
    """Test request validation."""

    def test_create_missing_project_id(self, auth_client, auth_headers):
        response = auth_client.post("/chapters/", json={"title": "第一章"}, headers=auth_headers)
        assert response.status_code == 422

    def test_create_missing_title(self, auth_client, auth_headers):
        response = auth_client.post("/chapters/", json={"project_id": "proj-001"}, headers=auth_headers)
        assert response.status_code == 422

    def test_create_empty_body(self, auth_client, auth_headers):
        response = auth_client.post("/chapters/", json={}, headers=auth_headers)
        assert response.status_code == 422


class TestChaptersAuth:
    """Test authentication requirements."""

    def test_list_no_auth(self, no_auth_client):
        assert no_auth_client.get("/chapters/by-project/proj-001").status_code in (401, 403)

    def test_create_no_auth(self, no_auth_client):
        assert no_auth_client.post("/chapters/", json={"project_id": "p", "title": "t"}).status_code in (401, 403)

    def test_get_no_auth(self, no_auth_client):
        assert no_auth_client.get("/chapters/ch-001").status_code in (401, 403)

    def test_update_no_auth(self, no_auth_client):
        assert no_auth_client.put("/chapters/ch-001", json={"title": "t"}).status_code in (401, 403)

    def test_delete_no_auth(self, no_auth_client):
        assert no_auth_client.delete("/chapters/ch-001").status_code in (401, 403)

    def test_memory_no_auth(self, no_auth_client):
        assert no_auth_client.get("/chapters/ch-001/memory").status_code in (401, 403)

    def test_versions_no_auth(self, no_auth_client):
        assert no_auth_client.get("/chapters/ch-001/versions").status_code in (401, 403)
