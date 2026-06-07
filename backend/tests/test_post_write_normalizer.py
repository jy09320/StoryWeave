"""Tests for post_write_normalizer module."""

from __future__ import annotations

import pytest

from app.services.post_write_normalizer import normalize


class TestPostWriteNormalizer:
    """Test suite for post-write surface normalization."""

    def test_empty_content(self):
        assert normalize("") == ""

    def test_strip_meta_lines(self):
        """Should strip LLM meta-commentary lines."""
        text = "[writer-note] 这段写得不太好\n\n她走进了房间。\n\n[polisher-note] 已润色"
        result = normalize(text)
        assert "[writer-note]" not in result
        assert "[polisher-note]" not in result
        assert "她走进了房间" in result

    def test_strip_chinese_meta_lines(self):
        """Should strip Chinese meta-commentary lines."""
        text = "【润色备注】已修改\n\n她推开门。\n\n【修订说明】调整了节奏"
        result = normalize(text)
        assert "【润色备注】" not in result
        assert "【修订说明】" not in result
        assert "她推开门" in result

    def test_normalize_em_dashes(self):
        """Should normalize em-dashes to commas."""
        text = "她愣住了——然后笑了。"
        result = normalize(text)
        assert "——" not in result
        assert "，" in result

    def test_normalize_multiple_em_dashes(self):
        """Should normalize multiple em-dashes."""
        text = "事情————比想象的复杂。"
        result = normalize(text)
        assert "——" not in result
        assert "，" in result

    def test_collapse_blank_lines(self):
        """Should collapse multiple blank lines to max 2 newlines."""
        text = "第一段。\n\n\n\n\n第二段。"
        result = normalize(text)
        assert "\n\n\n" not in result
        assert "第一段" in result
        assert "第二段" in result

    def test_preserve_normal_text(self):
        """Should not modify well-formatted text."""
        text = "她走进了房间。\n\n桌上放着一封信。"
        result = normalize(text)
        assert "她走进了房间" in result
        assert "桌上放着一封信" in result

    def test_strip_leading_trailing_whitespace(self):
        """Should strip leading/trailing whitespace."""
        text = "  \n\n她走进了房间。\n\n  "
        result = normalize(text)
        assert result == "她走进了房间。"

    def test_combined_cleanup(self):
        """Should handle multiple issues at once."""
        text = "[writer-note] 备注\n\n她愣住了——然后笑了。\n\n\n\n\n第二段。"
        result = normalize(text)
        assert "[writer-note]" not in result
        assert "——" not in result
        assert "\n\n\n" not in result
        assert "她愣住了" in result
