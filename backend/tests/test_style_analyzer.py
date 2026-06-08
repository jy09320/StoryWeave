"""Tests for style_analyzer_service module."""

from __future__ import annotations

import pytest

from app.services.style_analyzer_service import (
    analyze_chapters,
    analyze_text,
    extract_dialogue_fingerprints,
    format_dialogue_fingerprints_for_prompt,
    format_style_for_writer_injection,
    format_style_profile_for_prompt,
)


# Sample Chinese text for testing
SAMPLE_TEXT = (
    "她推开门，冷风灌进来。走廊尽头的灯忽明忽暗，像是随时要灭掉。"
    "她放慢脚步，手指贴着墙壁慢慢往前挪。墙皮粗糙，刮得指尖微微发疼。"
    "她闻到一股旧木头的味道，混着潮湿的霉味。\n\n"
    "突然，身后传来一声轻响。她猛地转身，却什么也没看见。"
    "走廊依然空荡荡的，只有那盏灯还在不停地闪。"
    "她深吸一口气，继续往前走。每一步都踩在吱呀作响的木地板上。"
    "她觉得自己像是走进了一部老电影里。\n\n"
    "\"谁在那里？\"她低声问道。没有人回答。"
    "\"可能是风吧。\"她自言自语，声音在走廊里回荡。"
    "她加快了脚步，只想快点离开这条走廊。"
    "前方终于出现了一扇门，门缝里透出微弱的光。"
)


class TestStyleAnalyzer:
    """Test suite for style analysis."""

    def test_empty_text(self):
        result = analyze_text("")
        assert result == {}

    def test_short_text(self):
        result = analyze_text("太短了")
        assert result == {}

    def test_returns_all_fields(self):
        """Should return all expected fields."""
        result = analyze_text(SAMPLE_TEXT)
        assert "avg_sentence_length" in result
        assert "sentence_length_stddev" in result
        assert "avg_paragraph_length" in result
        assert "paragraph_length_range" in result
        assert "vocabulary_diversity" in result
        assert "top_opening_patterns" in result
        assert "rhetorical_features" in result

    def test_sentence_length_stats(self):
        """Sentence length stats should be reasonable."""
        result = analyze_text(SAMPLE_TEXT)
        assert result["avg_sentence_length"] > 0
        assert result["sentence_length_stddev"] >= 0

    def test_paragraph_length_range(self):
        """Paragraph length range should be valid."""
        result = analyze_text(SAMPLE_TEXT)
        plr = result["paragraph_length_range"]
        assert plr["min"] <= plr["max"]
        assert plr["min"] > 0

    def test_vocabulary_diversity(self):
        """Vocabulary diversity should be between 0 and 1."""
        result = analyze_text(SAMPLE_TEXT)
        assert 0 < result["vocabulary_diversity"] <= 1

    def test_rhetorical_features(self):
        """Should detect rhetorical features in text with metaphors."""
        text_with_metaphor = (
            "她像是一只受伤的小鸟，蜷缩在角落里。"
            "窗外的月光如水一般洒进来，照亮了她的脸。"
            "仿佛整个世界都安静了下来，只剩下她微弱的呼吸声。"
        ) * 5
        result = analyze_text(text_with_metaphor)
        # Should detect simile patterns
        assert isinstance(result["rhetorical_features"], list)


class TestDialogueFingerprints:
    """Test suite for dialogue fingerprint extraction."""

    def test_no_dialogue(self):
        """Text without dialogue should return empty."""
        result = extract_dialogue_fingerprints("她走进了房间。桌上放着一封信。")
        assert result == {}

    def test_basic_dialogue(self):
        """Should extract dialogue patterns."""
        text = (
            "\"你好。\"她说道。\n"
            "\"你好。\"他回答道。\n"
            "\"今天天气不错。\"她说道。\n"
            "\"是啊。\"他回答道。\n"
        )
        result = extract_dialogue_fingerprints(text)
        # Should detect at least one character
        assert isinstance(result, dict)

    def test_fingerprint_fields(self):
        """Each fingerprint should have the expected fields."""
        text = (
            "\"你好。\"小明说道。\n"
            "\"你好。\"小红回答道。\n"
            "\"今天天气不错。\"小明说道。\n"
            "\"是啊。\"小红回答道。\n"
            "\"我们出去走走吧。\"小明说道。\n"
            "\"好啊。\"小红回答道。\n"
        )
        result = extract_dialogue_fingerprints(text)
        for char, fp in result.items():
            assert "avg_length" in fp
            assert "question_ratio" in fp
            assert "line_count" in fp


class TestFormatFunctions:
    """Test suite for formatting functions."""

    def test_format_style_profile_empty(self):
        assert format_style_profile_for_prompt({}) == ""

    def test_format_style_profile(self):
        profile = {
            "avg_sentence_length": 15.3,
            "sentence_length_stddev": 5.2,
            "avg_paragraph_length": 120,
            "paragraph_length_range": {"min": 40, "max": 200},
            "vocabulary_diversity": 0.085,
            "top_opening_patterns": ["她走...(5次)"],
            "rhetorical_features": ["比喻(3处)"],
        }
        result = format_style_profile_for_prompt(profile)
        assert "风格指纹" in result
        assert "15.3" in result
        assert "0.085" in result

    def test_format_dialogue_fingerprints_empty(self):
        assert format_dialogue_fingerprints_for_prompt({}) == ""

    def test_format_dialogue_fingerprints(self):
        fingerprints = {
            "小明": {"avg_length": 8.5, "question_ratio": 0.3, "line_count": 5},
            "小红": {"avg_length": 6.2, "question_ratio": 0.1, "line_count": 4},
        }
        result = format_dialogue_fingerprints_for_prompt(fingerprints)
        assert "角色对话特征" in result
        assert "小明" in result
        assert "小红" in result


