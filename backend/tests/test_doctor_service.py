"""Tests for doctor_service module."""

from __future__ import annotations

import httpx
import pytest

from app.services.doctor_service import run_doctor


@pytest.fixture(autouse=True)
def offline_provider(monkeypatch):
    async def reject(self, request):
        return httpx.Response(401, request=request, json={"error": {"message": "invalid test credential"}})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject)


class TestDoctorService:
    """Test doctor diagnostics."""

    @pytest.mark.asyncio
    async def test_no_api_key(self):
        """Should return error if no API key."""
        result = await run_doctor(api_key=None)
        assert result["overall"] == "error"
        assert any(c["name"] == "API Key" and c["status"] == "error" for c in result["checks"])

    @pytest.mark.asyncio
    async def test_with_api_key(self):
        """Should proceed with API key."""
        result = await run_doctor(
            provider="openai",
            model_id="gpt-4o",
            base_url="https://api.openai.com/v1",
            api_key="sk-test-invalid",
        )
        # Should have API Key check as ok
        assert any(c["name"] == "API Key" and c["status"] == "ok" for c in result["checks"])
        # Model probe will fail with invalid key, that's expected
        assert result["overall"] in ("warning", "error")

    @pytest.mark.asyncio
    async def test_provider_detection(self):
        """Should detect provider from base_url."""
        result = await run_doctor(
            api_key="sk-test",
            base_url="https://api.deepseek.com/v1",
        )
        provider_check = next(c for c in result["checks"] if c["name"] == "Provider 识别")
        assert provider_check["status"] == "ok"
        assert "DeepSeek" in provider_check["message"]

    @pytest.mark.asyncio
    async def test_model_card_lookup(self):
        """Should find model card for known models."""
        result = await run_doctor(
            api_key="sk-test",
            model_id="deepseek-r1",
            base_url="https://api.deepseek.com/v1",
        )
        card_check = next((c for c in result["checks"] if c["name"] == "Model Card"), None)
        assert card_check is not None
        assert card_check["status"] == "ok"
        assert "16384" in card_check["message"]  # max_output

    @pytest.mark.asyncio
    async def test_unknown_model(self):
        """Should warn about unknown model."""
        result = await run_doctor(
            api_key="sk-test",
            model_id="nonexistent-model",
            base_url="https://api.openai.com/v1",
        )
        card_check = next((c for c in result["checks"] if c["name"] == "Model Card"), None)
        assert card_check is not None
        assert card_check["status"] == "warning"
