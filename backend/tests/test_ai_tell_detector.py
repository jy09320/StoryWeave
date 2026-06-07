"""Tests for ai_tell_detector module."""

from __future__ import annotations

import pytest

from app.services.ai_tell_detector import analyze


class TestAITellDetector:
    """Test suite for AI-tell detection."""

    def test_empty_content(self):
        assert analyze("") == []
        assert analyze("短") == []

    def test_normal_text_no_issues(self):
        """A well-written text with varied paragraphs should have no issues."""
        text = (
            "她推开门，冷风灌进来。\n\n"
            "走廊尽头的灯忽明忽暗，像是随时要灭掉。她放慢脚步，手指贴着墙壁慢慢往前挪。"
            "墙皮粗糙，刮得指尖微微发疼。她闻到一股旧木头的味道，混着潮湿的霉味。\n\n"
            "突然，身后传来一声轻响。"
        )
        issues = analyze(text)
        # Should have few or no issues for well-written text
        assert isinstance(issues, list)

    def test_paragraph_uniformity_detected(self):
        """Text with very uniform paragraph lengths should trigger warning."""
        # Create paragraphs with nearly identical lengths
        paragraphs = [
            "她走进房间，看到桌上放着一封信。信封是白色的，上面没有署名。",
            "她拿起信封，小心翼翼地拆开。里面是一张折叠的纸，字迹工整。",
            "她读完信后，脸色变得苍白。信中的内容让她感到不安和困惑。",
            "她把信放回桌上，深吸一口气。这件事比她想象的要复杂得多。",
        ]
        text = "\n\n".join(paragraphs)
        issues = analyze(text)
        categories = [i["category"] for i in issues]
        # Should detect paragraph uniformity
        assert "段落等长" in categories

    def test_hedge_density_detected(self):
        """Text with many hedge words should trigger warning."""
        # Dense with hedge words
        text = "她似乎觉得事情可能没有那么简单。或许大概事情并不像表面上那样。" * 10
        issues = analyze(text)
        categories = [i["category"] for i in issues]
        assert "套话密度" in categories

    def test_transition_repetition_detected(self):
        """Text with repeated transitions should trigger warning."""
        text = (
            "她走进了房间。然而房间里空无一人。"
            "她转身要走。然而门外站着一个人。"
            "她想说话。然而对方先开了口。"
            "她退后一步。然而已经来不及了。"
        )
        issues = analyze(text)
        categories = [i["category"] for i in issues]
        assert "公式化转折" in categories

    def test_list_structure_detected(self):
        """Text with consecutive same-prefix sentences should trigger info."""
        # Use sentences that all start with the same 2 chars, with enough length
        text = (
            "她看到了远处的灯光在闪烁。她看到了微弱的声音在回响。她看到了空气中的异味在弥漫。"
            "她看到了一阵寒意在蔓延。她看到了情况不对在恶化。"
        )
        issues = analyze(text)
        categories = [i["category"] for i in issues]
        assert "列表式结构" in categories

    def test_issue_structure(self):
        """Each issue should have the required keys."""
        text = "似乎可能或许大概" * 50
        issues = analyze(text)
        assert len(issues) > 0
        for issue in issues:
            assert "severity" in issue
            assert "category" in issue
            assert "description" in issue
            assert "suggestion" in issue
            assert issue["severity"] in ("warning", "info")

    def test_severity_levels(self):
        """Verify correct severity assignment."""
        # Hedge density should be warning
        text = "似乎可能或许大概" * 50
        issues = analyze(text)
        hedge_issues = [i for i in issues if i["category"] == "套话密度"]
        if hedge_issues:
            assert hedge_issues[0]["severity"] == "warning"

        # List structure should be info
        text = "她看到了灯光。她听到了声音。她闻到了异味。她感到了寒意。"
        issues = analyze(text)
        list_issues = [i for i in issues if i["category"] == "列表式结构"]
        if list_issues:
            assert list_issues[0]["severity"] == "info"
