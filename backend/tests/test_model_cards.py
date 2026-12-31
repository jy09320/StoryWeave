"""Tests for model_cards module."""

from __future__ import annotations

import pytest

from app.services.model_cards import (
    MODEL_CARDS,
    PROVIDER_PRESETS,
    clamp_temperature,
    get_context_window,
    get_max_output,
    get_provider_preset,
    guess_service_from_base_url,
    list_all_services,
    list_models_for_service,
    lookup_model,
    validate_model_provider_match,
)


class TestLookupModel:
    """Test model card lookup."""

    def test_exact_match(self):
        card = lookup_model("gpt-4o")
        assert card is not None
        assert card.id == "gpt-4o"
        assert card.provider == "openai"

    def test_case_insensitive(self):
        card = lookup_model("GPT-4O")
        assert card is not None
        assert card.id == "gpt-4o"

    def test_deepseek_model(self):
        card = lookup_model("deepseek-r1")
        assert card is not None
        assert card.provider == "deepseek"
        assert "reasoning" in card.capabilities

    def test_anthropic_model(self):
        card = lookup_model("claude-sonnet-4-6")
        assert card is not None
        assert card.provider == "anthropic"

    def test_unknown_model(self):
        card = lookup_model("nonexistent-model-xyz")
        assert card is None

    def test_empty_model(self):
        assert lookup_model("") is None
        assert lookup_model(None) is None  # type: ignore

    def test_provider_scoped_lookup(self):
        card = lookup_model("deepseek-chat", service="deepseek")
        assert card is not None
        assert card.provider == "deepseek"


class TestClampTemperature:
    """Test temperature clamping."""

    def test_no_clamp_needed(self):
        temp, clamped = clamp_temperature("openai", "gpt-4o", 0.7)
        assert temp == 0.7
        assert clamped is False

    def test_provider_range_clamp(self):
        # Anthropic max is 1.0
        temp, clamped = clamp_temperature("anthropic", "claude-sonnet-4-6", 1.5)
        assert temp == 1.0
        assert clamped is True

    def test_model_hard_constraint(self):
        # kimi-k2.5 has temperature=1.0 as hard constraint
        temp, clamped = clamp_temperature("moonshot", "kimi-k2.5", 0.7)
        assert temp == 1.0
        assert clamped is True

    def test_model_hard_constraint_same_value(self):
        # If already at the hard constraint value, no clamp
        temp, clamped = clamp_temperature("moonshot", "kimi-k2.5", 1.0)
        assert temp == 1.0
        assert clamped is False

    def test_default_range(self):
        # Unknown provider, clamp to [0, 2]
        temp, clamped = clamp_temperature(None, None, 3.0)
        assert temp == 2.0
        assert clamped is True

    def test_deepseek_range(self):
        # DeepSeek allows [0, 2]
        temp, clamped = clamp_temperature("deepseek", "deepseek-chat", 1.5)
        assert temp == 1.5
        assert clamped is False


class TestGetMaxOutput:
    """Test max output token lookup."""

    def test_known_model(self):
        assert get_max_output("gpt-4o") == 16384

    def test_deepseek_r1(self):
        assert get_max_output("deepseek-r1") == 16384

    def test_unknown_model(self):
        assert get_max_output("unknown-model") == 8192  # default fallback

    def test_none_model(self):
        assert get_max_output(None) == 8192


class TestGetContextWindow:
    """Test context window lookup."""

    def test_known_model(self):
        assert get_context_window("gpt-4o") == 128_000

    def test_claude(self):
        assert get_context_window("claude-sonnet-4-6") == 200_000

    def test_unknown_model(self):
        assert get_context_window("unknown-model") == 128_000


