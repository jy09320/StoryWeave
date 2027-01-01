"""Exercise credential resolution via the real API, PostgreSQL and a fake model."""
import json
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.models import ReadingJob
from app.services import reading_jobs
from app.services.ai_service import ai_service
from app.services.step_model_router import StepModelRouter
from tests.test_reading_context import auth, client, params, stories

pytestmark = pytest.mark.asyncio
ROOT = "ai/runtime-settings"
CONFIGS = ROOT + "/configs"
KEY = "account-one-private-key"


async def create(client, name="one", key=KEY, **extra):
    body = dict(name=name, model_id="gpt-4o", api_key=key)
    response = await client.post(CONFIGS, json={**body, **extra})
    assert response.status_code == 200
    if key:
        assert key not in response.text
    return response.json()["id"]


async def test_no_global_or_other_config_key(client, accounts, db, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "environment-only")
    monkeypatch.setattr(settings, "OPENAI_BASE_URL", "https://environment.invalid")
    monkeypatch.setenv("OPENAI_API_KEY", "sdk-env")
    provider = AsyncMock()
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: provider)
    await create(client, key=None)
    await create(client, "other")
    for user in accounts[:2]:
        state = (await client.get(ROOT, headers=auth(user))).json()
        assert not state["api_key_masked"] and not state["base_url"]
        with pytest.raises(HTTPException, match="请填入自己的 Key"):
            await ai_service.generate_runtime_probe_text(db, owner_id=user.id, instruction="test", text="test")
    provider.generate_text.assert_not_called()
    missing = await client.get(ROOT + "/models")
    assert missing.status_code == 400 and "请填入自己的 Key" in missing.text


async def test_no_key_on_legacy_project(client, monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "environment-only")
    provider = AsyncMock()
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: provider)
    provider.generate_text.return_value = "unexpected call"
    project = await client.post("projects/", json={"title": "test", "type": "original"})
    response = await client.post("ai/generate-once", json={"project_id": project.json()["id"], "text": "old"})
    assert response.status_code == 400 and "请填入自己的 Key" in response.text
    provider.generate_text.assert_not_called()


async def test_change_destination_requires_new_key_and_explicit_clear(client, accounts, db):
    config = await create(client)
    path = CONFIGS + "/" + config
    assert (await client.put(path, json={"api_key": " "})).json()["api_key_masked"]
    for patch in ({"provider": "xai"}, {"base_url": "https://api.x.ai/v1"}):
        assert (await client.put(path, json=patch)).status_code == 400
    assert (await client.put(ROOT, json={"model_id": "grok", "provider": "xai"})).status_code == 400
    assert (await client.put(path, json={"provider": "xai", "api_key": "replacement"})).status_code == 200
    config = await ai_service.resolve_runtime_config(db, "xai", "grok", accounts[0].id)
    assert (config["base_url"], config["api_key"]) == ("https://api.x.ai/v1", "replacement")
    with pytest.raises(HTTPException):
        await ai_service.resolve_runtime_config(db, "openai", None, accounts[0].id)
    assert (await client.put(path, json={"clear_api_key": True})).json()["api_key_masked"] is None
    assert (await client.delete(path)).status_code == 200
    assert not (await client.get(ROOT)).json()["api_key_masked"]


async def test_named_probe_owner_and_masked_errors(client, accounts, monkeypatch):
    await create(client)
    other = await create(client, "second", "second-private", provider="xai", model_id="grok")
    url = ROOT + "/capabilities/check?config_id=" + other
    provider = AsyncMock()
    provider.generate_text.side_effect = ["OK", '{"ok":true}']
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: provider)
    response = await client.post(url, json={}, headers=auth(accounts[1]))
    assert response.status_code == 404
    provider.generate_text.assert_not_called()
    assert (await client.post(url, json={})).json()["provider"] == "xai"
    assert provider.generate_text.await_count == 2
    for call in provider.generate_text.await_args_list:
        assert call.kwargs["api_key"] == "second-private"
        assert call.kwargs["base_url"] == "https://api.x.ai/v1"
    provider.generate_text.side_effect = RuntimeError(KEY)
    failed = await client.post(ROOT + "/capabilities/check", json={})
    assert KEY not in failed.text
    invalid = await client.post(CONFIGS, json={"api_key": KEY})
    assert invalid.status_code == 422 and KEY not in invalid.text


