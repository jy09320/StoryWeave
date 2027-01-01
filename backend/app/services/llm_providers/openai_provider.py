"""OpenAI-compatible LLM provider.

Covers OpenAI, DeepSeek, Moonshot, Zhipu, Bailian, MiniMax, SiliconFlow,
OpenRouter, Ollama, and any other OpenAI-compatible API endpoint.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from openai import AsyncOpenAI
import httpx
from fastapi import HTTPException

from app.services.byok import MISSING_KEY, endpoint, model_http, provider_session

logger = logging.getLogger(__name__)

# Global timeout for LLM API calls (connect, read, write, pool)
_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)


class OpenAIProvider:
    """Provider implementation for OpenAI-compatible APIs."""

    def __init__(self, provider_id: str = "openai") -> None:
        self._provider_id = provider_id

    @property
    def provider_id(self) -> str:
        return self._provider_id

    # -- Client management ---------------------------------------------------

    def _get_client(self, api_key: str | None, base_url: str | None) -> AsyncOpenAI:
        if not api_key or not api_key.strip():
            raise HTTPException(400, MISSING_KEY)
        return AsyncOpenAI(api_key=api_key, base_url=endpoint(self.provider_id, base_url),
                          http_client=model_http(_LLM_TIMEOUT), timeout=_LLM_TIMEOUT, max_retries=0)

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
        async with provider_session(self._get_client(api_key, base_url)) as client:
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
        async with provider_session(self._get_client(api_key, base_url)) as client:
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
