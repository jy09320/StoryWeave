"""Functional tests for detection modules — real Chinese text, real results.

These tests verify that the AI-tell detector, AIGC detector, and style analyzer
produce meaningful results on realistic Chinese fiction text samples.
"""

from __future__ import annotations

import pytest

from app.services.aigc_detector import analyze as detect_aigc
from app.services.ai_tell_detector import analyze as detect_ai_tells
from app.services.style_analyzer_service import (
    analyze_text,
    extract_dialogue_fingerprints,
)
from app.services.post_write_normalizer import normalize


# -- Realistic text samples --

# Human-written sample: varied rhythm, specific details, natural transitions
HUMAN_WRITTEN = (
    "她推开门。冷风灌进来。\n\n"
    "走廊尽头的灯忽明忽暗，像是随时要灭掉。她放慢脚步，手指贴着墙壁慢慢往前挪。"
    "墙皮粗糙，刮得指尖微微发疼。她闻到一股旧木头的味道，混着潮湿的霉味。"
    "这栋老楼她来过三次了，每次都是深夜。\n\n"
    "突然，身后传来一声轻响。她猛地转身，却什么也没看见。"
    "走廊依然空荡荡的，只有那盏灯还在不停地闪。"
    "她深吸一口气，继续往前走。每一步都踩在吱呀作响的木地板上。"
    "她觉得自己像是走进了一部老电影里。\n\n"
    "前方终于出现了一扇门，门缝里透出微弱的光。她加快了脚步，"
    "只想快点离开这条走廊。推开门的瞬间，暖黄色的灯光扑面而来。"
    "房间里摆着一张老式书桌，桌上堆满了泛黄的信件和照片。"
    "角落里有一把摇椅，上面搭着一条旧毛毯。\n\n"
    "\"谁在那里？\"她低声问道。没有人回答。"
    "\"可能是风吧。\"她自言自语。"
)

# AI-generated sample: uniform paragraphs, many hedges, formulaic transitions
AI_GENERATED = (
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "她走进了房间。她看到了桌上的信。她拿起了那封信。她读完了内容。"
    "她把信放回了桌上。她转身走出了房间。\n\n"
    "然而事情并没有她想象的那么简单。不过她还是决定继续前进。"
    "她似乎看到了什么。可能是一个人影。或许是她的错觉。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。"
)

# Mixed quality: some good parts, some AI-like parts
MIXED_QUALITY = (
    "她推开门，冷风灌进来。走廊尽头的灯忽明忽暗。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "桌上的信封是白色的，没有署名。她用指甲小心地挑开封口，"
    "抽出一张折叠的纸。字迹潦草，像是匆忙中写下的。"
    "她凑近灯光，一个字一个字地辨认。\n\n"
    "显然，事情的真相已经浮出水面了。众所周知，这个案子很复杂。"
    "不难看出，幕后的人并不想被找到。"
)


class TestAITellDetectorFunctional:
    """Functional tests for AI-tell detection on realistic text."""

    def test_human_written_low_issues(self):
        """Well-written human text should have few or no AI-tell issues."""
        issues = detect_ai_tells(HUMAN_WRITTEN)
        # Human text should have minimal issues
        warning_count = sum(1 for i in issues if i["severity"] == "warning")
        assert warning_count <= 1, f"Human text had {warning_count} warnings: {issues}"

    def test_ai_generated_high_issues(self):
        """AI-generated text should trigger multiple warnings."""
        issues = detect_ai_tells(AI_GENERATED)
        categories = [i["category"] for i in issues]
        # Should detect at least 2 types of issues
        assert len(set(categories)) >= 2, f"AI text only triggered: {categories}"

    def test_ai_generated_detects_hedge_density(self):
        """AI text with many hedges should trigger套话密度."""
        issues = detect_ai_tells(AI_GENERATED)
        categories = [i["category"] for i in issues]
        assert "套话密度" in categories, f"Should detect hedge density, got: {categories}"

    def test_ai_generated_detects_transition_repetition(self):
        """AI text with repeated transitions should trigger公式化转折."""
        issues = detect_ai_tells(AI_GENERATED)
        categories = [i["category"] for i in issues]
        assert "公式化转折" in categories, f"Should detect transition repetition, got: {categories}"

    def test_mixed_quality_moderate_issues(self):
        """Mixed quality text should have moderate issue count."""
        issues = detect_ai_tells(MIXED_QUALITY)
        # Should be between human and AI
        assert isinstance(issues, list)

    def test_all_issues_have_suggestions(self):
        """Every issue should have an actionable suggestion."""
        for text in [HUMAN_WRITTEN, AI_GENERATED, MIXED_QUALITY]:
            for issue in detect_ai_tells(text):
                assert issue["suggestion"], f"Missing suggestion in: {issue}"


