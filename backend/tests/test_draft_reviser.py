"""Tests for draft_reviser_service pure logic functions."""

from __future__ import annotations

import pytest

from app.services.draft_reviser_service import (
    ReviseMode,
    _build_issue_list_text,
    _classify_issues,
    _collect_all_issues,
    _resolve_auto_mode,
)


class TestClassifyIssues:
    """Test issue classification logic."""

    def test_empty_issues(self):
        assert _classify_issues([]) == "local"

    def test_local_issues(self):
        issues = [
            {"issue": "段落等长", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "套话密度", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "local"

    def test_structural_issues(self):
        issues = [
            {"issue": "角色冲突", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "时间线矛盾", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "structural"

    def test_mixed_issues(self):
        issues = [
            {"issue": "角色冲突", "reason": "", "evidence": "", "suggestion": ""},
            {"issue": "段落等长", "reason": "", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "mixed"

    def test_structural_in_description(self):
        """Should detect structural patterns in description field too."""
        issues = [
            {"issue": "", "reason": "角色崩塌了", "evidence": "", "suggestion": ""},
        ]
        assert _classify_issues(issues) == "structural"

    def test_local_patterns(self):
        """Should detect all local patterns."""
        local_issues = [
            "惊讶词过频", "元叙述泄漏", "说教词", "群像震惊",
            "AI痕迹", "疲劳词", "信息边界",
            "承接偏弱", "开头重复", "首句", "尾句",
        ]
        for pattern in local_issues:
            issues = [{"issue": pattern, "reason": "", "evidence": "", "suggestion": ""}]
            result = _classify_issues(issues)
            assert result == "local", f"'{pattern}' should be classified as local, got {result}"


class TestResolveAutoMode:
    """Test auto mode resolution."""

    def test_structural_to_rewrite(self):
        assert _resolve_auto_mode("structural") == "rewrite"

    def test_local_to_spot_fix(self):
        assert _resolve_auto_mode("local") == "spot-fix"

    def test_mixed_to_rewrite(self):
        assert _resolve_auto_mode("mixed") == "rewrite"


class TestCollectAllIssues:
    """Test issue collection from continuity report."""

    def test_empty_report(self):
        assert _collect_all_issues({}) == []

    def test_collects_from_all_keys(self):
        report = {
            "timeline_conflicts": [{"issue": "t1"}],
            "character_conflicts": [{"issue": "c1"}],
            "world_rule_conflicts": [{"issue": "w1"}],
            "knowledge_boundary_conflicts": [{"issue": "k1"}],
            "open_loop_misalignment": [{"issue": "o1"}],
            "style_violations": [{"issue": "s1"}],
        }
        all_issues = _collect_all_issues(report)
        assert len(all_issues) == 6

    def test_skips_non_dict_items(self):
        report = {
            "timeline_conflicts": ["not a dict", {"issue": "valid"}],
        }
        all_issues = _collect_all_issues(report)
        assert len(all_issues) == 1

    def test_skips_none_values(self):
        report = {
            "timeline_conflicts": None,
            "character_conflicts": [{"issue": "c1"}],
        }
        all_issues = _collect_all_issues(report)
        assert len(all_issues) == 1


class TestBuildIssueListText:
    """Test issue list formatting."""

    def test_empty_issues(self):
        assert _build_issue_list_text([]) == ""

    def test_single_issue(self):
        issues = [{"issue": "承接偏弱", "reason": "开头与上一章不连贯", "evidence": "证据文本", "suggestion": "补一个承接"}]
        result = _build_issue_list_text(issues)
        assert "承接偏弱" in result
        assert "开头与上一章不连贯" in result
        assert "证据: 证据文本" in result
        assert "建议: 补一个承接" in result

    def test_multiple_issues(self):
        issues = [
            {"issue": "issue1", "reason": "r1", "evidence": "", "suggestion": ""},
            {"issue": "issue2", "reason": "r2", "evidence": "", "suggestion": ""},
        ]
        result = _build_issue_list_text(issues)
        assert "1. 【issue1】" in result
        assert "2. 【issue2】" in result

    def test_respects_limit(self):
        issues = [{"issue": f"i{n}", "reason": "", "evidence": "", "suggestion": ""} for n in range(20)]
        result = _build_issue_list_text(issues, limit=5)
        # Should only have 5 items
        assert "5. 【i4】" in result
        assert "6. 【i5】" not in result

    def test_missing_fields(self):
        """Should handle missing fields gracefully."""
        issues = [{"issue": "test"}]
        result = _build_issue_list_text(issues)
        assert "test" in result