async def test_untrusted_target_and_step_secrets(client):
    for url in ("http://127.0.0.1:8000", "https://bad.invalid/v1", "https://user@api.openai.com/v1",
                "https://api.openai.com/v1?token=test"):
        response = await client.post(CONFIGS, json=dict(name=url, api_key=KEY, model_id="m", base_url=url))
        assert response.status_code == 400
    router = StepModelRouter(step_overrides={"writer": {"api_key": KEY, "base_url": "bad", "model_id": "ok"}})
    assert router.to_dict()["step_overrides"]["writer"] == {"model_id": "ok"}


async def test_queued_run_never_borrows_replacement(client, stories, db, monkeypatch):
    monkeypatch.setattr(settings, "OUKI_READER_ENABLED", True)
    monkeypatch.delenv("OUKI_CANON_SOURCE_URL", raising=False)
    await reading_jobs.run_once()
    first = await create(client)
    second = await create(client, "second", "replacement-key")
    fake = AsyncMock()
    monkeypatch.setattr("app.services.llm_providers.get_provider", lambda _: fake)
    request = params(stories[0], request_id="pinned")
    response = await client.post("reading/runs", json=request)
    run_id = response.json()["run_id"]
    job = await db.scalar(select(ReadingJob).where(ReadingJob.id == run_id))
    assert first in json.dumps(job.payload) and KEY not in json.dumps(job.payload)
    assert (await client.post(f"{CONFIGS}/{second}/activate")).status_code == 200
    assert (await client.delete(f"{CONFIGS}/{first}")).status_code == 200
    assert (await client.post("reading/runs", json=request)).json()["run_id"] == run_id
    assert await reading_jobs.run_once()
    run = (await client.get("reading/runs/" + run_id)).json()
    assert run["events"][-1]["reason"] == "configuration"
    fake.generate_stream.assert_not_called()


async def test_stream_and_frequency_limits_are_per_owner():
    from app.services.byok import CallLimits

    limits = CallLimits(concurrent=1, per_minute=2)
    with limits.slot("a"):
        with pytest.raises(HTTPException) as exc:
            with limits.slot("a"):
                pytest.fail("concurrent request started")
        assert exc.value.status_code == 429
        with limits.slot("b"):
            pass
    with limits.slot("a"):
        pass
    with pytest.raises(HTTPException):
        with limits.slot("a"):
            pytest.fail("third request started")


async def test_probe_and_model_list_distinguish_quota_from_throttling(client, monkeypatch):
    import httpx

    await create(client)

    async def failed(self, request):
        return httpx.Response(429, json={"error": {"code": code, "message": KEY}}, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", failed)
    for code, hint in [("insufficient_quota", "检查提供商账户"), ("rate_limit_exceeded", "稍后重试")]:
        listing = await client.get(ROOT + "/models")
        probe = await client.post(ROOT + "/capabilities/check", json={})
        assert listing.status_code == 502 and hint in listing.text
        assert probe.status_code == 200 and hint in probe.json()["text_generation"]["detail"]
        assert KEY not in listing.text + probe.text


async def test_sdk_quota_survives_wrapping_without_retry():
    import httpx
    from openai import RateLimitError
    from app.services import byok
    from app.services.llm_error_wrapper import failure_kind
    from app.services.llm_resilience import is_transient_error

    response = httpx.Response(429, request=httpx.Request("POST", "https://example.invalid"))
    with pytest.raises(HTTPException) as raised:
        async with byok.provider_session(AsyncMock()):
            raise RateLimitError(KEY, response=response, body={"code": "insufficient_quota"})
    assert KEY not in str(raised.value)
    assert failure_kind(raised.value) == "quota"
    assert not is_transient_error(raised.value)


async def test_sdk_defaults_and_upstream_failure_do_not_expose_key(client, monkeypatch, caplog):
    import httpx
    from app.services.llm_providers.openai_provider import OpenAIProvider
    from app.services.llm_providers.anthropic_provider import AnthropicProvider

    monkeypatch.setenv("OPENAI_API_KEY", "host-only")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "host-only")
    for provider in (OpenAIProvider(), AnthropicProvider()):
        with pytest.raises(HTTPException):
            provider._get_client(None, None)
    await create(client)
    calls = []

    async def fake(self, request):
        calls.append(str(request.url))
        return httpx.Response(401, json={"error": {"message": KEY}}, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", fake)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://host.invalid/v1")
    response = await client.get(ROOT + "/models")
    assert response.status_code == 502 and KEY not in response.text
    response = await client.post(ROOT + "/capabilities/check", json={})
    assert KEY not in response.text and KEY not in caplog.text
    assert calls == ["https://api.openai.com/v1/models", "https://api.openai.com/v1/chat/completions"]


