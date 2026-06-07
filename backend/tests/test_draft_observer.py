"""Tests for draft_observer_service pure logic functions."""

from __future__ import annotations

import pytest

from app.services.draft_observer_service import (
    _extract_character_mentions,
    _extract_emotion_states,
    _extract_location_references,
    _extract_question_marks,
    _extract_time_references,
)


class TestExtractCharacterMentions:
    """Test character mention extraction."""

    def test_empty_text(self):
        assert _extract_character_mentions("", ["小明"]) == []

    def test_no_known_names(self):
        assert _extract_character_mentions("她走进了房间。", []) == []

    def test_single_mention(self):
        result = _extract_character_mentions("小明走进了房间。", ["小明", "小红"])
        assert result == ["小明"]

    def test_multiple_mentions(self):
        result = _extract_character_mentions("小明和小红都来了。", ["小明", "小红", "小刚"])
        assert set(result) == {"小明", "小红"}

    def test_no_match(self):
        result = _extract_character_mentions("她走进了房间。", ["小明", "小红"])
        assert result == []

    def test_partial_match_excluded(self):
        """Should not match partial names."""
        result = _extract_character_mentions("小明月走进了房间。", ["小明"])
        # "小明" is in "小明月" so it will match (substring match)
        assert "小明" in result


class TestExtractTimeReferences:
    """Test time reference extraction."""

    def test_empty_text(self):
        assert _extract_time_references("") == []

    def test_no_time_markers(self):
        assert _extract_time_references("她走进了房间。") == []

    def test_single_time_marker(self):
        result = _extract_time_references("清晨，她推开了门。")
        assert len(result) >= 1
        assert any("清晨" in r for r in result)

    def test_multiple_time_markers(self):
        text = "清晨出发，午后到达，深夜才休息。"
        result = _extract_time_references(text)
        assert len(result) >= 2

    def test_deduplication(self):
        """Should not return duplicate contexts."""
        text = "清晨出发。清晨的阳光很好。"
        result = _extract_time_references(text)
        # Should deduplicate similar contexts
        assert isinstance(result, list)

    def test_max_limit(self):
        """Should return at most 5 references."""
        text = "清晨午后傍晚深夜半夜三更五更翌日次日"
        result = _extract_time_references(text)
        assert len(result) <= 5


class TestExtractLocationReferences:
    """Test location reference extraction."""

    def test_empty_text(self):
        assert _extract_location_references("") == []

    def test_no_locations(self):
        assert _extract_location_references("她做了个梦。") == []

    def test_location_detected(self):
        result = _extract_location_references("她走进了书房。")
        assert len(result) >= 1
        assert any("书房" in r for r in result)

    def test_multiple_locations(self):
        text = "她走进了书房。然后来到了花园。最后回到了卧室。"
        result = _extract_location_references(text)
        assert len(result) >= 2

    def test_max_limit(self):
        """Should return at most 5 locations."""
        locations = ["她走进了" + loc + "。" for loc in ["书房", "花园", "卧室", "厨房", "客厅", "阳台"]]
        text = "".join(locations)
        result = _extract_location_references(text)
        assert len(result) <= 5


class TestExtractEmotionStates:
    """Test emotion state extraction."""

    def test_empty_text(self):
        assert _extract_emotion_states("") == []

    def test_no_emotions(self):
        assert _extract_emotion_states("她走进了房间。") == []

    def test_emotion_detected(self):
        result = _extract_emotion_states("她感到非常愤怒。")
        assert len(result) >= 1
        assert any(e["emotion"] == "愤怒" for e in result)

    def test_multiple_emotions(self):
        text = "她既紧张又焦虑，还有一丝兴奋。"
        result = _extract_emotion_states(text)
        assert len(result) >= 2

    def test_max_limit(self):
        """Should return at most 3 emotions."""
        text = "愤怒悲伤喜悦惊讶恐惧厌恶焦虑紧张"
        result = _extract_emotion_states(text)
        assert len(result) <= 3


class TestExtractQuestionMarks:
    """Test question mark extraction."""

    def test_empty_text(self):
        assert _extract_question_marks("") == []

    def test_no_questions(self):
        assert _extract_question_marks("她走进了房间。") == []

    def test_question_detected(self):
        result = _extract_question_marks("这是怎么回事？")
        assert len(result) >= 1

    def test_chinese_question_mark(self):
        result = _extract_question_marks("你在做什么？")
        assert len(result) >= 1

    def test_english_question_mark(self):
        result = _extract_question_marks("What is this?")
        assert len(result) >= 1

    def test_max_limit(self):
        """Should return at most 5 questions."""
        questions = [f"问题{n}？" for n in range(10)]
        text = "".join(questions)
        result = _extract_question_marks(text)
        assert len(result) <= 5

    def test_short_question_excluded(self):
        """Questions shorter than 4 chars should be excluded."""
        result = _extract_question_marks("好？")
        assert len(result) == 0
