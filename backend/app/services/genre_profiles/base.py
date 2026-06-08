from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_PROFILES_DIR = Path(__file__).parent


@dataclass
class HardRules:
    banned_expressions: list[str] = field(default_factory=list)
    pacing: dict[str, Any] = field(default_factory=dict)
    numerical_system: dict[str, Any] = field(default_factory=dict)
    custom_rules: list[str] = field(default_factory=list)


@dataclass
class FatigueWords:
    high_frequency: list[str] = field(default_factory=list)
    banned_openings: list[str] = field(default_factory=list)
    banned_patterns: list[str] = field(default_factory=list)


@dataclass
class StyleConstraints:
    dialogue_ratio: dict[str, float] = field(default_factory=dict)
    avg_sentence_length: dict[str, float] = field(default_factory=dict)
    paragraph_length: dict[str, int] = field(default_factory=dict)


@dataclass
class GenreProfile:
    id: str
    name: str
    hard_rules: HardRules = field(default_factory=HardRules)
    audit_dimensions: dict[str, dict[str, Any]] = field(default_factory=dict)
    fatigue_words: FatigueWords = field(default_factory=FatigueWords)
    style_constraints: StyleConstraints = field(default_factory=StyleConstraints)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> GenreProfile:
        return cls(
            id=data["id"],
            name=data["name"],
            hard_rules=HardRules(**data.get("hard_rules", {})),
            audit_dimensions=data.get("audit_dimensions", {}),
            fatigue_words=FatigueWords(**data.get("fatigue_words", {})),
            style_constraints=StyleConstraints(**data.get("style_constraints", {})),
        )


def load_profile(genre_id: str) -> GenreProfile | None:
    path = _PROFILES_DIR / f"{genre_id}.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return GenreProfile.from_json(json.load(f))


def load_all_profiles() -> dict[str, GenreProfile]:
    profiles: dict[str, GenreProfile] = {}
    for path in _PROFILES_DIR.glob("*.json"):
        with open(path, encoding="utf-8") as f:
            profile = GenreProfile.from_json(json.load(f))
            profiles[profile.id] = profile
    return profiles
