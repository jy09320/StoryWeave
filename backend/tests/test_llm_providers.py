"""Tests for the LLM provider strategy pattern (llm_providers package).

These tests verify the protocol, registry, and provider implementations
without making real API calls.  External SDK calls are monkeypatched.
"""

from __future__ import annotations

import types
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.llm_providers import get_provider, list_providers, register_provider
from app.services.llm_providers.anthropic_provider import AnthropicProvider
from app.services.llm_providers.base import LLMProvider
from app.services.llm_providers.openai_provider import OpenAIProvider


# ---------------------------------------------------------------------------
# Protocol / interface tests
# ---------------------------------------------------------------------------


class TestProtocolConformance:
    """Verify that concrete providers satisfy the LLMProvider protocol."""

    def test_openai_provider_conforms(self):
        provider = OpenAIProvider()
        # isinstance check works because LLMProvider is a Protocol
        assert isinstance(provider, LLMProvider)

    def test_anthropic_provider_conforms(self):
        provider = AnthropicProvider()
        assert isinstance(provider, LLMProvider)

    def test_openai_provider_id_default(self):
        assert OpenAIProvider().provider_id == "openai"

    def test_openai_provider_id_custom(self):
        assert OpenAIProvider(provider_id="deepseek").provider_id == "deepseek"

    def test_anthropic_provider_id(self):
        assert AnthropicProvider().provider_id == "anthropic"


class TestCapabilityFlags:
    """Test capability flag methods on each provider."""

    def test_openai_capabilities(self):
        p = OpenAIProvider()
        assert p.supports_streaming() is True
        assert p.supports_structured_output() is True
        assert p.supports_tool_calling() is True

    def test_anthropic_capabilities(self):
        p = AnthropicProvider()
        assert p.supports_streaming() is True
        assert p.supports_structured_output() is False
        assert p.supports_tool_calling() is True


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------


class TestRegistry:
    """Test provider registration and lookup."""

    def test_builtin_providers_registered(self):
        providers = list_providers()
        # All OpenAI-compatible IDs
        for pid in ("openai", "deepseek", "moonshot", "zhipu", "bailian",
                     "minimax", "siliconflow", "openrouter", "ollama", "anthropic"):
            assert pid in providers, f"{pid} not in registered providers"

    def test_get_openai_provider(self):
        p = get_provider("openai")
        assert isinstance(p, OpenAIProvider)
        assert p.provider_id == "openai"

    def test_get_deepseek_provider(self):
        p = get_provider("deepseek")
        assert isinstance(p, OpenAIProvider)
        assert p.provider_id == "deepseek"

    def test_get_anthropic_provider(self):
        p = get_provider("anthropic")
        assert isinstance(p, AnthropicProvider)

    def test_get_unknown_provider_raises(self):
        with pytest.raises(KeyError, match="not_registered"):
            get_provider("not_registered")

    def test_register_custom_provider(self):
        custom = OpenAIProvider(provider_id="custom_llm")
        register_provider(custom)
        assert get_provider("custom_llm") is custom
        # Clean up
        from app.services.llm_providers import _PROVIDERS
        _PROVIDERS.pop("custom_llm", None)

    def test_list_providers_sorted(self):
        providers = list_providers()
        assert providers == sorted(providers)


# ---------------------------------------------------------------------------
# OpenAIProvider -- client cache tests
# ---------------------------------------------------------------------------


class TestOpenAIProviderClientCache:
    """Test that the OpenAI provider caches clients by hash."""

    def test_same_key_returns_same_client(self):
        p = OpenAIProvider()
        c1 = p._get_client("sk-abc", "https://api.openai.com/v1")
        c2 = p._get_client("sk-abc", "https://api.openai.com/v1")
        assert c1 is c2

    def test_different_key_returns_different_client(self):
        p = OpenAIProvider()
        c1 = p._get_client("sk-abc", "https://api.openai.com/v1")
        c2 = p._get_client("sk-def", "https://api.openai.com/v1")
        assert c1 is not c2

    def test_cache_key_deterministic(self):
        k1 = OpenAIProvider._cache_key("sk-abc", "https://api.openai.com/v1")
        k2 = OpenAIProvider._cache_key("sk-abc", "https://api.openai.com/v1")
        assert k1 == k2

    def test_cache_key_16_chars(self):
        k = OpenAIProvider._cache_key("sk-abc", "https://api.openai.com/v1")
        assert len(k) == 16


# ---------------------------------------------------------------------------
# AnthropicProvider -- client cache tests
# ---------------------------------------------------------------------------


class TestAnthropicProviderClientCache:
    """Test that the Anthropic provider caches clients by hash."""

    def test_same_key_returns_same_client(self):
        p = AnthropicProvider()
        c1 = p._get_client("sk-ant-abc", "https://api.anthropic.com")
        c2 = p._get_client("sk-ant-abc", "https://api.anthropic.com")
        assert c1 is c2

    def test_different_key_returns_different_client(self):
        p = AnthropicProvider()
        c1 = p._get_client("sk-ant-abc", "https://api.anthropic.com")
        c2 = p._get_client("sk-ant-def", "https://api.anthropic.com")
        assert c1 is not c2


