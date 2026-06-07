"""Tests for continuation_pipeline_service helper methods.

These test the pure utility functions that don't require DB or LLM.
"""

from __future__ import annotations

import pytest

from app.services.continuation_pipeline_service import ContinuationPipelineService


@pytest.fixture
def pipeline():
    return ContinuationPipelineService()


class TestSafeText:
    """Test _safe_text helper."""

    def test_none(self, pipeline):
        assert pipeline._safe_text(None) is None

    def test_empty_string(self, pipeline):
        assert pipeline._safe_text("") is None

    def test_whitespace_only(self, pipeline):
        assert pipeline._safe_text("   ") is None

    def test_normal_text(self, pipeline):
        assert pipeline._safe_text("hello") == "hello"

    def test_collapses_whitespace(self, pipeline):
        assert pipeline._safe_text("hello  world") == "hello world"

    def test_strips(self, pipeline):
        assert pipeline._safe_text("  hello  ") == "hello"

    def test_non_string(self, pipeline):
        assert pipeline._safe_text(123) is None
        assert pipeline._safe_text([]) is None


class TestClipText:
    """Test _clip_text helper."""

    def test_none(self, pipeline):
        assert pipeline._clip_text(None, limit=10) is None

    def test_within_limit(self, pipeline):
        assert pipeline._clip_text("hello", limit=10) == "hello"

    def test_exceeds_limit(self, pipeline):
        result = pipeline._clip_text("hello world", limit=5)
        assert result is not None
        assert len(result) <= 8  # 5 + "..."
        assert result.endswith("...")

    def test_empty_after_normalize(self, pipeline):
        assert pipeline._clip_text("   ", limit=10) is None


class TestStripReaderOnlyTail:
    """Test _strip_reader_only_tail helper."""

    def test_none(self, pipeline):
        assert pipeline._strip_reader_only_tail(None) is None

    def test_no_marker(self, pipeline):
        text = "她走进了房间。"
        assert pipeline._strip_reader_only_tail(text) == text

    def test_strips_marker(self, pipeline):
        text = "她走进了房间。她不知道的是，后面有人跟着。"
        result = pipeline._strip_reader_only_tail(text)
        assert "她不知道的是" not in result
        assert "她走进了房间" in result

    def test_multiple_markers(self, pipeline):
        text = "正常内容。而她不知道的是暗线内容。"
        result = pipeline._strip_reader_only_tail(text)
        assert "暗线内容" not in result


class TestExtractReaderOnlyTail:
    """Test _extract_reader_only_tail helper."""

    def test_none(self, pipeline):
        assert pipeline._extract_reader_only_tail(None) is None

    def test_no_marker(self, pipeline):
        assert pipeline._extract_reader_only_tail("她走进了房间。") is None

    def test_extracts_marker(self, pipeline):
        text = "她走进了房间。她不知道的是，后面有人跟着。"
        result = pipeline._extract_reader_only_tail(text)
        assert result is not None
        assert "她不知道的是" in result
        assert "后面有人跟着" in result


class TestExtractTerms:
    """Test _extract_terms helper."""

    def test_empty(self, pipeline):
        assert pipeline._extract_terms("") == set()

    def test_chinese_terms(self, pipeline):
        terms = pipeline._extract_terms("她走进了房间")
        assert "走进" in terms
        assert "进了" in terms
        assert "房间" in terms

    def test_english_terms(self, pipeline):
        terms = pipeline._extract_terms("hello world test")
        assert "hello" in terms
        assert "world" in terms
        assert "test" in terms

    def test_mixed_terms(self, pipeline):
        terms = pipeline._extract_terms("hello世界test")
        assert "hello" in terms or "test" in terms

    def test_short_tokens_excluded(self, pipeline):
        """Single-char tokens should be excluded, 2+ char tokens included."""
        terms = pipeline._extract_terms("I am a test")
        assert "i" not in terms  # single char, excluded
        assert "am" in terms  # 2 chars, included
        assert "a" not in terms  # single char, excluded
        assert "test" in terms  # 4 chars, included


class TestShouldDemoteCurrentTail:
    """Test _should_demote_current_tail helper."""

    def test_no_tails(self, pipeline):
        result = pipeline._should_demote_current_tail(
            user_instruction="继续写",
            user_text="",
            current_chapter_tail=None,
            previous_chapter_tail="内容",
        )
        assert result is False

    def test_no_opening_marker(self, pipeline):
        """Should not demote if no opening markers in request."""
        result = pipeline._should_demote_current_tail(
            user_instruction="写一段新的场景",
            user_text="",
            current_chapter_tail="她回到了小院，坐在床沿上。",
            previous_chapter_tail="她从醉红楼出来。",
        )
        assert result is False


class TestBuildProjectSummary:
    """Test _build_project_summary helper."""

    def test_basic_summary(self, pipeline):
        class MockProject:
            title = "测试项目"
            description = "这是一个测试"
            premise = "在一个虚构的世界里"

        summary = pipeline._build_project_summary(MockProject())
        assert "测试项目" in summary
        assert "这是一个测试" in summary

    def test_long_description_clipped(self, pipeline):
        class MockProject:
            title = "标题"
            description = "很长的描述" * 100
            premise = None

        summary = pipeline._build_project_summary(MockProject())
        assert len(summary) < 500  # Should be clipped


class TestSummarizeContinuityReport:
    """Test _summarize_continuity_report helper."""

    def test_basic_summary(self, pipeline):
        report = {
            "severity": "medium",
            "overall_score": 75,
            "check_status": "completed",
            "timeline_conflicts": [{}],
            "character_conflicts": [],
            "world_rule_conflicts": [{}],
            "knowledge_boundary_conflicts": [],
            "open_loop_misalignment": [],
            "style_violations": [{}, {}],
            "ai_tell_issues": [{}],
        }
        summary = pipeline._summarize_continuity_report(report)
        assert summary["severity"] == "medium"
        assert summary["overall_score"] == 75
        assert summary["timeline_conflicts"] == 1
        assert summary["world_rule_conflicts"] == 1
        assert summary["style_violations"] == 2
        assert summary["ai_tell_issues"] == 1


class TestCollectWarnings:
    """Test _collect_warnings helper."""

    def test_low_severity(self, pipeline):
        report = {"severity": "low", "check_status": "completed"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 0

    def test_medium_severity(self, pipeline):
        report = {"severity": "medium", "summary": "有风险", "check_status": "completed"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 1
        assert "有风险" in warnings[0]

    def test_high_severity(self, pipeline):
        report = {"severity": "high", "summary": "高风险", "check_status": "completed"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 1

    def test_skipped_check(self, pipeline):
        report = {"severity": "low", "check_status": "skipped"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 1
        assert "未完整执行" in warnings[0]
