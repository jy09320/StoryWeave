"""Outbound model policy shared by interactive requests and workers."""
from collections import Counter, deque
from contextlib import ExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from time import monotonic
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from app.core.config import settings
from app.services.model_cards import get_provider_preset, list_all_services

MISSING_KEY = "请填入自己的 Key，再重试。"
STALE_CONFIG = "模型配置已变更，请确认当前配置后重新发起。"
# Only non-secret references cross a queue or task boundary.
job_config: ContextVar[dict | None] = ContextVar("job_config", default=None)
caller: ContextVar[str] = ContextVar("model_caller", default="")


@contextmanager
def pinned_config(reference):
    token = job_config.set(reference)
    try:
        yield
    finally:
        job_config.reset(token)


def endpoint(provider: str, address: str | None) -> str:
    preset = get_provider_preset(provider)
    url = (address or (preset.base_url if preset else "")).strip().rstrip("/")
    if provider == "anthropic" and url == "https://api.anthropic.com/v1":
        url = "https://api.anthropic.com"  # the Anthropic SDK adds /v1
    public = {p.base_url.rstrip("/") for p in list_all_services()
              if p.base_url.startswith("https://") and "YOUR_" not in p.base_url}
    public.add("https://api.anthropic.com")
    trusted = {v.strip().rstrip("/") for v in settings.OUKI_TRUSTED_MODEL_URLS.split(",") if v.strip()}
    if url not in public | trusted:
        raise HTTPException(400, "请填写受信任的模型地址，或联系站点管理员添加该地址。")
    parts = urlsplit(url)
    if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None
            or parts.query or parts.fragment or "\\" in url):
        raise HTTPException(400, "模型地址不能包含凭据、参数或片段。")
    return url


class CallLimits:
    """One event loop per worker. Bound active streams and starts over a rolling minute."""

    def __init__(self, concurrent=4, per_minute=60):
        self.concurrent = concurrent
        self.per_minute = per_minute
        self.active = Counter()
        self.starts = deque()

    @contextmanager
    def slot(self, owner_id):
        now = monotonic()
        while self.starts and self.starts[0][0] <= now - 60:
            self.starts.popleft()
        if (self.active[owner_id] >= self.concurrent or sum(self.active.values()) >= 24
                or len(self.starts) >= 600 or sum(uid == owner_id for _, uid in self.starts) >= self.per_minute):
            raise HTTPException(429, "模型请求过多，请稍后重试。")
        self.starts.append((now, owner_id))
        self.active[owner_id] += 1
        try:
            yield
        finally:
            self.active[owner_id] -= 1
            if not self.active[owner_id]:
                del self.active[owner_id]


limits = CallLimits()


class _LimitedStream(httpx.AsyncByteStream):
    def __init__(self, stream, lease):
        self.stream = stream
        self.lease = lease

    async def __aiter__(self):
        try:
            async for chunk in self.stream:
                yield chunk
        finally:
            self.lease.close()

    async def aclose(self):
        try:
            await self.stream.aclose()
        finally:
            self.lease.close()


class ModelTransport(httpx.AsyncHTTPTransport):
    """Hold the slot through the final byte, including SSE and SDK retries."""

    async def handle_async_request(self, request):
        with ExitStack() as stack:
            owner = caller.get()
            stack.enter_context(limits.slot(owner))
            if job_config.get() is not None:
                # Queued checks, repairs and retries can outlive the initial write request.
                from app.core.database import async_session
                from app.services.runtime_ai_config import runtime_ai_config_service

                async with async_session() as db:
                    await runtime_ai_config_service.get_effective_config(db, owner)
            # Never attach server-wide organisation, project or secondary bearer credentials.
            for header in ("openai-organization", "openai-project"):
                request.headers.pop(header, None)
            if "x-api-key" in request.headers:
                request.headers.pop("authorization", None)
            response = await super().handle_async_request(request)
            if response.is_redirect:
                await response.aclose()
                raise HTTPException(400, "模型地址发生重定向，请确认服务地址。")
            response.stream = _LimitedStream(response.stream, stack.pop_all())
            return response


def model_http(timeout=60):
    return httpx.AsyncClient(transport=ModelTransport(), timeout=timeout, follow_redirects=False, trust_env=False)


@asynccontextmanager
async def provider_session(client):
    """Credentials live only for the request. Never log SDK error bodies."""
    from anthropic import APIError as AnthropicError
    from openai import APIError as OpenAIError
    from app.services.llm_error_wrapper import wrap_llm_error

    try:
        yield client
    except (OpenAIError, AnthropicError, httpx.HTTPError) as exc:
        if isinstance(exc.__cause__, HTTPException):
            raise exc.__cause__ from None
        status = getattr(exc, "status_code", None)
        raise HTTPException(429 if status == 429 else 502, wrap_llm_error(exc)) from None
    finally:
        await client.close()