# ---------------------------------------------------------------------------
# AnthropicProvider -- system message extraction
# ---------------------------------------------------------------------------


class TestAnthropicExtractSystem:
    """Test the _extract_system helper."""

    def test_extracts_system_message(self):
        messages = [
            {"role": "system", "content": "You are a writer."},
            {"role": "user", "content": "Write a story."},
        ]
        system_text, remaining = AnthropicProvider._extract_system(messages)
        assert system_text == "You are a writer."
        assert len(remaining) == 1
        assert remaining[0]["role"] == "user"

    def test_no_system_message(self):
        messages = [
            {"role": "user", "content": "Hello."},
        ]
        system_text, remaining = AnthropicProvider._extract_system(messages)
        assert system_text is None
        assert len(remaining) == 1

    def test_multiple_system_messages_uses_first(self):
        messages = [
            {"role": "system", "content": "First."},
            {"role": "system", "content": "Second."},
            {"role": "user", "content": "Hi."},
        ]
        system_text, remaining = AnthropicProvider._extract_system(messages)
        assert system_text == "First."
        # Second system message stays in remaining
        assert len(remaining) == 2
        assert remaining[0]["role"] == "system"
        assert remaining[0]["content"] == "Second."

    def test_empty_messages(self):
        system_text, remaining = AnthropicProvider._extract_system([])
        assert system_text is None
        assert remaining == []


# ---------------------------------------------------------------------------
# OpenAIProvider -- generate_text (mocked)
# ---------------------------------------------------------------------------


class TestOpenAIProviderGenerateText:
    """Test generate_text with mocked SDK calls."""

    @pytest.mark.asyncio
    async def test_returns_content_string(self):
        provider = OpenAIProvider()

        # Build a mock response
        mock_message = MagicMock()
        mock_message.content = "Hello, world!"
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

        with patch.object(provider, "_get_client", return_value=mock_client):
            result = await provider.generate_text(
                api_key="sk-test",
                base_url="https://api.openai.com/v1",
                model="gpt-4o",
                messages=[{"role": "user", "content": "Hi"}],
                temperature=0.7,
                max_tokens=100,
            )

        assert result == "Hello, world!"

    @pytest.mark.asyncio
    async def test_raises_on_empty_choices(self):
        provider = OpenAIProvider()
        mock_response = MagicMock()
        mock_response.choices = []

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

        with patch.object(provider, "_get_client", return_value=mock_client):
            with pytest.raises(RuntimeError, match="missing choices"):
                await provider.generate_text(
                    api_key="sk-test",
                    base_url=None,
                    model="gpt-4o",
                    messages=[{"role": "user", "content": "Hi"}],
                    temperature=0.7,
                    max_tokens=100,
                )

    @pytest.mark.asyncio
    async def test_handles_list_content(self):
        provider = OpenAIProvider()

        # Simulate content as a list of objects with .text
        item1 = MagicMock()
        item1.text = "Part 1 "
        item2 = MagicMock()
        item2.text = "Part 2"

        mock_message = MagicMock()
        mock_message.content = [item1, item2]
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

        with patch.object(provider, "_get_client", return_value=mock_client):
            result = await provider.generate_text(
                api_key="sk-test",
                base_url=None,
                model="gpt-4o",
                messages=[{"role": "user", "content": "Hi"}],
                temperature=0.7,
                max_tokens=100,
            )

        assert result == "Part 1 Part 2"


# ---------------------------------------------------------------------------
# OpenAIProvider -- generate_stream (mocked)
# ---------------------------------------------------------------------------


class TestOpenAIProviderGenerateStream:
    """Test generate_stream with mocked SDK calls."""

    @pytest.mark.asyncio
    async def test_yields_text_chunks(self):
        provider = OpenAIProvider()

        # Build mock stream chunks
        chunk1 = MagicMock()
        delta1 = MagicMock()
        delta1.content = "Hello"
        choice1 = MagicMock()
        choice1.delta = delta1
        chunk1.choices = [choice1]

        chunk2 = MagicMock()
        delta2 = MagicMock()
        delta2.content = " world"
        choice2 = MagicMock()
        choice2.delta = delta2
        chunk2.choices = [choice2]

        async def fake_stream():
            for c in [chunk1, chunk2]:
                yield c

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=fake_stream())

        with patch.object(provider, "_get_client", return_value=mock_client):
            chunks = []
            async for text in provider.generate_stream(
                api_key="sk-test",
                base_url=None,
                model="gpt-4o",
                messages=[{"role": "user", "content": "Hi"}],
                temperature=0.7,
                max_tokens=100,
            ):
                chunks.append(text)

        assert chunks == ["Hello", " world"]

    @pytest.mark.asyncio
    async def test_skips_empty_delta(self):
        provider = OpenAIProvider()

        chunk_empty = MagicMock()
        delta_empty = MagicMock()
        delta_empty.content = None
        choice_empty = MagicMock()
        choice_empty.delta = delta_empty
        chunk_empty.choices = [choice_empty]

        chunk_text = MagicMock()
        delta_text = MagicMock()
        delta_text.content = "text"
        choice_text = MagicMock()
        choice_text.delta = delta_text
        chunk_text.choices = [choice_text]

        async def fake_stream():
            for c in [chunk_empty, chunk_text]:
                yield c

        mock_client = AsyncMock()
        mock_client.chat.completions.create = AsyncMock(return_value=fake_stream())

        with patch.object(provider, "_get_client", return_value=mock_client):
            chunks = []
            async for text in provider.generate_stream(
                api_key="sk-test",
                base_url=None,
                model="gpt-4o",
                messages=[{"role": "user", "content": "Hi"}],
                temperature=0.7,
                max_tokens=100,
            ):
                chunks.append(text)

        assert chunks == ["text"]


