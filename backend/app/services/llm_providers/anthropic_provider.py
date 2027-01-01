"""Anthropic (Claude) LLM provider.

Handles the Anthropic-specific API format, including the separate ``system``
parameter and message structure.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from anthropic import AsyncAnthropic
import httpx
from fastapi import HTTPException

from app.services.byok import MISSING_KEY, endpoint, model_http, provider_session

logger = logging.getLogger(__name__)

# Global timeout for LLM API calls (connect, read, write, pool)
_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)


class AnthropicProvider:
    """Provider implementation for the Anthropic Messages API."""

    @property
    def provider_id(self) -> str:
        return "anthropic"

    # -- Client management ---------------------------------------------------

    def _get_client(self, api_key: str | None, base_url: str | None) -> AsyncAnthropic:
        if not api_key or not api_key.strip():
            raise HTTPException(400, MISSING_KEY)
        return AsyncAnthropic(api_key=api_key, base_url=endpoint(self.provider_id, base_url),
                              http_client=model_http(_LLM_TIMEOUT), timeout=_LLM_TIMEOUT, max_retries=0)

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
        async with provider_session(self._get_client(api_key, base_url)) as client:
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
        async with provider_session(self._get_client(api_key, base_url)) as client:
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
