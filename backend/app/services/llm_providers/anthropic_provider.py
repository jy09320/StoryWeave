"""Anthropic (Claude) LLM provider.

Handles the Anthropic-specific API format, including the separate ``system``
parameter and message structure.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import AsyncIterator

from anthropic import AsyncAnthropic
import httpx

logger = logging.getLogger(__name__)

# Global timeout for LLM API calls (connect, read, write, pool)
_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)


class AnthropicProvider:
    """Provider implementation for the Anthropic Messages API."""

    def __init__(self) -> None:
        self._clients: dict[str, AsyncAnthropic] = {}

    @property
    def provider_id(self) -> str:
        return "anthropic"

    # -- Client management ---------------------------------------------------

    @staticmethod
    def _cache_key(api_key: str | None, base_url: str | None) -> str:
        raw = f"{api_key or ''}:{base_url or ''}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _get_client(self, api_key: str | None, base_url: str | None) -> AsyncAnthropic:
        key = self._cache_key(api_key, base_url)
        client = self._clients.get(key)
        if client is None:
            client = AsyncAnthropic(api_key=api_key, base_url=base_url, timeout=_LLM_TIMEOUT)
            self._clients[key] = client
        return client

    # -- Message conversion --------------------------------------------------

    @staticmethod
    def _extract_system(messages: list[dict]) -> tuple[str | None, list[dict]]:
        """Extract the system message from the messages list.

        Anthropic's API takes ``system`` as a separate parameter rather than
        inside the messages array.  This method pulls out the first
        ``role="system"`` message and returns the remaining user/assistant
        messages.

        Returns:
            (system_text, non_system_messages)
        """
        system_text: str | None = None
        remaining: list[dict] = []

        for msg in messages:
            if msg.get("role") == "system" and system_text is None:
                system_text = msg.get("content", "")
            else:
                remaining.append(msg)

        return system_text, remaining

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
        """Stream text chunks from the Anthropic Messages API."""
        client = self._get_client(api_key, base_url)
        system_text, user_messages = self._extract_system(messages)

        kwargs: dict = dict(
            model=model,
            messages=user_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if system_text is not None:
            kwargs["system"] = system_text

        async with client.messages.stream(**kwargs) as stream:
            async for text_chunk in stream.text_stream:
                yield text_chunk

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
        """Return the complete text response from the Anthropic Messages API."""
        client = self._get_client(api_key, base_url)
        system_text, user_messages = self._extract_system(messages)

        kwargs: dict = dict(
            model=model,
            messages=user_messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if system_text is not None:
            kwargs["system"] = system_text

        response = await client.messages.create(**kwargs)

        content = getattr(response, "content", None) or []
        texts: list[str] = []
        for item in content:
            text_value = getattr(item, "text", None)
            if isinstance(text_value, str) and text_value:
                texts.append(text_value)

        if texts:
            return "".join(texts)

        raise RuntimeError("Anthropic response content is empty")

    # -- Capability flags ----------------------------------------------------

    def supports_streaming(self) -> bool:
        return True

    def supports_structured_output(self) -> bool:
        return False

    def supports_tool_calling(self) -> bool:
        return True
