"""Tests for genre profile injection into Writer prompt.

Verifies that banned expressions, fatigue words, and power ceiling rules
from genre profiles are correctly injected into the writer prompt.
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