# ---------------------------------------------------------------------------
# AnthropicProvider -- generate_text (mocked)
# ---------------------------------------------------------------------------


class TestAnthropicProviderGenerateText:
    """Test generate_text with mocked SDK calls."""

    @pytest.mark.asyncio
    async def test_returns_content_text(self):
        provider = AnthropicProvider()

        content_block = MagicMock()
        content_block.text = "Claude says hello."
        mock_response = MagicMock()
        mock_response.content = [content_block]

        mock_client = AsyncMock()
        mock_client.messages.create = AsyncMock(return_value=mock_response)

        with patch.object(provider, "_get_client", return_value=mock_client):
            result = await provider.generate_text(
                api_key="sk-ant-test",
                base_url=None,
                model="claude-sonnet-4-6",
                messages=[
                    {"role": "system", "content": "Be helpful."},
                    {"role": "user", "content": "Hi"},
                ],
                temperature=0.7,
                max_tokens=100,
            )

        assert result == "Claude says hello."
        # Verify system was passed as a separate kwarg
        call_kwargs = mock_client.messages.create.call_args.kwargs
        assert call_kwargs["system"] == "Be helpful."
        assert len(call_kwargs["messages"]) == 1
        assert call_kwargs["messages"][0]["role"] == "user"

    @pytest.mark.asyncio
    async def test_raises_on_empty_content(self):
        provider = AnthropicProvider()
        mock_response = MagicMock()
        mock_response.content = []

        mock_client = AsyncMock()
        mock_client.messages.create = AsyncMock(return_value=mock_response)

        with patch.object(provider, "_get_client", return_value=mock_client):
            with pytest.raises(RuntimeError, match="empty"):
                await provider.generate_text(
                    api_key="sk-ant-test",
                    base_url=None,
                    model="claude-sonnet-4-6",
                    messages=[{"role": "user", "content": "Hi"}],
                    temperature=0.7,
                    max_tokens=100,
                )


# ---------------------------------------------------------------------------
# AnthropicProvider -- generate_stream (mocked)
# ---------------------------------------------------------------------------


class _FakeStreamContext:
    """Minimal async context manager that mimics Anthropic's stream()."""

    def __init__(self, text_stream):
        self.text_stream = text_stream

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return False


class TestAnthropicProviderGenerateStream:
    """Test generate_stream with mocked SDK calls."""

    @pytest.mark.asyncio
    async def test_yields_text_chunks(self):
        provider = AnthropicProvider()

        async def fake_text_stream():
            yield "Hello"
            yield " from Claude"

        mock_client = AsyncMock()
        mock_client.messages.stream = MagicMock(
            return_value=_FakeStreamContext(fake_text_stream()),
        )

        with patch.object(provider, "_get_client", return_value=mock_client):
            chunks = []
            async for text in provider.generate_stream(
                api_key="sk-ant-test",
                base_url=None,
                model="claude-sonnet-4-6",
                messages=[
                    {"role": "system", "content": "Be helpful."},
                    {"role": "user", "content": "Hi"},
                ],
                temperature=0.7,
                max_tokens=100,
            ):
                chunks.append(text)

        assert chunks == ["Hello", " from Claude"]

        # Verify system was passed correctly
        call_kwargs = mock_client.messages.stream.call_args.kwargs
        assert call_kwargs["system"] == "Be helpful."
        assert len(call_kwargs["messages"]) == 1

    @pytest.mark.asyncio
    async def test_no_system_message(self):
        provider = AnthropicProvider()

        async def fake_text_stream():
            yield "Hi"

        mock_client = AsyncMock()
        mock_client.messages.stream = MagicMock(
            return_value=_FakeStreamContext(fake_text_stream()),
        )

        with patch.object(provider, "_get_client", return_value=mock_client):
            chunks = []
            async for text in provider.generate_stream(
                api_key="sk-ant-test",
                base_url=None,
                model="claude-sonnet-4-6",
                messages=[{"role": "user", "content": "Hi"}],
                temperature=0.7,
                max_tokens=100,
            ):
                chunks.append(text)

        assert chunks == ["Hi"]
        call_kwargs = mock_client.messages.stream.call_args.kwargs
        assert "system" not in call_kwargs
