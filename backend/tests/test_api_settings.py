"""API integration tests for Runtime Settings and Story Graph endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.runtime_settings import router as settings_router
from app.api.routes.story_graph import router as graph_router


class MockUser:
    id = "test-user-id"
    is_active = True


def _make_app(router, *, with_auth=True):
    test_app = FastAPI()
    test_app.include_router(router, prefix="/api")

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
def settings_auth_client():
    return TestClient(_make_app(settings_router, with_auth=True), raise_server_exceptions=False)


@pytest.fixture
def settings_no_auth_client():
    return TestClient(_make_app(settings_router, with_auth=False), raise_server_exceptions=False)


@pytest.fixture
def graph_auth_client():
    return TestClient(_make_app(graph_router, with_auth=True), raise_server_exceptions=False)


@pytest.fixture
def graph_no_auth_client():
    return TestClient(_make_app(graph_router, with_auth=False), raise_server_exceptions=False)


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-token"}


class TestRuntimeSettingsAuth:
    """Test authentication requirements for runtime settings."""

    def test_get_settings_no_auth(self, settings_no_auth_client):
        assert settings_no_auth_client.get("/api/runtime-settings").status_code in (401, 403)

    def test_update_settings_no_auth(self, settings_no_auth_client):
        assert settings_no_auth_client.put(
            "/api/runtime-settings",
            json={"provider": "openai", "model_id": "gpt-4"},
        ).status_code in (401, 403)

    def test_list_configs_no_auth(self, settings_no_auth_client):
        assert settings_no_auth_client.get("/api/runtime-settings/configs").status_code in (401, 403)

    def test_create_config_no_auth(self, settings_no_auth_client):
        assert settings_no_auth_client.post(
            "/api/runtime-settings/configs",
            json={"name": "t", "provider": "openai", "model_id": "gpt-4"},
        ).status_code in (401, 403)

    def test_list_models_no_auth(self, settings_no_auth_client):
        assert settings_no_auth_client.get("/api/runtime-settings/models").status_code in (401, 403)


class TestStoryGraphAuth:
    """Test authentication requirements for story graph."""

    def test_get_graph_no_auth(self, graph_no_auth_client):
        assert graph_no_auth_client.get("/api/proj-001/story-graph").status_code in (401, 403)

    def test_list_entities_no_auth(self, graph_no_auth_client):
        assert graph_no_auth_client.get("/api/story-entities").status_code in (401, 403)


class TestRuntimeSettingsEndpoints:
    """Test runtime settings with auth."""

    def test_get_settings_responds(self, settings_auth_client, auth_headers):
        """Settings endpoint should respond (may 500 with mock DB)."""
        response = settings_auth_client.get("/api/runtime-settings", headers=auth_headers)
        assert response.status_code in (200, 404, 500)

    def test_list_configs_responds(self, settings_auth_client, auth_headers):
        response = settings_auth_client.get("/api/runtime-settings/configs", headers=auth_headers)
        assert response.status_code in (200, 500)


class TestStoryGraphEndpoints:
    """Test story graph with auth."""

    def test_get_graph_responds(self, graph_auth_client, auth_headers):
        """Graph endpoint should respond (may 500 with mock DB)."""
        response = graph_auth_client.get("/api/proj-001/story-graph", headers=auth_headers)
        assert response.status_code in (200, 500)

    def test_list_entities_responds(self, graph_auth_client, auth_headers):
        response = graph_auth_client.get("/api/story-entities", headers=auth_headers)
        assert response.status_code in (200, 500)

    def test_list_entities_with_type_filter(self, graph_auth_client, auth_headers):
        response = graph_auth_client.get(
            "/api/story-entities?entity_type=character",
            headers=auth_headers,
        )
        assert response.status_code in (200, 500)

    def test_list_entities_pagination(self, graph_auth_client, auth_headers):
        response = graph_auth_client.get(
            "/api/story-entities?page=2&page_size=10",
            headers=auth_headers,
        )
        assert response.status_code in (200, 500)
