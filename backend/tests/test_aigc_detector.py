"""Tests for aigc_detector module."""

from __future__ import annotations

import pytest

from app.services.aigc_detector import analyze


# Natural-sounding Chinese text
NATURAL_TEXT = (
    "她推开门，冷风灌进来。走廊尽头的灯忽明忽暗，像是随时要灭掉。"
    "她放慢脚步，手指贴着墙壁慢慢往前挪。墙皮粗糙，刮得指尖微微发疼。"
    "她闻到一股旧木头的味道，混着潮湿的霉味。\n\n"
    "突然，身后传来一声轻响。她猛地转身，却什么也没看见。"
    "走廊依然空荡荡的，只有那盏灯还在不停地闪。"
    "她深吸一口气，继续往前走。每一步都踩在吱呀作响的木地板上。"
    "她觉得自己像是走进了一部老电影里。\n\n"
    "前方终于出现了一扇门，门缝里透出微弱的光。她加快了脚步，"
    "只想快点离开这条走廊。推开门的瞬间，暖黄色的灯光扑面而来。"
    "房间里摆着一张老式书桌，桌上堆满了泛黄的信件和照片。"
)

# AI-like text (uniform paragraphs, many hedges, formulaic transitions)
AI_LIKE_TEXT = (
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。\n\n"
    "她似乎觉得事情可能没有那么简单。然而她还是决定继续调查。"
    "她或许应该更加小心才对。不过她觉得自己已经做好了准备。"
)


class TestAIGCDetector:
    """Test suite for AIGC detection."""

    def test_empty_content(self):
        result = analyze("")
        assert result["ai_score"] == 0
        assert result["verdict"] == "uncertain"

    def test_short_content(self):
        result = analyze("太短了")
        assert result["ai_score"] == 0
        assert result["verdict"] == "uncertain"

    def test_returns_all_fields(self):
        """Should return all expected fields."""
        result = analyze(NATURAL_TEXT)
        assert "ai_score" in result
        assert "verdict" in result
        assert "features" in result
        assert "summary" in result

    def test_score_range(self):
        """Score should be 0-100."""
        result = analyze(NATURAL_TEXT)
        assert 0 <= result["ai_score"] <= 100

    def test_verdict_values(self):
        """Verdict should be one of the valid values."""
        result = analyze(NATURAL_TEXT)
        assert result["verdict"] in ("likely_human", "uncertain", "likely_ai")

    def test_features_present(self):
        """Should return feature scores."""
        result = analyze(NATURAL_TEXT)
        assert "paragraph_uniformity" in result["features"]
        assert "hedge_density" in result["features"]
        assert "transition_repetition" in result["features"]
        assert "list_structure" in result["features"]
        assert "sentence_uniformity" in result["features"]
        assert "vocabulary_diversity" in result["features"]
        assert "opening_diversity" in result["features"]

    def test_ai_like_text_higher_score(self):
        """AI-like text should score higher than natural text."""
        natural_result = analyze(NATURAL_TEXT)
        ai_result = analyze(AI_LIKE_TEXT)
        # AI-like text should have a higher score
        assert ai_result["ai_score"] >= natural_result["ai_score"]

    def test_natural_text_low_score(self):
        """Well-written natural text should have a relatively low score."""
        result = analyze(NATURAL_TEXT)
        # Natural text should not be flagged as likely AI
        assert result["ai_score"] < 70

    def test_ai_like_text_high_score(self):
        """Obviously AI-like text should score high."""
        result = analyze(AI_LIKE_TEXT)
        # Should be at least uncertain or likely_ai
        assert result["ai_score"] >= 30

    def test_summary_not_empty(self):
        """Summary should always be non-empty for valid input."""
        result = analyze(NATURAL_TEXT)
        assert len(result["summary"]) > 0

    def test_feature_scores_range(self):
        """All feature scores should be 0-100."""
        result = analyze(NATURAL_TEXT)
        for key, value in result["features"].items():
            assert 0 <= value <= 100, f"Feature {key} = {value} is out of range"
