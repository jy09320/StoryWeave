"""LLM Provider Registry -- strategy pattern dispatcher.

Usage::

    from app.services.llm_providers import get_provider

    provider = get_provider("openai")
    async for chunk in provider.generate_stream(...):
        print(chunk)

Call ``register_provider()`` to add custom providers at runtime.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.services.llm_providers.anthropic_provider import AnthropicProvider
from app.services.llm_providers.base import LLMProvider
from app.services.llm_providers.openai_provider import OpenAIProvider

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_PROVIDERS: dict[str, LLMProvider] = {}


def register_provider(provider: LLMProvider) -> None:
    """Register a provider instance by its ``provider_id``."""
    pid = provider.provider_id
    if pid in _PROVIDERS:
        logger.warning("Overwriting existing provider registration: %s", pid)
    _PROVIDERS[pid] = provider


def get_provider(provider_id: str) -> LLMProvider:
    """Return the registered provider for *provider_id*.

    Raises ``KeyError`` if the provider is not registered.
    """
    provider = _PROVIDERS.get(provider_id)
    if provider is None:
        available = ", ".join(sorted(_PROVIDERS.keys())) or "(none)"
        raise KeyError(
            f"LLM provider {provider_id!r} is not registered. "
            f"Available providers: {available}"
        )
    return provider


def list_providers() -> list[str]:
    """Return a sorted list of all registered provider IDs."""
    return sorted(_PROVIDERS.keys())


# ---------------------------------------------------------------------------
# Built-in registrations
# ---------------------------------------------------------------------------

# OpenAI-compatible providers -- they all share the same implementation but
# carry a distinct ``provider_id`` for logging and diagnostics.
_OPENAI_COMPAT_IDS = (
    "openai",
    "deepseek",
    "moonshot",
    "zhipu",
    "bailian",
    "minimax",
    "siliconflow",
    "openrouter",
    "ollama",
    "mistral",
    "groq",
    "together",
    "fireworks",
    "baidu",
    "spark",
    "tongyi",
    "azure",
    "ppio",
    "cohere",
    "replicate",
    "cloudflare",
    "xai",
)

for _pid in _OPENAI_COMPAT_IDS:
    register_provider(OpenAIProvider(provider_id=_pid))

# Anthropic
register_provider(AnthropicProvider())

__all__ = [
    "LLMProvider",
    "get_provider",
    "list_providers",
    "register_provider",
]
