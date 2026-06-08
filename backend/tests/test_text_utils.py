"""Tests for shared text utilities."""
import pytest
from app.services.text_utils import safe_text, clip_text, select_effective_story_memory


class TestSafeText:
    def test_normalizes_whitespace(self):
        assert safe_text("  hello   world  ") == "hello world"

    def test_returns_none_for_empty(self):
        assert safe_text("") is None
        assert safe_text("   ") is None

    def test_returns_none_for_non_string(self):
        assert safe_text(123) is None
        assert safe_text(None) is None
        assert safe_text([]) is None

    def test_preserves_content(self):
        assert safe_text("hello") == "hello"

    def test_collapses_newlines_and_tabs(self):
        assert safe_text("hello\t\n  world") == "hello world"


class TestClipText:
    def test_short_text_unchanged(self):
        assert clip_text("hello", limit=100) == "hello"

    def test_long_text_truncated_with_ellipsis(self):
        result = clip_text("hello world foo bar", limit=10)
        assert result == "hello worl..."
        assert len("hello worl") == 10

    def test_none_returns_none(self):
        assert clip_text(None, limit=100) is None

    def test_empty_returns_none(self):
        assert clip_text("", limit=100) is None
        assert clip_text("   ", limit=100) is None

    def test_exact_limit_no_truncation(self):
        text = "a" * 50
        assert clip_text(text, limit=50) == text

    def test_normalizes_whitespace_before_clipping(self):
        result = clip_text("  hello   world  ", limit=5)
        assert result == "hello..."


class TestSelectEffectiveStoryMemory:
    def _make_memory(self, updated_from):
        class M:
            updated_from_chapter_id = updated_from
        return M()

    def _make_chapter(self, cid):
        class C:
            id = cid
        return C()

    def test_none_memory_returns_none(self):
        ch = self._make_chapter("c1")
        assert select_effective_story_memory(None, chapter=ch, previous_chapter=None) is None

    def test_none_chapter_returns_memory(self):
        mem = self._make_memory("c1")
        assert select_effective_story_memory(mem, chapter=None, previous_chapter=None) is mem

    def test_matching_current_chapter(self):
        mem = self._make_memory("c1")
        ch = self._make_chapter("c1")
        assert select_effective_story_memory(mem, chapter=ch, previous_chapter=None) is mem

    def test_matching_previous_chapter(self):
        mem = self._make_memory("c0")
        ch = self._make_chapter("c1")
        prev = self._make_chapter("c0")
        assert select_effective_story_memory(mem, chapter=ch, previous_chapter=prev) is mem

    def test_mismatch_returns_none(self):
        mem = self._make_memory("c_old")
        ch = self._make_chapter("c1")
        prev = self._make_chapter("c0")
        assert select_effective_story_memory(mem, chapter=ch, previous_chapter=prev) is None

    def test_no_updated_from_returns_memory(self):
        mem = self._make_memory(None)
        ch = self._make_chapter("c1")
        assert select_effective_story_memory(mem, chapter=ch, previous_chapter=None) is mem
