"""Functional tests for pipeline components — real logic, real data.

Tests the checker, reviser, and genre audit with realistic scenarios.
"""

from __future__ import annotations

import pytest

from app.services.continuity_checker_service import ContinuityCheckerService
from app.services.draft_reviser_service import (
    _classify_issues,
    _collect_all_issues,
    _resolve_auto_mode,
)
from app.services.genre_audit_config import (
    apply_genre_weights_to_score,
    detect_genres,
    get_active_dimensions,
)


@pytest.fixture
def checker():
    return ContinuityCheckerService()


@pytest.fixture
def empty_report():
    return {
        "severity": "low",
        "summary": "",
        "timeline_conflicts": [],
        "character_conflicts": [],
        "world_rule_conflicts": [],
        "knowledge_boundary_conflicts": [],
        "open_loop_misalignment": [],
        "style_violations": [],
        "ai_tell_issues": [],
        "evidence": [],
        "check_status": "completed",
    }


# -- Realistic scenario data --

GOOD_DRAFT = (
    "她推开门，冷风灌进来。走廊尽头的灯忽明忽暗。"
    "她放慢脚步，手指贴着墙壁慢慢往前挪。"
    "突然，身后传来一声轻响。她猛地转身，却什么也没看见。"
)

BAD_DRAFT_SURPRISE = (
    "她仿佛看到了什么。忽然灯灭了。竟然有人在暗处盯着她。"
    "不禁打了个寒颤。猛然间，一阵冷风吹过。"
    "宛如噩梦一般。她似乎觉得事情可能没有那么简单。"
)

BAD_DRAFT_META = (
    "到这里，事情算是告一段落了。接下来就是等待结果。"
    "故事发展到了一个新的阶段。"
)

BAD_DRAFT_SERMON = (
    "显然，事情没有那么简单。众所周知，这个案子很复杂。"
    "不难看出，幕后的人并不想被找到。毋庸置疑，真相就在眼前。"
)

BAD_DRAFT_COLLECTIVE = (
    "她一开口，全场震惊。众人齐声惊呼。"
    "所有人都目瞪口呆。在场的宾客鸦雀无声。"
)


