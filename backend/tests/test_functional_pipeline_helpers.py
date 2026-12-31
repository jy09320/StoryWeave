"""Functional tests for pipeline helper methods — realistic scenarios."""

from __future__ import annotations

import pytest

from app.services.continuation_pipeline_service import ContinuationPipelineService


@pytest.fixture
def pipeline():
    return ContinuationPipelineService()


# -- Realistic scenario data --

TAIL_WITH_CLIFFHANGER = (
    "她推开门，冷风灌进来。走廊尽头的灯忽明忽暗。"
    "她放慢脚步，手指贴着墙壁慢慢往前挪。"
    "突然，身后传来一声轻响。她猛地转身——"
)

TAIL_WITH_RESOLUTION = (
    "她终于找到了那封信。信上的字迹潦草，但她认出来了。"
    "是他的字。她把信折好，放进口袋里。"
    "走出房间时，天已经亮了。"
)

READER_ONLY_TAIL = (
    "她走进了房间。她不知道的是，身后有人一直跟着她。"
    "那个人影躲在楼梯拐角处，盯着她的一举一动。"
)

NORMAL_TAIL = (
    "她走进了房间。桌上放着一封信。"
    "她拿起信封，看了看上面的字迹。"
)


class TestReaderOnlyTailExtraction:
    """Functional tests for reader-only tail extraction."""

    def test_extracts_hidden_info(self, pipeline):
        """Should extract the hidden narrator aside."""
        result = pipeline._extract_reader_only_tail(READER_ONLY_TAIL)
        assert result is not None
        assert "她不知道的是" in result
        assert "身后有人" in result

    def test_strips_hidden_info(self, pipeline):
        """Should strip the hidden narrator aside from the tail."""
        result = pipeline._strip_reader_only_tail(READER_ONLY_TAIL)
        assert result is not None
        assert "她不知道的是" not in result
        assert "她走进了房间" in result

    def test_normal_tail_unchanged(self, pipeline):
        """Normal tail without narrator aside should be unchanged."""
        result = pipeline._strip_reader_only_tail(NORMAL_TAIL)
        assert result == NORMAL_TAIL

    def test_no_tail_returns_none(self, pipeline):
        """None input should return None."""
        assert pipeline._strip_reader_only_tail(None) is None
        assert pipeline._extract_reader_only_tail(None) is None


class TestExtractTerms:
    """Functional tests for term extraction."""

    def test_chinese_bigrams(self, pipeline):
        """Should extract Chinese bigrams."""
        terms = pipeline._extract_terms("她走进了房间")
        assert "走进" in terms
        assert "进了" in terms
        assert "房间" in terms

    def test_english_words(self, pipeline):
        """Should extract English words."""
        terms = pipeline._extract_terms("hello world test")
        assert "hello" in terms
        assert "world" in terms
        assert "test" in terms

    def test_mixed_content(self, pipeline):
        """Should handle mixed Chinese/English content."""
        terms = pipeline._extract_terms("她打开了door走了进去")
        assert len(terms) > 0

    def test_stop_words_filtered(self, pipeline):
        """Short tokens should be filtered."""
        terms = pipeline._extract_terms("I am a test")
        assert "i" not in terms  # single char
        assert "a" not in terms  # single char
        assert "am" in terms  # 2 chars
        assert "test" in terms  # 4 chars


class TestTailFocusExcerpt:
    """Functional tests for tail focus excerpt extraction."""

    def test_extracts_last_sentences(self, pipeline):
        """Should extract the last 1-2 sentences as focus."""
        result = pipeline._build_tail_focus_excerpt(TAIL_WITH_CLIFFHANGER, limit=180)
        assert result is not None
        assert "猛地转身" in result

    def test_respects_limit(self, pipeline):
        """Should respect the character limit."""
        long_tail = "很长的内容。" * 200
        result = pipeline._build_tail_focus_excerpt(long_tail, limit=100)
        assert result is not None
        assert len(result) <= 120  # some tolerance

    def test_none_input(self, pipeline):
        """None input should return None."""
        assert pipeline._build_tail_focus_excerpt(None, limit=100) is None


class TestDemoteCurrentTail:
    """Functional tests for current tail demotion logic."""

    def test_no_demote_without_opening_marker(self, pipeline):
        """Should not demote if request has no opening markers."""
        result = pipeline._should_demote_current_tail(
            user_instruction="写一段新的场景",
            user_text="",
            current_chapter_tail=TAIL_WITH_CLIFFHANGER,
            previous_chapter_tail=NORMAL_TAIL,
        )
        assert result is False

    def test_no_demote_with_short_tails(self, pipeline):
        """Should not demote if tails are too short."""
        result = pipeline._should_demote_current_tail(
            user_instruction="开头继续",
            user_text="",
            current_chapter_tail="短",
            previous_chapter_tail="也短",
        )
        assert result is False


class TestWarningsCollection:
    """Functional tests for warning collection."""

    def test_no_warnings_for_low_severity(self, pipeline):
        """Low severity should produce no warnings."""
        report = {"severity": "low", "check_status": "completed"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 0

    def test_warning_for_medium_severity(self, pipeline):
        """Medium severity should produce a warning."""
        report = {"severity": "medium", "summary": "有风险", "check_status": "completed"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 1
        assert "有风险" in warnings[0]

    def test_warning_for_skipped_check(self, pipeline):
        """Skipped check should produce a warning."""
        report = {"severity": "low", "check_status": "skipped"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 1
        assert "未完整执行" in warnings[0]

    def test_multiple_warnings(self, pipeline):
        """Multiple issues should produce multiple warnings."""
        report = {"severity": "high", "summary": "高风险", "check_status": "skipped"}
        warnings = pipeline._collect_warnings(report)
        assert len(warnings) == 2


class TestContinuityReportSummary:
    """Functional tests for continuity report summarization."""

    def test_summary_with_all_fields(self, pipeline):
        """Should summarize all report fields."""
        report = {
            "severity": "medium",
            "overall_score": 75,
            "check_status": "completed",
            "timeline_conflicts": [{}],
            "character_conflicts": [],
            "world_rule_conflicts": [{}, {}],
            "knowledge_boundary_conflicts": [],
            "open_loop_misalignment": [{}],
            "style_violations": [{}, {}, {}],
            "ai_tell_issues": [{}],
        }
        summary = pipeline._summarize_continuity_report(report)
        assert summary["severity"] == "medium"
        assert summary["overall_score"] == 75
        assert summary["timeline_conflicts"] == 1
        assert summary["world_rule_conflicts"] == 2
        assert summary["style_violations"] == 3
        assert summary["ai_tell_issues"] == 1

    def test_summary_handles_missing_fields(self, pipeline):
        """Should handle missing fields gracefully."""
        report = {"severity": "low", "check_status": "completed"}
        summary = pipeline._summarize_continuity_report(report)
        assert summary["timeline_conflicts"] == 0
        assert summary["style_violations"] == 0
        assert summary["ai_tell_issues"] == 0
