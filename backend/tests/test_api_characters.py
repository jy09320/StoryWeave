"""API integration tests for Characters endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.characters import router as characters_router


class MockUser:
    id = "test-user-id"
    is_active = True


def _make_app(*, with_auth=True):
    test_app = FastAPI()
    test_app.include_router(characters_router, prefix="/characters")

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


class TestCharactersValidation:
    """Test request validation."""

    def test_create_missing_name(self, auth_client, auth_headers):
        response = auth_client.post("/characters/", json={}, headers=auth_headers)
        assert response.status_code == 422


class TestCharactersAuth:
    """Test authentication requirements."""

    def test_list_no_auth(self, no_auth_client):
        assert no_auth_client.get("/characters/").status_code in (401, 403)

    def test_create_no_auth(self, no_auth_client):
        assert no_auth_client.post("/characters/", json={"name": "t"}).status_code in (401, 403)

    def test_get_no_auth(self, no_auth_client):
        assert no_auth_client.get("/characters/char-001").status_code in (401, 403)

    def test_update_no_auth(self, no_auth_client):
        assert no_auth_client.put("/characters/char-001", json={"name": "t"}).status_code in (401, 403)

    def test_delete_no_auth(self, no_auth_client):
        assert no_auth_client.delete("/characters/char-001").status_code in (401, 403)

    def test_portrait_models_no_auth(self, no_auth_client):
        assert no_auth_client.get("/characters/portrait-models").status_code in (401, 403)
