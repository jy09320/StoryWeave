"""Tests for genre profile injection into Writer prompt.

Verifies that banned expressions, fatigue words, and power ceiling rules
from genre profiles are correctly injected into the writer prompt.
Also verifies style fingerprint injection into the Writer prompt.
"""

from __future__ import annotations

import pytest

from app.services.continuation_pipeline_service import ContinuationPipelineService


@pytest.fixture
def pipeline():
    return ContinuationPipelineService()


def _make_project_stub(genres=None, tropes=None):
    """Create a minimal project-like object with genres/tropes attributes."""

    class ProjectStub:
        def __init__(self):
            self.genres = genres
            self.tropes = tropes

    return ProjectStub()


class TestWriterPromptGenreInjection:
    """Test that genre hard rules are injected into the writer prompt."""

    def test_xuanhuan_genre_injects_banned_expressions(self, pipeline):
        """Xuanhuan genre should inject banned expressions into the prompt."""
        project = _make_project_stub(genres=["玄幻"])
        context_bundle = {
            "project": project,
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "metadata": {},
        }
        plan = {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=plan,
            context_bundle=context_bundle,
        )

        assert "禁用表达" in prompt
        assert "主角光环" in prompt
        assert "突然变得仁慈" in prompt

    def test_xuanhuan_genre_injects_fatigue_words(self, pipeline):
        """Xuanhuan genre should inject fatigue words into the prompt."""
        project = _make_project_stub(genres=["玄幻"])
        context_bundle = {
            "project": project,
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "metadata": {},
        }
        plan = {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=plan,
            context_bundle=context_bundle,
        )

        assert "避免高频词" in prompt
        assert "竟然" in prompt

    def test_xuanhuan_genre_injects_power_ceiling_rules(self, pipeline):
        """Xuanhuan genre should inject power ceiling rules into the prompt."""
        project = _make_project_stub(genres=["玄幻"])
        context_bundle = {
            "project": project,
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "metadata": {},
        }
        plan = {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=plan,
            context_bundle=context_bundle,
        )

        assert "战力规则" in prompt
        assert "主角不能无代价突破大境界" in prompt

    def test_no_project_no_genre_rules(self, pipeline):
        """When no project in context_bundle, no genre rules should appear."""
        context_bundle = {
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "metadata": {},
        }
        plan = {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=plan,
            context_bundle=context_bundle,
        )

        assert "禁用表达" not in prompt
        assert "避免高频词" not in prompt
        assert "战力规则" not in prompt

    def test_unknown_genre_no_genre_rules(self, pipeline):
        """When project has an unknown genre, no genre rules should appear."""
        project = _make_project_stub(genres=["xyz_unknown"])
        context_bundle = {
            "project": project,
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "metadata": {},
        }
        plan = {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=plan,
            context_bundle=context_bundle,
        )

        assert "禁用表达" not in prompt
        assert "避免高频词" not in prompt
        assert "战力规则" not in prompt

    def test_project_without_genres_attr(self, pipeline):
        """When project has no genres/tropes attributes, no error and no genre rules."""

        class BareProject:
            pass

        context_bundle = {
            "project": BareProject(),
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "metadata": {},
        }
        plan = {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

        # Should not raise
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=plan,
            context_bundle=context_bundle,
        )

        assert "禁用表达" not in prompt


class TestWriterPromptStyleInjection:
    """Test that style fingerprint instructions are injected into the writer prompt."""

    def _make_context_bundle(self, style_profile=None, project=None):
        return {
            "project": project,
            "current_chapter_tail": None,
            "previous_chapter_tail": None,
            "current_tail_focus": None,
            "previous_tail_focus": None,
            "preferred_continuation_anchor": "锚点",
            "style_profile": style_profile,
            "metadata": {},
        }

    def _make_plan(self):
        return {
            "scene_continuation_point": "",
            "writing_goal": "",
            "must_include": [],
            "must_avoid": [],
            "relevant_open_loops": [],
            "character_constraints": [],
            "timeline_constraints": [],
            "style_notes": [],
        }

    def test_style_profile_injected_into_prompt(self, pipeline):
        """Style profile should produce style constraint instructions in prompt."""
        style_profile = {
            "avg_sentence_length": 18.0,
            "vocabulary_diversity": 0.45,
            "top_opening_patterns": ["她走...(5次)", "他看...(3次)"],
            "rhetorical_features": ["比喻(3处)"],
        }
        context_bundle = self._make_context_bundle(style_profile=style_profile)
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        assert "风格约束（必须遵循）" in prompt
        assert "目标句长" in prompt
        assert "词汇多样性" in prompt

    def test_no_style_profile_no_injection(self, pipeline):
        """When no style_profile in context_bundle, no style constraint should appear."""
        context_bundle = self._make_context_bundle(style_profile=None)
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        # The existing style profile format should not appear either
        assert "风格约束（必须遵循）" not in prompt

    def test_empty_style_profile_no_injection(self, pipeline):
        """When style_profile is empty dict, no style constraint should appear."""
        context_bundle = self._make_context_bundle(style_profile={})
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        assert "风格约束（必须遵循）" not in prompt

    def test_genre_rules_before_style_injection(self, pipeline):
        """Genre hard rules should appear before style constraints in the prompt."""

        class ProjectStub:
            genres = ["玄幻"]
            tropes = None

        style_profile = {
            "avg_sentence_length": 15.0,
            "vocabulary_diversity": 0.3,
        }
        context_bundle = self._make_context_bundle(
            style_profile=style_profile,
            project=ProjectStub(),
        )
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        # Find positions of genre rules and style constraint
        genre_pos = prompt.find("禁用表达")
        style_pos = prompt.find("风格约束（必须遵循）")
        assert genre_pos >= 0, "Genre rules should be present"
        assert style_pos >= 0, "Style constraint should be present"
        assert genre_pos < style_pos, "Genre rules should come before style constraints"

    def test_style_injection_before_user_task(self, pipeline):
        """Style constraint should appear before user task instruction."""
        style_profile = {
            "avg_sentence_length": 20.0,
            "vocabulary_diversity": 0.5,
        }
        context_bundle = self._make_context_bundle(style_profile=style_profile)
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        style_pos = prompt.find("风格约束（必须遵循）")
        task_pos = prompt.find("用户任务：")
        assert style_pos >= 0, "Style constraint should be present"
        assert task_pos >= 0, "User task should be present"
        assert style_pos < task_pos, "Style constraint should come before user task"

    def test_dialogue_fingerprints_injected(self, pipeline):
        """Dialogue fingerprints should be injected when present in style_profile."""
        style_profile = {
            "avg_sentence_length": 15.0,
            "vocabulary_diversity": 0.5,
            "dialogue_fingerprints": {
                "小明": {"avg_length": 8.5, "question_ratio": 0.3, "line_count": 5},
                "小红": {"avg_length": 6.2, "question_ratio": 0.1, "line_count": 4},
            },
        }
        context_bundle = self._make_context_bundle(style_profile=style_profile)
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        assert "角色对话特征" in prompt
        assert "小明" in prompt
        assert "小红" in prompt

    def test_no_dialogue_fingerprints_no_injection(self, pipeline):
        """When no dialogue_fingerprints in style_profile, no dialogue text should appear."""
        style_profile = {
            "avg_sentence_length": 15.0,
            "vocabulary_diversity": 0.5,
        }
        context_bundle = self._make_context_bundle(style_profile=style_profile)
        prompt = pipeline._build_writer_prompt(
            user_instruction="继续写",
            user_text="测试文本",
            plan=self._make_plan(),
            context_bundle=context_bundle,
        )
        assert "角色对话特征" not in prompt