async def test_portrait_does_not_repurpose_text_credentials(client, monkeypatch):
    await create(client)
    portrait = AsyncMock(return_value=[])
    monkeypatch.setattr("app.api.routes.characters.portrait_service.get_available_models", portrait)
    result = await client.get("characters/portrait-models")
    assert result.status_code == 400
    portrait.assert_not_called()


async def test_transport_holds_stream_slot_and_rejects_redirects(monkeypatch):
    import httpx
    from app.services import byok

    seen = []

    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"first"

    async def send(self, request):
        seen.append(request)
        if request.url.path == "/redirect":
            return httpx.Response(307, headers={"Location": "https://different.invalid"}, stream=Stream())
        return httpx.Response(200, stream=Stream())

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    monkeypatch.setattr(byok, "limits", byok.CallLimits(concurrent=1, per_minute=4))
    async with byok.model_http() as http:
        async with http.stream("GET", "https://example.invalid/stream") as first:
            with pytest.raises(HTTPException) as exc:
                await http.get("https://example.invalid/parallel")
            assert exc.value.status_code == 429
            assert await first.aread() == b"first"
        with pytest.raises(HTTPException, match="重定向"):
            await http.get("https://example.invalid/redirect")
        assert not byok.limits.active
        assert len(seen) == 2


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
async def test_agent_uses_guarded_client(provider):
    from app.api.routes.project_asset_ai import _asset_model
    from app.services.byok import model_http, endpoint
    async with model_http() as http:
        config = dict(provider=provider, api_key=KEY, model_id="test", base_url=endpoint(provider, None))
        model = _asset_model(config, http)
        sdk = model._async_client if provider == "anthropic" else model.root_async_client
        assert sdk._client is http
        assert sdk.api_key == KEY


async def test_config_change_while_queued_is_rejected(client, accounts, db):
    from app.services.byok import pinned_config
    from app.services.runtime_ai_config import runtime_ai_config_service as runtime

    owner = accounts[0].id
    config = await create(client)
    ref = await runtime.reference(db, owner)
    with pinned_config(ref):
        assert (await ai_service.resolve_runtime_config(db, None, None, owner))["api_key"] == KEY
        result = await client.put(CONFIGS + "/" + config, json={"api_key": "replacement"})
        assert result.status_code == 200
        with pytest.raises(HTTPException, match="已变更"):
            await ai_service.resolve_runtime_config(db, None, None, owner)


async def test_address_removed_or_replaced_and_service_switch(client, accounts, db):
    config = await create(client, base_url="https://api.deepseek.com/v1")
    path = CONFIGS + "/" + config
    assert (await client.put(path, json={"base_url": None})).status_code == 400
    assert (await client.put(path, json={"provider": "xai", "api_key": "new"})).status_code == 200
    updated = await ai_service.resolve_runtime_config(db, None, None, accounts[0].id)
    assert updated["base_url"] == "https://api.x.ai/v1" and updated["api_key"] == "new"
    assert (await client.put(path, json={"base_url": "https://api.openai.com/v1"})).status_code == 400
    assert (await client.put(path, json={"clear_api_key": True, "api_key": KEY})).status_code == 400
    assert (await client.get(ROOT + "/models?config_id=" + config, headers=auth(accounts[1]))).status_code == 404
    assert (await client.post(ROOT + "/doctor?config_id=" + config, headers=auth(accounts[1]))).status_code == 404


async def test_custom_gateway_requires_exact_operator_opt_in(client, accounts, db, monkeypatch):
    url = "https://gateway.example.org/v1"
    monkeypatch.setattr(settings, "OUKI_TRUSTED_MODEL_URLS", url + "/")
    await create(client, base_url=url, provider="openai_compatible")
    config = await ai_service.resolve_runtime_config(db, None, None, accounts[0].id)
    assert config["base_url"] == url
    monkeypatch.setattr(settings, "OUKI_TRUSTED_MODEL_URLS", "")
    with pytest.raises(HTTPException):
        await ai_service.resolve_runtime_config(db, None, None, accounts[0].id)