class TestProviderPresets:
    """Test provider preset functions."""

    def test_get_provider_preset(self):
        preset = get_provider_preset("deepseek")
        assert preset is not None
        assert preset.label == "DeepSeek"
        assert preset.base_url == "https://api.deepseek.com/v1"

    def test_list_all_services(self):
        services = list_all_services()
        assert len(services) >= 23, f"Expected >= 23 presets, got {len(services)}"
        ids = [s.id for s in services]
        assert "openai" in ids
        assert "deepseek" in ids
        assert "anthropic" in ids
        assert "google" in ids
        assert "xai" in ids

    def test_list_models_for_service(self):
        models = list_models_for_service("deepseek")
        assert len(models) >= 2
        ids = [m.id for m in models]
        assert "deepseek-chat" in ids

    def test_guess_service_from_url(self):
        assert guess_service_from_base_url("https://api.deepseek.com/v1") == "deepseek"
        assert guess_service_from_base_url("https://api.moonshot.cn/v1") == "moonshot"
        assert guess_service_from_base_url("https://open.bigmodel.cn/api/paas/v4") == "zhipu"
        assert guess_service_from_base_url("http://localhost:11434/v1") == "ollama"
        assert guess_service_from_base_url(None) is None


class TestModelCardFields:
    """Test model card field values."""

    def test_temperature_hard_constraint(self):
        """Some models have server-side temperature constraints."""
        card = lookup_model("kimi-k2.5")
        assert card is not None
        assert card.temperature == 1.0

    def test_reasoning_capability(self):
        """Reasoning models should have the capability flag."""
        card = lookup_model("deepseek-r1")
        assert card is not None
        assert "reasoning" in card.capabilities

    def test_all_cards_have_required_fields(self):
        """Every registered card should have valid fields."""
        for cid, card in MODEL_CARDS.items():
            assert card.id, f"Card {cid} missing id"
            assert card.max_output > 0, f"Card {cid} invalid max_output"
            assert card.context_window > 0, f"Card {cid} invalid context_window"
            assert len(card.temperature_range) == 2, f"Card {cid} invalid temperature_range"
            assert card.status in ("active", "deprecated", "disabled"), f"Card {cid} invalid status"


class TestValidateModelProviderMatch:
    """Test model-provider validation."""

    def test_matching_provider(self):
        """Known model with correct provider passes."""
        is_valid, msg = validate_model_provider_match("gpt-4o", "openai")
        assert is_valid is True
        assert msg == ""

    def test_mismatched_provider(self):
        """Known model with wrong provider returns warning."""
        is_valid, msg = validate_model_provider_match("gpt-4o", "deepseek")
        assert is_valid is False
        assert "openai" in msg

    def test_anthropic_model_wrong_provider(self):
        is_valid, msg = validate_model_provider_match("claude-sonnet-4-6", "openai")
        assert is_valid is False
        assert "anthropic" in msg

    def test_unknown_model_allowed(self):
        """Unknown model IDs (custom models) are allowed."""
        is_valid, msg = validate_model_provider_match("my-custom-model", "openai")
        assert is_valid is True
        assert msg == ""

    def test_empty_model_id(self):
        """Empty model_id is allowed (no validation)."""
        is_valid, msg = validate_model_provider_match("", "openai")
        assert is_valid is True

    def test_empty_provider(self):
        """Empty provider is allowed (no validation)."""
        is_valid, msg = validate_model_provider_match("gpt-4o", "")
        assert is_valid is True

    def test_none_params(self):
        """None params are allowed."""
        is_valid, msg = validate_model_provider_match(None, None)  # type: ignore
        assert is_valid is True

    def test_deepseek_model_with_deepseek_provider(self):
        is_valid, msg = validate_model_provider_match("deepseek-chat", "deepseek")
        assert is_valid is True

    def test_deepseek_model_with_openai_provider(self):
        is_valid, msg = validate_model_provider_match("deepseek-chat", "openai")
        assert is_valid is False
        assert "deepseek" in msg

    def test_gemini_model_with_google_provider(self):
        is_valid, msg = validate_model_provider_match("gemini-2.5-pro", "google")
        assert is_valid is True
