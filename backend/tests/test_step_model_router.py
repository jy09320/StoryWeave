"""Tests for step_model_router module."""

from __future__ import annotations

import pytest

from app.services.step_model_router import (
    DEFAULT_STEP_CONFIGS,
    ROUTING_PROFILES,
    StepModelRouter,
    get_routing_profiles,
)


class TestStepModelRouter:
    """Test per-step model routing."""

    def test_default_routing(self):
        """Without overrides, all steps use the default model."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
        )
        assert router.get_effective_model_id("planner") == "gpt-4o"
        assert router.get_effective_model_id("writer") == "gpt-4o"
        assert router.get_effective_model_id("checker") == "gpt-4o"

    def test_step_override(self):
        """Step overrides should take precedence over defaults."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            step_overrides={
                "planner": {"model_id": "deepseek-chat"},
                "writer": {"model_id": "deepseek-r1"},
            },
        )
        assert router.get_effective_model_id("planner") == "deepseek-chat"
        assert router.get_effective_model_id("writer") == "deepseek-r1"
        assert router.get_effective_model_id("checker") == "gpt-4o"  # default

    def test_profile_routing(self):
        """Profile should set step overrides."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            profile="cost_optimized",
        )
        assert router.get_effective_model_id("planner") == "deepseek-chat"
        assert router.get_effective_model_id("writer") == "deepseek-r1"
        assert router.get_effective_model_id("checker") == "deepseek-chat"

    def test_profile_with_overrides(self):
        """Overrides should take precedence over profile."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            profile="cost_optimized",
            step_overrides={"writer": {"model_id": "claude-sonnet-4-6"}},
        )
        assert router.get_effective_model_id("writer") == "claude-sonnet-4-6"
        assert router.get_effective_model_id("planner") == "deepseek-chat"  # from profile

    def test_temperature_defaults(self):
        """Each step should have sensible temperature defaults."""
        router = StepModelRouter(default_provider="openai", default_model_id="gpt-4o")
        assert router.get_effective_temperature("planner") == 0.2
        assert router.get_effective_temperature("writer") == 0.8
        assert router.get_effective_temperature("checker") == 0.1
        assert router.get_effective_temperature("reviser") == 0.3

    def test_temperature_override(self):
        """Temperature override should take precedence."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            step_overrides={"writer": {"temperature": 1.2}},
        )
        assert router.get_effective_temperature("writer") == 1.2

    def test_max_tokens_override(self):
        """Max tokens override should work."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            default_max_tokens=2000,
            step_overrides={"writer": {"max_tokens": 4000}},
        )
        assert router.get_effective_max_tokens("writer") == 4000
        assert router.get_effective_max_tokens("checker") == 2000

    def test_serialize_deserialize(self):
        """Router should survive serialize/deserialize cycle."""
        original = StepModelRouter(
            default_provider="deepseek",
            default_model_id="deepseek-r1",
            default_temperature=0.7,
            default_max_tokens=3000,
            step_overrides={"planner": {"model_id": "deepseek-chat"}},
        )
        data = original.to_dict()
        restored = StepModelRouter.from_dict(data)
        assert restored.default_provider == "deepseek"
        assert restored.get_effective_model_id("planner") == "deepseek-chat"
        assert restored.get_effective_model_id("writer") == "deepseek-r1"


class TestRoutingProfiles:
    """Test routing profile definitions."""

    def test_all_profiles_exist(self):
        profiles = get_routing_profiles()
        ids = [p["id"] for p in profiles]
        assert "balanced" in ids
        assert "cost_optimized" in ids
        assert "quality_first" in ids
        assert "speed_first" in ids

    def test_balanced_has_no_overrides(self):
        profiles = get_routing_profiles()
        balanced = next(p for p in profiles if p["id"] == "balanced")
        assert balanced["steps"] == {}

    def test_cost_optimized_has_overrides(self):
        profiles = get_routing_profiles()
        cost = next(p for p in profiles if p["id"] == "cost_optimized")
        assert "planner" in cost["steps"]
        assert "writer" in cost["steps"]
