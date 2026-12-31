"""LLM Provider Protocol -- strategy pattern interface for LLM backends.

Every provider must implement this protocol. Callers use ``get_provider()``
from the package ``__init__`` to obtain a concrete instance by provider_id.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """Unified interface for all LLM provider backends."""

    @property
    def provider_id(self) -> str:
        """Unique identifier for this provider (e.g. 'openai', 'anthropic')."""
        ...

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
        """Stream text chunks from the model.

        Each yielded value is a partial text string.  The full response is the
        concatenation of all yielded chunks.
        """
        ...  # pragma: no cover
        # Make this an async generator for type-checkers
        yield  # type: ignore[misc]  # pragma: no cover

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
        """Return the complete text response from the model."""
        ...

    def supports_streaming(self) -> bool:
        """Whether this provider supports streaming responses."""
        ...

    def supports_structured_output(self) -> bool:
        """Whether this provider supports structured / JSON output."""
        ...

    def supports_tool_calling(self) -> bool:
        """Whether this provider supports tool / function calling."""
        ...