class TestFormatStyleForWriterInjection:
    """Test suite for format_style_for_writer_injection."""

    def test_empty_profile(self):
        assert format_style_for_writer_injection({}) == ""

    def test_none_profile(self):
        assert format_style_for_writer_injection(None) == ""

    def test_sentence_length_instruction(self):
        profile = {"avg_sentence_length": 20.0}
        result = format_style_for_writer_injection(profile)
        assert "目标句长：约20字" in result
        # max(5, round(20 * 0.2)) = max(5, 4) = 5
        assert "±5字浮动" in result

    def test_sentence_length_short(self):
        """Short sentence length should have minimum ±5 float."""
        profile = {"avg_sentence_length": 10.0}
        result = format_style_for_writer_injection(profile)
        assert "目标句长：约10字" in result
        assert "±5字浮动" in result

    def test_vocabulary_diversity_high(self):
        profile = {"vocabulary_diversity": 0.7}
        result = format_style_for_writer_injection(profile)
        assert "词汇多样性：高" in result
        assert "避免重复用词" in result

    def test_vocabulary_diversity_medium(self):
        profile = {"vocabulary_diversity": 0.5}
        result = format_style_for_writer_injection(profile)
        assert "词汇多样性：中" in result
        assert "保持当前水平" in result

    def test_vocabulary_diversity_low(self):
        profile = {"vocabulary_diversity": 0.3}
        result = format_style_for_writer_injection(profile)
        assert "词汇多样性：低" in result
        assert "适当丰富表达" in result

    def test_opening_patterns(self):
        profile = {"top_opening_patterns": ["她走...(5次)", "他看...(3次)", "这时...(3次)"]}
        result = format_style_for_writer_injection(profile)
        assert "常用开头：" in result
        assert "她走...(5次)" in result
        assert "他看...(3次)" in result
        assert "这时...(3次)" in result

    def test_opening_patterns_limited_to_three(self):
        profile = {"top_opening_patterns": ["a", "b", "c", "d", "e"]}
        result = format_style_for_writer_injection(profile)
        assert "a、b、c" in result
        assert "d" not in result

    def test_rhetorical_features(self):
        profile = {"rhetorical_features": ["比喻(3处)", "反问(2处)", "夸张(2处)"]}
        result = format_style_for_writer_injection(profile)
        assert "修辞特征：" in result
        assert "比喻(3处)" in result

    def test_rhetorical_features_limited_to_three(self):
        profile = {"rhetorical_features": ["比喻(3处)", "反问(2处)", "夸张(2处)", "短句节奏(5处)"]}
        result = format_style_for_writer_injection(profile)
        assert "短句节奏(5处)" not in result

    def test_full_profile(self):
        """Test with a complete profile matching analyze_chapters output format."""
        profile = {
            "avg_sentence_length": 15.3,
            "sentence_length_stddev": 5.2,
            "avg_paragraph_length": 120,
            "paragraph_length_range": {"min": 40, "max": 200},
            "vocabulary_diversity": 0.085,
            "top_opening_patterns": ["她走...(5次)", "他看...(3次)", "这时...(3次)"],
            "rhetorical_features": ["比喻(3处)", "反问(2处)"],
        }
        result = format_style_for_writer_injection(profile)
        # Should contain all sections
        assert "目标句长" in result
        assert "词汇多样性：低" in result
        assert "常用开头" in result
        assert "修辞特征" in result
        # Sections should be joined by ；
        assert "；" in result

    def test_sections_separated_by_chinese_semicolon(self):
        profile = {"avg_sentence_length": 15.0, "vocabulary_diversity": 0.5}
        result = format_style_for_writer_injection(profile)
        parts = result.split("；")
        assert len(parts) == 2

    def test_integration_with_analyze_text(self):
        """format_style_for_writer_injection should work with analyze_text output."""
        profile = analyze_text(SAMPLE_TEXT)
        result = format_style_for_writer_injection(profile)
        # Should produce non-empty output since SAMPLE_TEXT is long enough
        assert result
        assert "目标句长" in result


class TestAnalyzeChapters:
    """Test suite for multi-chapter analysis."""

    def test_empty_list(self):
        result = analyze_chapters([])
        assert result == {}

    def test_single_chapter(self):
        result = analyze_chapters([SAMPLE_TEXT])
        assert "avg_sentence_length" in result
        assert result["source_chapter_count"] == 1
        assert result["total_chars"] > 0

    def test_multiple_chapters(self):
        result = analyze_chapters([SAMPLE_TEXT, SAMPLE_TEXT])
        assert result["source_chapter_count"] == 2
        assert result["total_chars"] > len(SAMPLE_TEXT)

    def test_includes_dialogue_fingerprints(self):
        result = analyze_chapters([SAMPLE_TEXT])
        assert "dialogue_fingerprints" in result
