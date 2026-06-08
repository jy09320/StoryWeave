"""Tests for step_model_router module."""

from __future__ import annotations
from unittest.mock import AsyncMock, MagicMock, patch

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


def _can_import_pipeline_services() -> bool:
    """Check if pipeline services can be imported (requires Python >= 3.10 for `str | None` syntax)."""
    try:
        import app.services.continuation_planner_service  # noqa: F401
        return True
    except (ImportError, TypeError):
        return False


_needs_pipeline = pytest.mark.skipif(
    not _can_import_pipeline_services(),
    reason="Pipeline services require Python >= 3.10 (str | None syntax in config.py)",
)


class TestPipelineRouterWiring:
    """Test that the router is properly wired into pipeline services.

    Note: Integration tests that import pipeline services are skipped on Python < 3.10
    due to a pre-existing `str | None` syntax issue in app.core.config.
    """

    @pytest.mark.asyncio
    @_needs_pipeline
    async def test_planner_uses_router(self):
        """Planner should resolve model config from router."""
        from app.services.continuation_planner_service import ContinuationPlannerService

        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            step_overrides={"planner": {"model_id": "deepseek-chat", "temperature": 0.1, "max_tokens": 500}},
        )
        request = {
            "model_provider": "openai",
            "model_id": "gpt-4o",
            "router": router,
            "user_instruction": "test",
            "user_text": "test",
        }
        loaded_context = {
            "project": MagicMock(title="Test"),
            "chapter": None,
            "previous_chapter": None,
            "recent_memories": [],
            "story_memory": None,
        }

        service = ContinuationPlannerService()
        default_plan = service.build_default_plan(request=request, loaded_context=loaded_context)

        mock_db = AsyncMock()
        with patch("app.services.continuation_planner_service.ai_service") as mock_ai:
            mock_ai.generate_plain_text = AsyncMock(return_value='{"scene_continuation_point": "test"}')
            await service.plan(mock_db, request=request, loaded_context=loaded_context)

            # Verify the router-resolved config was passed to ai_service
            call_kwargs = mock_ai.generate_plain_text.call_args
            assert call_kwargs.kwargs.get("model_id") == "deepseek-chat"
            assert call_kwargs.kwargs.get("temperature") == 0.1
            assert call_kwargs.kwargs.get("max_tokens") == 500

    @pytest.mark.asyncio
    @_needs_pipeline
    async def test_planner_without_router_uses_defaults(self):
        """Planner should use request defaults when no router is provided."""
        pytest.importorskip("app.services.continuation_planner_service")
        from app.services.continuation_planner_service import ContinuationPlannerService

        request = {
            "model_provider": "openai",
            "model_id": "gpt-4o",
            "user_instruction": "test",
            "user_text": "test",
        }
        loaded_context = {
            "project": MagicMock(title="Test"),
            "chapter": None,
            "previous_chapter": None,
            "recent_memories": [],
            "story_memory": None,
        }

        service = ContinuationPlannerService()

        mock_db = AsyncMock()
        with patch("app.services.continuation_planner_service.ai_service") as mock_ai:
            mock_ai.generate_plain_text = AsyncMock(return_value='{"scene_continuation_point": "test"}')
            await service.plan(mock_db, request=request, loaded_context=loaded_context)

            call_kwargs = mock_ai.generate_plain_text.call_args
            assert call_kwargs.kwargs.get("model_id") == "gpt-4o"
            assert call_kwargs.kwargs.get("temperature") == 0.2
            assert call_kwargs.kwargs.get("max_tokens") == 900

    @pytest.mark.asyncio
    @_needs_pipeline
    async def test_checker_uses_router(self):
        """Checker should resolve model config from router."""
        from app.services.continuity_checker_service import ContinuityCheckerService

        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            step_overrides={"checker": {"model_id": "deepseek-chat", "temperature": 0.05, "max_tokens": 400}},
        )
        request = {
            "model_provider": "openai",
            "model_id": "gpt-4o",
            "router": router,
            "user_instruction": "test",
        }
        plan = {"scene_continuation_point": "test", "writing_goal": "test", "relevant_open_loops": [], "timeline_constraints": [], "must_avoid": []}
        context_bundle = {"current_chapter_tail": "tail", "preferred_continuation_anchor": "anchor"}
        draft_content = "test draft content"

        service = ContinuityCheckerService()
        mock_db = AsyncMock()
        with patch("app.services.continuity_checker_service.ai_service") as mock_ai:
            mock_ai.generate_plain_text = AsyncMock(return_value='{"severity": "low", "summary": "ok"}')
            await service.check(mock_db, request=request, plan=plan, context_bundle=context_bundle, draft_content=draft_content)

            call_kwargs = mock_ai.generate_plain_text.call_args
            assert call_kwargs.kwargs.get("model_id") == "deepseek-chat"
            assert call_kwargs.kwargs.get("temperature") == 0.05
            assert call_kwargs.kwargs.get("max_tokens") == 400

    @pytest.mark.asyncio
    @_needs_pipeline
    async def test_checker_without_router_uses_defaults(self):
        """Checker should use defaults when no router is provided."""
        from app.services.continuity_checker_service import ContinuityCheckerService

        request = {
            "model_provider": "openai",
            "model_id": "gpt-4o",
            "user_instruction": "test",
        }
        plan = {"scene_continuation_point": "test", "writing_goal": "test", "relevant_open_loops": [], "timeline_constraints": [], "must_avoid": []}
        context_bundle = {"current_chapter_tail": "tail", "preferred_continuation_anchor": "anchor"}
        draft_content = "test draft content"

        service = ContinuityCheckerService()
        mock_db = AsyncMock()
        with patch("app.services.continuity_checker_service.ai_service") as mock_ai:
            mock_ai.generate_plain_text = AsyncMock(return_value='{"severity": "low", "summary": "ok"}')
            await service.check(mock_db, request=request, plan=plan, context_bundle=context_bundle, draft_content=draft_content)

            call_kwargs = mock_ai.generate_plain_text.call_args
            assert call_kwargs.kwargs.get("model_id") == "gpt-4o"
            assert call_kwargs.kwargs.get("temperature") == 0.1
            assert call_kwargs.kwargs.get("max_tokens") == 600

    @pytest.mark.asyncio
    @_needs_pipeline
    async def test_reviser_uses_router(self):
        """Reviser should resolve model config from router."""
        from app.services.draft_reviser_service import DraftReviserService

        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            step_overrides={"reviser": {"model_id": "deepseek-r1", "temperature": 0.5, "max_tokens": 8000}},
        )
        request = {
            "model_provider": "openai",
            "model_id": "gpt-4o",
            "router": router,
        }
        continuity_report = {
            "timeline_conflicts": [{"issue": "test issue", "reason": "test reason"}],
            "overall_score": 80,
        }

        service = DraftReviserService()
        mock_db = AsyncMock()
        with patch("app.services.draft_reviser_service.ai_service") as mock_ai:
            mock_ai.generate_plain_text = AsyncMock(return_value="revised content here")
            result = await service.revise(
                mock_db,
                request=request,
                draft_content="original draft",
                continuity_report=continuity_report,
                context_bundle={},
            )

            call_kwargs = mock_ai.generate_plain_text.call_args
            assert call_kwargs.kwargs.get("model_id") == "deepseek-r1"
            assert call_kwargs.kwargs.get("temperature") == 0.5
            assert call_kwargs.kwargs.get("max_tokens") == 8000
            assert result["revision_applied"] is True

    @pytest.mark.asyncio
    @_needs_pipeline
    async def test_reviser_without_router_uses_mode_defaults(self):
        """Reviser should use mode-specific temperature when no router is provided."""
        from app.services.draft_reviser_service import DraftReviserService

        request = {
            "model_provider": "openai",
            "model_id": "gpt-4o",
        }
        continuity_report = {
            "timeline_conflicts": [{"issue": "test issue", "reason": "test reason"}],
            "overall_score": 80,
        }

        service = DraftReviserService()
        mock_db = AsyncMock()
        with patch("app.services.draft_reviser_service.ai_service") as mock_ai:
            mock_ai.generate_plain_text = AsyncMock(return_value="revised content here")
            await service.revise(
                mock_db,
                request=request,
                draft_content="original draft",
                continuity_report=continuity_report,
                context_bundle={},
            )

            call_kwargs = mock_ai.generate_plain_text.call_args
            assert call_kwargs.kwargs.get("model_id") == "gpt-4o"
            # Default for non-anti-detect mode is 0.3
            assert call_kwargs.kwargs.get("temperature") == 0.3

    @_needs_pipeline
    def test_pipeline_run_accepts_routing_params(self):
        """Pipeline run() should accept routing_profile and step_overrides parameters."""
        from app.services.continuation_pipeline_service import ContinuationPipelineService

        service = ContinuationPipelineService()
        import inspect
        sig = inspect.signature(service.run)
        assert "routing_profile" in sig.parameters
        assert "step_overrides" in sig.parameters
        # Verify defaults are None (backward compatible)
        assert sig.parameters["routing_profile"].default is None
        assert sig.parameters["step_overrides"].default is None

    def test_router_profile_cost_optimized_resolves_correctly(self):
        """Cost_optimized profile should resolve different models for different steps."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            profile="cost_optimized",
        )

        planner_config = router.resolve("planner")
        writer_config = router.resolve("writer")
        checker_config = router.resolve("checker")
        reviser_config = router.resolve("reviser")

        # Planner and checker should use cheap model
        assert planner_config.model_id == "deepseek-chat"
        assert checker_config.model_id == "deepseek-chat"
        # Writer and reviser should use strong model
        assert writer_config.model_id == "deepseek-r1"
        assert reviser_config.model_id == "deepseek-r1"
        # All should inherit the default provider
        assert planner_config.provider == "openai"
        assert writer_config.provider == "openai"

    def test_router_step_overrides_merge_with_profile(self):
        """Step overrides should take precedence over profile settings."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            profile="cost_optimized",
            step_overrides={"writer": {"model_id": "claude-sonnet-4-6"}},
        )

        writer_config = router.resolve("writer")
        assert writer_config.model_id == "claude-sonnet-4-6"

        # Planner should still use profile default
        planner_config = router.resolve("planner")
        assert planner_config.model_id == "deepseek-chat"

    def test_router_resolve_returns_step_defaults_when_no_overrides(self):
        """Router resolve() should return step-specific defaults (e.g. temperature)."""
        router = StepModelRouter(
            default_provider="openai",
            default_model_id="gpt-4o",
            default_temperature=0.8,
            default_max_tokens=2000,
        )

        # Each step has its own default temperature
        assert router.resolve("planner").temperature == 0.2
        assert router.resolve("writer").temperature == 0.8
        assert router.resolve("checker").temperature == 0.1
        assert router.resolve("reviser").temperature == 0.3

        # All use default max_tokens
        assert router.resolve("planner").max_tokens == 2000
        assert router.resolve("writer").max_tokens == 2000
