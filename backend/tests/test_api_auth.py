"""API integration tests for Auth endpoints."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.auth import router as auth_router


def _make_app(*, with_auth_override=False):
    test_app = FastAPI()
    test_app.include_router(auth_router, prefix="/auth")

    async def override_get_db():
        yield AsyncMock()

    from app.core.database import get_db
    test_app.dependency_overrides[get_db] = override_get_db

    if with_auth_override:
        class MockUser:
            id = "test-user-id"
            is_active = True
            email = "test@example.com"
            hashed_password = "$2b$12$hashed"
            created_at = "2025-01-01T00:00:00"
            updated_at = "2025-01-01T00:00:00"

        async def override_get_current_user():
            return MockUser()
        from app.api.deps import get_current_user
        test_app.dependency_overrides[get_current_user] = override_get_current_user

    return test_app


@pytest.fixture
def client():
    return TestClient(_make_app(), raise_server_exceptions=False)


@pytest.fixture
def auth_client():
    return TestClient(_make_app(with_auth_override=True), raise_server_exceptions=False)


class TestRegisterValidation:
    """Test register request validation."""

    def test_register_invalid_email(self, client):
        response = client.post(
            "/auth/register",
            json={"email": "not-an-email", "password": "password123"},
        )
        assert response.status_code == 422

    def test_register_missing_password(self, client):
        response = client.post(
            "/auth/register",
            json={"email": "test@example.com"},
        )
        assert response.status_code == 422

    def test_register_missing_email(self, client):
        response = client.post(
            "/auth/register",
            json={"password": "password123"},
        )
        assert response.status_code == 422

    def test_register_empty_body(self, client):
        response = client.post("/auth/register", json={})
        assert response.status_code == 422


class TestLoginValidation:
    """Test login request validation."""

    def test_login_invalid_email(self, client):
        response = client.post(
            "/auth/login",
            json={"email": "bad", "password": "password123"},
        )
        assert response.status_code == 422

    def test_login_missing_password(self, client):
        response = client.post(
            "/auth/login",
            json={"email": "test@example.com"},
        )
        assert response.status_code == 422

    def test_login_empty_body(self, client):
        response = client.post("/auth/login", json={})
        assert response.status_code == 422


class TestGetMe:
    """GET /auth/me"""

    def test_get_me_no_auth(self, client):
        response = client.get("/auth/me")
        assert response.status_code in (401, 403)

    def test_get_me_with_auth(self, auth_client):
        response = auth_client.get(
            "/auth/me",
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "test@example.com"