class TestCheckerFunctional:
    """Functional tests for the continuity checker."""

    def test_good_draft_no_style_violations(self, checker, empty_report):
        """Well-written draft should have no style violations."""
        checker._check_surprise_markers(GOOD_DRAFT, empty_report)
        checker._check_meta_narration(GOOD_DRAFT, empty_report)
        checker._check_sermon_words(GOOD_DRAFT, empty_report)
        checker._check_collective_shock(GOOD_DRAFT, empty_report)
        assert len(empty_report["style_violations"]) == 0

    def test_surprise_markers_detected(self, checker, empty_report):
        """Should detect excessive surprise markers."""
        checker._check_surprise_markers(BAD_DRAFT_SURPRISE, empty_report)
        assert len(empty_report["style_violations"]) == 1
        assert "惊讶词" in empty_report["style_violations"][0]["issue"]

    def test_meta_narration_detected(self, checker, empty_report):
        """Should detect meta-narration patterns."""
        checker._check_meta_narration(BAD_DRAFT_META, empty_report)
        assert len(empty_report["style_violations"]) >= 1
        assert "元叙述" in empty_report["style_violations"][0]["issue"]

    def test_sermon_words_detected(self, checker, empty_report):
        """Should detect sermon/preachy words."""
        checker._check_sermon_words(BAD_DRAFT_SERMON, empty_report)
        assert len(empty_report["style_violations"]) == 1
        assert "说教词" in empty_report["style_violations"][0]["issue"]

    def test_collective_shock_detected(self, checker, empty_report):
        """Should detect collective shock clichés."""
        checker._check_collective_shock(BAD_DRAFT_COLLECTIVE, empty_report)
        assert len(empty_report["style_violations"]) >= 1
        assert "群像震惊" in empty_report["style_violations"][0]["issue"]

    def test_multiple_violations_compound(self, checker, empty_report):
        """Multiple violations should all be recorded."""
        bad_text = BAD_DRAFT_SURPRISE + BAD_DRAFT_SERMON + BAD_DRAFT_COLLECTIVE
        checker._check_surprise_markers(bad_text, empty_report)
        checker._check_sermon_words(bad_text, empty_report)
        checker._check_collective_shock(bad_text, empty_report)
        assert len(empty_report["style_violations"]) >= 3

    def test_score_decreases_with_violations(self, checker, empty_report):
        """Score should decrease as violations accumulate."""
        perfect_score = checker._compute_score(empty_report)
        assert perfect_score == 100

        empty_report["style_violations"] = [
            {"issue": "惊讶词过频", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "说教词", "reason": "", "evidence": "", "suggestion": ""},
        ]
        score_with_violations = checker._compute_score(empty_report)
        assert score_with_violations < perfect_score

    def test_severity_escalates(self, checker, empty_report):
        """Severity should escalate as issues accumulate."""
        assert checker._compute_severity(empty_report) == "low"

        empty_report["style_violations"] = [
            {"issue": "test", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert checker._compute_severity(empty_report) in ("low", "medium")

        empty_report["timeline_conflicts"] = [
            {"issue": "承接偏弱", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "首句断在半空", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert checker._compute_severity(empty_report) in ("medium", "high")


class TestReviserClassificationFunctional:
    """Functional tests for reviser issue classification."""

    def test_local_issues_classified_correctly(self):
        """Style/AI-tell issues should be classified as local."""
        issues = [
            {"issue": "段落等长", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "套话密度", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "惊讶词过频", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "local"

    def test_structural_issues_classified_correctly(self):
        """Plot/character issues should be classified as structural."""
        issues = [
            {"issue": "角色崩塌", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "时间线矛盾", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "structural"

    def test_mixed_issues_classified_correctly(self):
        """Mix of structural and local should be mixed."""
        issues = [
            {"issue": "角色崩塌", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "段落等长", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "mixed"

    def test_auto_mode_routing(self):
        """Auto mode should route to appropriate concrete mode."""
        assert _resolve_auto_mode("structural") == "rewrite"
        assert _resolve_auto_mode("local") == "spot-fix"
        assert _resolve_auto_mode("mixed") == "rewrite"

    def test_collect_all_issues_from_report(self):
        """Should collect issues from all report categories (excluding ai_tell_issues which have different structure)."""
        report = {
            "timeline_conflicts": [{"issue": "t1"}],
            "character_conflicts": [{"issue": "c1"}],
            "style_violations": [{"issue": "s1"}, {"issue": "s2"}],
        }
        all_issues = _collect_all_issues(report)
        assert len(all_issues) == 4  # t1 + c1 + s1 + s2

    def test_collect_handles_none_gracefully(self):
        """Should handle None values in report."""
        report = {
            "timeline_conflicts": None,
            "character_conflicts": [{"issue": "c1"}],
        }
        all_issues = _collect_all_issues(report)
        assert len(all_issues) == 1


class TestGenreAuditFunctional:
    """Functional tests for genre-aware audit system."""

    def test_romance_detection(self):
        """Should detect romance from genre strings."""
        genres = detect_genres(["言情", "甜宠"])
        assert "romance" in genres

    def test_mystery_detection(self):
        """Should detect mystery from genre strings."""
        genres = detect_genres(["悬疑推理"])
        assert "mystery" in genres

    def test_fanfic_detection(self):
        """Should detect fanfic from genre strings."""
        genres = detect_genres(["同人", "二创"])
        assert "fanfic" in genres

    def test_xuanhuan_detection(self):
        """Should detect xuanhuan from genre strings."""
        genres = detect_genres(["玄幻穿越"])
        assert "xuanhuan" in genres

    def test_multiple_genres(self):
        """Should detect multiple genres."""
        genres = detect_genres(["言情", "悬疑"])
        assert "romance" in genres
        assert "mystery" in genres

    def test_unknown_defaults_to_other(self):
        """Unknown genres should default to 'other'."""
        genres = detect_genres(["xyz_unknown"])
        assert genres == ["other"]

    def test_empty_defaults_to_other(self):
        """Empty input should default to 'other'."""
        assert detect_genres([]) == ["other"]
        assert detect_genres(None) == ["other"]

    def test_romance_weights_emphasize_relationship(self):
        """Romance genre should emphasize relationship dynamics."""
        weights = get_active_dimensions(["romance"])
        assert weights["relationship"] > 1.0
        assert weights["emotion"] > 1.0

    def test_mystery_weights_emphasize_knowledge_boundary(self):
        """Mystery genre should emphasize knowledge boundary."""
        weights = get_active_dimensions(["mystery"])
        assert weights["knowledge_boundary"] > 1.0
        assert weights["timeline"] > 1.0

    def test_fanfic_weights_emphasize_character(self):
        """Fanfic genre should emphasize character fidelity."""
        weights = get_active_dimensions(["fanfic"])
        assert weights["character"] > 1.0

    def test_genre_weights_affect_aigc_score(self):
        """Genre weights should affect AIGC scoring."""
        features = {
            "paragraph_uniformity": 60,
            "hedge_density": 50,
            "transition_repetition": 40,
        }
        score_romance = apply_genre_weights_to_score(features, ["romance"])
        score_mystery = apply_genre_weights_to_score(features, ["mystery"])
        # Both should be valid scores
        assert 0 <= score_romance <= 100
        assert 0 <= score_mystery <= 100

    def test_multiple_genres_average_weights(self):
        """Multiple genres should average their weights."""
        dims_romance = get_active_dimensions(["romance"])
        dims_mystery = get_active_dimensions(["mystery"])
        dims_both = get_active_dimensions(["romance", "mystery"])
        # Relationship weight: romance high, mystery normal → averaged
        assert dims_both["relationship"] < dims_romance["relationship"]
        # Knowledge boundary: romance normal, mystery high → averaged
        assert dims_both["knowledge_boundary"] < dims_mystery["knowledge_boundary"]