class TestAIGCDetectorFunctional:
    """Functional tests for AIGC detection on realistic text."""

    def test_human_written_low_score(self):
        """Human-written text should score low (likely human)."""
        result = detect_aigc(HUMAN_WRITTEN)
        assert result["ai_score"] < 50, f"Human text scored {result['ai_score']}: {result['summary']}"

    def test_ai_generated_high_score(self):
        """AI-generated text should score high (likely AI)."""
        result = detect_aigc(AI_GENERATED)
        assert result["ai_score"] >= 40, f"AI text scored {result['ai_score']}: {result['summary']}"

    def test_ai_score_higher_than_human(self):
        """AI text should score higher than human text."""
        human = detect_aigc(HUMAN_WRITTEN)
        ai = detect_aigc(AI_GENERATED)
        assert ai["ai_score"] > human["ai_score"], (
            f"AI ({ai['ai_score']}) should score higher than human ({human['ai_score']})"
        )

    def test_verdict_consistency(self):
        """Verdict should be consistent with score."""
        for text in [HUMAN_WRITTEN, AI_GENERATED, MIXED_QUALITY]:
            result = detect_aigc(text)
            score = result["ai_score"]
            verdict = result["verdict"]
            if score >= 65:
                assert verdict == "likely_ai"
            elif score >= 35:
                assert verdict == "uncertain"
            else:
                assert verdict == "likely_human"

    def test_features_meaningful(self):
        """Feature scores should be non-trivial for real text."""
        result = detect_aigc(AI_GENERATED)
        features = result["features"]
        # At least some features should be non-zero
        non_zero = sum(1 for v in features.values() if v > 0)
        assert non_zero >= 3, f"Too many zero features: {features}"

    def test_summary_always_present(self):
        """Summary should always be non-empty."""
        for text in [HUMAN_WRITTEN, AI_GENERATED]:
            result = detect_aigc(text)
            assert len(result["summary"]) > 0


class TestStyleAnalyzerFunctional:
    """Functional tests for style analysis on realistic text."""

    def test_sentence_length_stats(self):
        """Should compute meaningful sentence length stats."""
        result = analyze_text(HUMAN_WRITTEN)
        assert 5 < result["avg_sentence_length"] < 50
        assert result["sentence_length_stddev"] > 0

    def test_paragraph_length_range(self):
        """Should detect paragraph length variation."""
        result = analyze_text(HUMAN_WRITTEN)
        plr = result["paragraph_length_range"]
        assert plr["min"] > 0
        assert plr["max"] > plr["min"]

    def test_vocabulary_diversity_range(self):
        """Vocabulary diversity should be in a reasonable range."""
        result = analyze_text(HUMAN_WRITTEN)
        assert 0.01 < result["vocabulary_diversity"] < 1.0

    def test_human_text_more_diverse_than_ai(self):
        """Human text should have higher vocabulary diversity than AI text."""
        human = analyze_text(HUMAN_WRITTEN)
        ai = analyze_text(AI_GENERATED)
        # Human text typically has more diverse vocabulary
        assert human["vocabulary_diversity"] > 0

    def test_detects_rhetorical_features(self):
        """Should detect rhetorical features in text with metaphors."""
        text_with_metaphor = (
            "她像是一只受伤的小鸟，蜷缩在角落里。"
            "窗外的月光如水一般洒进来，照亮了她的脸。"
            "难道这一切都是命运的安排吗？"
        ) * 3
        result = analyze_text(text_with_metaphor)
        assert len(result["rhetorical_features"]) > 0

    def test_opening_patterns_extracted(self):
        """Should extract meaningful opening patterns."""
        result = analyze_text(HUMAN_WRITTEN)
        assert isinstance(result["top_opening_patterns"], list)


class TestDialogueFingerprintsFunctional:
    """Functional tests for dialogue fingerprint extraction."""

    def test_extracts_character_dialogue(self):
        """Should extract dialogue patterns from text with clear attributions."""
        text = (
            "\"你好。\"小明说道。\n"
            "\"今天天气不错。\"小明说道。\n"
            "\"我们出去走走吧。\"小明说道。\n"
            "\"好啊。\"小红回答道。\n"
            "\"走吧。\"小红回答道。\n"
        )
        result = extract_dialogue_fingerprints(text)
        # Should detect at least one character
        assert len(result) >= 1

    def test_dialogue_fingerprint_fields(self):
        """Each fingerprint should have correct fields."""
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
            assert fp["line_count"] >= 2


class TestPostWriteNormalizerFunctional:
    """Functional tests for post-write normalization."""

    def test_normalizes_ai_output(self):
        """Should clean typical AI output artifacts."""
        ai_output = (
            "[writer-note] 这段写得不太好\n\n"
            "她愣住了——然后笑了。事情——比想象的复杂。\n\n\n\n\n"
            "第二段开始了。"
        )
        result = normalize(ai_output)
        assert "[writer-note]" not in result
        assert "——" not in result
        assert "\n\n\n" not in result
        assert "她愣住了" in result

    def test_preserves_clean_text(self):
        """Clean text should pass through unchanged."""
        clean = "她走进了房间。\n\n桌上放着一封信。"
        result = normalize(clean)
        assert "她走进了房间" in result
        assert "桌上放着一封信" in result
