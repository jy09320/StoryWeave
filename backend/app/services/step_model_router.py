"""Per-step model routing — different pipeline steps can use different models.

Ported from InkOS packages/core/src/pipeline/runner.ts (resolveOverride)

Allows routing:
- planner → fast/cheap model (e.g. deepseek-chat)
- writer → strong model (e.g. deepseek-r1, claude-sonnet)
- checker → cheap model (e.g. deepseek-chat)
- reviser → strong model (same as writer or different)

Configuration is per-project, stored in project settings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# Pipeline step names
PIPELINE_STEPS = ("planner", "retriever", "writer", "checker", "reviser", "observer")


@dataclass
class StepModelConfig:
    """Model configuration for a specific pipeline step."""
    provider: str | None = None
    model_id: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None


# Default step configurations (sensible defaults)
DEFAULT_STEP_CONFIGS: dict[str, StepModelConfig] = {
    "planner": StepModelConfig(temperature=0.2),      # Low temp for structured planning
    "retriever": StepModelConfig(),                     # Uses default (no LLM call)
    "writer": StepModelConfig(temperature=0.8),         # Higher temp for creative writing
    "checker": StepModelConfig(temperature=0.1),        # Very low temp for precise checking
    "reviser": StepModelConfig(temperature=0.3),        # Low temp for precise edits
    "observer": StepModelConfig(temperature=0.2),       # Low temp for fact extraction
}

# Preset routing profiles
ROUTING_PROFILES: dict[str, dict[str, dict[str, Any]]] = {
    "balanced": {
        "description": "所有步骤使用同一模型（默认）",
        "steps": {},
    },
    "cost_optimized": {
        "description": "Planner/Checker 用便宜模型，Writer/Reviser 用强模型",
        "steps": {
            "planner": {"model_id": "deepseek-chat"},
            "checker": {"model_id": "deepseek-chat"},
            "writer": {"model_id": "deepseek-r1"},
            "reviser": {"model_id": "deepseek-r1"},
        },
    },
    "quality_first": {
        "description": "所有步骤使用最强模型",
        "steps": {
            "planner": {"model_id": "deepseek-r1"},
            "writer": {"model_id": "deepseek-r1"},
            "checker": {"model_id": "deepseek-r1"},
            "reviser": {"model_id": "deepseek-r1"},
        },
    },
    "speed_first": {
        "description": "所有步骤使用快速模型",
        "steps": {
            "planner": {"model_id": "deepseek-chat"},
            "writer": {"model_id": "deepseek-chat"},
            "checker": {"model_id": "deepseek-chat"},
            "reviser": {"model_id": "deepseek-chat"},
        },
    },
}


class StepModelRouter:
    """Routes pipeline steps to different model configurations."""

    def __init__(
        self,
        default_provider: str | None = None,
        default_model_id: str | None = None,
        default_temperature: float = 0.8,
        default_max_tokens: int = 2000,
        step_overrides: dict[str, dict[str, Any]] | None = None,
        profile: str | None = None,
    ):
        self.default_provider = default_provider
        self.default_model_id = default_model_id
        self.default_temperature = default_temperature
        self.default_max_tokens = default_max_tokens

        # Apply profile first, then overrides on top
        resolved_overrides: dict[str, dict[str, Any]] = {}
        if profile and profile in ROUTING_PROFILES:
            resolved_overrides = dict(ROUTING_PROFILES[profile]["steps"])
        if step_overrides:
            for step, config in step_overrides.items():
                if step not in PIPELINE_STEPS:
                    continue
                config = {k: v for k, v in config.items()
                          if k in StepModelConfig.__dataclass_fields__ and isinstance(v, (str, int, float))}
                if step in resolved_overrides:
                    resolved_overrides[step] = {**resolved_overrides[step], **config}
                else:
                    resolved_overrides[step] = config

        self._overrides = resolved_overrides

    def resolve(self, step: str) -> StepModelConfig:
        """Resolve the model config for a pipeline step."""
        defaults = DEFAULT_STEP_CONFIGS.get(step, StepModelConfig())
        override = self._overrides.get(step, {})

        return StepModelConfig(
            provider=override.get("provider") or self.default_provider,
            model_id=override.get("model_id") or self.default_model_id,
            temperature=override.get("temperature") if override.get("temperature") is not None else defaults.temperature,
            max_tokens=override.get("max_tokens") if override.get("max_tokens") is not None else self.default_max_tokens,
        )

    def get_effective_provider(self, step: str) -> str | None:
        """Get the effective provider for a step."""
        return self.resolve(step).provider or self.default_provider

    def get_effective_model_id(self, step: str) -> str | None:
        """Get the effective model ID for a step."""
        return self.resolve(step).model_id or self.default_model_id

    def get_effective_temperature(self, step: str) -> float:
        """Get the effective temperature for a step."""
        config = self.resolve(step)
        return config.temperature if config.temperature is not None else self.default_temperature

    def get_effective_max_tokens(self, step: str) -> int:
        """Get the effective max_tokens for a step."""
        config = self.resolve(step)
        return config.max_tokens if config.max_tokens is not None else self.default_max_tokens

    def to_dict(self) -> dict[str, Any]:
        """Serialize router config for storage."""
        return {
            "default_provider": self.default_provider,
            "default_model_id": self.default_model_id,
            "default_temperature": self.default_temperature,
            "default_max_tokens": self.default_max_tokens,
            "step_overrides": self._overrides,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StepModelRouter":
        """Deserialize router config from storage."""
        return cls(
            default_provider=data.get("default_provider"),
            default_model_id=data.get("default_model_id"),
            default_temperature=data.get("default_temperature", 0.8),
            default_max_tokens=data.get("default_max_tokens", 2000),
            step_overrides=data.get("step_overrides"),
        )


def get_routing_profiles() -> list[dict[str, Any]]:
    """List all available routing profiles."""
    return [
        {"id": profile_id, "description": profile["description"], "steps": profile["steps"]}
        for profile_id, profile in ROUTING_PROFILES.items()
    ]
