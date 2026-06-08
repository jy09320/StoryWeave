"""Tests for anti-AI-tell rules in writer system prompt.

Verifies that the system prompt contains the necessary rules to prevent
AI-generated text patterns (AI tells).
"""

from __future__ import annotations

import pytest

from app.services.continuation_pipeline_service import _WRITER_SYSTEM_PROMPT


class TestAntiAITellPrompt:
    """Verify anti-AI-tell rules are present in the writer system prompt."""

    def test_prompt_contains_anti_ai_section_header(self):
        """The prompt should have a dedicated anti-AI-tell section."""
        assert "反 AI 痕迹规则" in _WRITER_SYSTEM_PROMPT

    def test_prompt_bans_common_ai_phrases(self):
        """The prompt should ban common AI-generated phrases."""
        banned_phrases = ["不禁", "不由得", "心中一动", "暗自思忖"]
        for phrase in banned_phrases:
            assert phrase in _WRITER_SYSTEM_PROMPT, (
                f"System prompt should ban the phrase '{phrase}'"
            )

    def test_prompt_bans_template_openings(self):
        """The prompt should ban template-style sentence openings."""
        assert "在这个__的世界里" in _WRITER_SYSTEM_PROMPT
        assert "不禁__了起来" in _WRITER_SYSTEM_PROMPT

    def test_prompt_requires_paragraph_opening_variation(self):
        """The prompt should require varied paragraph openings."""
        assert "连续段落不得以相同句式开头" in _WRITER_SYSTEM_PROMPT
        assert "每段首句句式应有变化" in _WRITER_SYSTEM_PROMPT

    def test_prompt_bans_repeated_dialogue_tags(self):
        """The prompt should ban consecutive repeated dialogue tags."""
        assert "对话标签" in _WRITER_SYSTEM_PROMPT
        assert "不得连续重复" in _WRITER_SYSTEM_PROMPT

    def test_prompt_limits_surprise_words(self):
        """The prompt should limit overuse of surprise words."""
        assert "竟然" in _WRITER_SYSTEM_PROMPT
        assert "居然" in _WRITER_SYSTEM_PROMPT

    def test_prompt_still_has_basic_requirements(self):
        """The original basic requirements should still be present."""
        assert "优先承接当前章节已写内容" in _WRITER_SYSTEM_PROMPT
        assert "只输出最终正文" in _WRITER_SYSTEM_PROMPT

    def test_prompt_is_not_empty(self):
        """The system prompt should have meaningful content."""
        assert len(_WRITER_SYSTEM_PROMPT) > 100
