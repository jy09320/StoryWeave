"""OpenAI-compatible LLM provider.

Covers OpenAI, DeepSeek, Moonshot, Zhipu, Bailian, MiniMax, SiliconFlow,
OpenRouter, Ollama, and any other OpenAI-compatible API endpoint.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import AsyncIterator

from openai import AsyncOpenAI
import httpx

logger = logging.getLogger(__name__)

# Global timeout for LLM API calls (connect, read, write, pool)
_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)


class OpenAIProvider:
    """Provider implementation for OpenAI-compatible APIs."""

    def __init__(self, provider_id: str = "openai") -> None:
        self._provider_id = provider_id
        self._clients: dict[str, AsyncOpenAI] = {}

    @property
    def provider_id(self) -> str:
        return self._provider_id

    # -- Client management ---------------------------------------------------

    @staticmethod
    def _cache_key(api_key: str | None, base_url: str | None) -> str:
        raw = f"{api_key or ''}:{base_url or ''}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _get_client(self, api_key: str | None, base_url: str | None) -> AsyncOpenAI:
        key = self._cache_key(api_key, base_url)
        client = self._clients.get(key)
        if client is None:
            client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=_LLM_TIMEOUT)
            self._clients[key] = client
        return client

    # -- Core methods --------------------------------------------------------

    async def generate_stream(
        self,
        *,
        api_key: str | None,
        base_url: str | None,
        model: str,
        messages: list[dict],
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[str]:
        """Stream text chunks from an OpenAI-compatible endpoint."""
        client = self._get_client(api_key, base_url)
        stream = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )

        async for chunk in stream:
            choices = getattr(chunk, "choices", None) or []
            for choice in choices:
                delta = getattr(choice, "delta", None)
                if delta is None:
                    continue
                content = getattr(delta, "content", None)
                if isinstance(content, str) and content:
                    yield content
                elif isinstance(content, list):
                    for item in content:
                        if isinstance(item, str) and item:
                            yield item
                        else:
                            text_value = getattr(item, "text", None)
                            if isinstance(text_value, str) and text_value:
                                yield text_value

    async def generate_text(
        self,
        *,
        api_key: str | None,
        base_url: str | None,
        model: str,
        messages: list[dict],
        temperature: float,
        max_tokens: int,
    ) -> str:
        """Return the complete text response from an OpenAI-compatible endpoint."""
        client = self._get_client(api_key, base_url)
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=False,
        )

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise RuntimeError(f"{self._provider_id} response missing choices")

        message = getattr(choices[0], "message", None)
        if message is None:
            raise RuntimeError(f"{self._provider_id} response missing message")

        content = getattr(message, "content", None)
        if isinstance(content, str):
            return content

        if isinstance(content, list):
            texts: list[str] = []
            for item in content:
                if isinstance(item, str) and item:
                    texts.append(item)
                else:
                    text_value = getattr(item, "text", None)
                    if isinstance(text_value, str) and text_value:
                        texts.append(text_value)
            if texts:
                return "".join(texts)

        raise RuntimeError(f"{self._provider_id} response content is empty or unsupported format")

    # -- Capability flags ----------------------------------------------------

    def supports_streaming(self) -> bool:
        return True

    def supports_structured_output(self) -> bool:
        return True

    def supports_tool_calling(self) -> bool:
        return True
