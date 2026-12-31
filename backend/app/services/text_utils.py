"""Shared text utility functions for normalizing, clipping, and selecting story memory."""

from __future__ import annotations

from typing import Any


def safe_text(value: object) -> str | None:
    """Normalize whitespace in a string; return None if empty or not a string."""
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned or None


def clip_text(value: str | None, *, limit: int) -> str | None:
    """Truncate text to *limit* characters, appending '...' if truncated."""
    if value is None:
        return None
    normalized = " ".join(value.split())
    if not normalized:
        return None
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[:limit].rstrip()}..."


def select_effective_story_memory(
    story_memory: Any,
    *,
    chapter: Any,
    previous_chapter: Any,
) -> Any:
    """Return *story_memory* only if it was updated from the current or previous chapter."""
    if story_memory is None or chapter is None:
        return story_memory
    updated_from = safe_text(getattr(story_memory, "updated_from_chapter_id", None))
    if not updated_from:
        return story_memory
    allowed = {getattr(chapter, "id", None)}
    prev_id = getattr(previous_chapter, "id", None)
    if prev_id:
        allowed.add(prev_id)
    return story_memory if updated_from in allowed else None
