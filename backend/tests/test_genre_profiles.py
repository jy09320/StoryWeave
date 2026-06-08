"""Tests for genre_profiles module."""

import pytest
from app.services.genre_profiles.base import (
    GenreProfile,
    HardRules,
    FatigueWords,
    StyleConstraints,
    load_profile,
    load_all_profiles,
)


class TestLoadProfile:
    """Tests for load_profile()."""

    def test_load_xuanhuan(self):
        profile = load_profile("xuanhuan")
        assert profile is not None
        assert profile.id == "xuanhuan"
        assert profile.name == "玄幻"

    def test_load_nonexistent_returns_none(self):
        profile = load_profile("nonexistent_genre_xyz")
        assert profile is None


class TestLoadAllProfiles:
    """Tests for load_all_profiles()."""

    def test_includes_xuanhuan(self):
        profiles = load_all_profiles()
        assert "xuanhuan" in profiles
        assert profiles["xuanhuan"].name == "玄幻"

    def test_returns_dict_of_genre_profile(self):
        profiles = load_all_profiles()
        for profile in profiles.values():
            assert isinstance(profile, GenreProfile)


class TestXuanhuanProfile:
    """Tests for xuanhuan profile field population."""

    @pytest.fixture()
    def profile(self) -> GenreProfile:
        p = load_profile("xuanhuan")
        assert p is not None
        return p

    def test_hard_rules_banned_expressions(self, profile: GenreProfile):
        assert "突然变得仁慈" in profile.hard_rules.banned_expressions
        assert "主角光环" in profile.hard_rules.banned_expressions
        assert len(profile.hard_rules.banned_expressions) == 5

    def test_hard_rules_pacing(self, profile: GenreProfile):
        assert profile.hard_rules.pacing["max_chapters_without_payoff"] == 3
        assert profile.hard_rules.pacing["cliffhanger_frequency"] == "every_chapter"

    def test_hard_rules_numerical_system(self, profile: GenreProfile):
        ns = profile.hard_rules.numerical_system
        assert "resource_decay_formula" in ns
        assert isinstance(ns["power_ceiling_rules"], list)
        assert len(ns["power_ceiling_rules"]) == 3

    def test_audit_dimensions_weights(self, profile: GenreProfile):
        dims = profile.audit_dimensions
        assert dims["power_consistency"]["weight"] == 1.5
        assert dims["resource_logic"]["weight"] == 1.3
        assert dims["world_rule_compliance"]["weight"] == 1.4
        assert dims["timeline"]["weight"] == 1.0
        assert dims["character"]["weight"] == 1.2

    def test_audit_dimensions_descriptions(self, profile: GenreProfile):
        assert profile.audit_dimensions["power_consistency"]["description"] == "战力体系一致性"

    def test_fatigue_words_high_frequency(self, profile: GenreProfile):
        fw = profile.fatigue_words
        assert "竟然" in fw.high_frequency
        assert "嘴角微扬" in fw.high_frequency
        assert len(fw.high_frequency) == 8

    def test_fatigue_words_banned_openings(self, profile: GenreProfile):
        assert profile.fatigue_words.banned_openings == ["话说", "却说", "且说"]

    def test_fatigue_words_banned_patterns(self, profile: GenreProfile):
        assert len(profile.fatigue_words.banned_patterns) == 2

    def test_style_constraints_dialogue_ratio(self, profile: GenreProfile):
        dr = profile.style_constraints.dialogue_ratio
        assert dr["min"] == 0.25
        assert dr["max"] == 0.45

    def test_style_constraints_avg_sentence_length(self, profile: GenreProfile):
        sl = profile.style_constraints.avg_sentence_length
        assert sl["target"] == 25
        assert sl["tolerance"] == 8

    def test_style_constraints_paragraph_length(self, profile: GenreProfile):
        pl = profile.style_constraints.paragraph_length
        assert pl["min"] == 2
        assert pl["max"] == 8


class TestFromJson:
    """Tests for GenreProfile.from_json() with minimal data."""

    def test_minimal_json(self):
        data = {"id": "test", "name": "Test"}
        profile = GenreProfile.from_json(data)
        assert profile.id == "test"
        assert profile.name == "Test"
        assert isinstance(profile.hard_rules, HardRules)
        assert isinstance(profile.fatigue_words, FatigueWords)
        assert isinstance(profile.style_constraints, StyleConstraints)
        assert profile.hard_rules.banned_expressions == []
        assert profile.audit_dimensions == {}
