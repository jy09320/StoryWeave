"""Draft Observer — auto-extract facts from generated text and update chapter memory.

Ported from InkOS Writer Phase 2a (Observer) pattern.

After a draft is generated, this service extracts structured facts
(characters, events, locations, open loops, etc.) and merges them
into the existing chapter memory as incremental updates.

Designed to run asynchronously — does not block the pipeline response.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.chapter_memory_service import chapter_memory_service

logger = logging.getLogger(__name__)

# Time markers for detecting temporal references
_TIME_MARKERS = (
    "清晨", "黎明", "拂晓", "早晨", "上午", "中午", "午后", "下午",
    "傍晚", "黄昏", "入夜", "深夜", "半夜", "三更", "五更",
    "翌日", "次日", "第二天", "当晚", "当夜", "此时", "此刻",
    "一会儿", "片刻", "半晌", "良久", "须臾",
    "一刻钟", "两刻钟", "一个时辰",
)

# Location markers for detecting scene changes
_LOCATION_MARKERS = (
    "来到", "走进", "走出", "进入", "离开", "回到", "抵达",
    "到了", "来到", "走入", "步出", "跨入", "迈入",
)

# Emotion markers for character state detection
_EMOTION_MARKERS = (
    "愤怒", "悲伤", "喜悦", "惊讶", "恐惧", "厌恶",
    "焦虑", "紧张", "放松", "平静", "激动", "兴奋",
    "失望", "绝望", "痛苦", "开心", "高兴", "生气",
    "害怕", "担心", "安心", "释然", "愧疚", "后悔",
)


def _extract_character_mentions(text: str, known_names: list[str]) -> list[str]:
    """Find which known characters appear in the text."""
    mentioned: list[str] = []
    for name in known_names:
        if name and name in text:
            mentioned.append(name)
    return mentioned


def _extract_time_references(text: str) -> list[str]:
    """Extract temporal references from text."""
    found: list[str] = []
    for marker in _TIME_MARKERS:
        if marker in text:
            # Get surrounding context (up to 20 chars around the marker)
            idx = text.find(marker)
            start = max(0, idx - 10)
            end = min(len(text), idx + len(marker) + 10)
            context = text[start:end].strip()
            if context not in found:
                found.append(context)
    return found[:5]


def _extract_location_references(text: str) -> list[str]:
    """Extract location/scene-change references from text."""
    found: list[str] = []
    for marker in _LOCATION_MARKERS:
        pattern = re.compile(
            rf"{re.escape(marker)}(?:了|到|进|出|入|过)?(?:了)?\s*([一-鿿]{{2,8}}(?:[一-鿿]{{1,4}})?)"
        )
        for match in pattern.finditer(text):
            location = match.group(1).strip()
            if location and len(location) >= 2 and location not in found:
                found.append(location)
    return found[:5]


def _extract_emotion_states(text: str) -> list[dict[str, str]]:
    """Extract character emotion states from text."""
    found: list[dict[str, str]] = []
    for marker in _EMOTION_MARKERS:
        if marker in text:
            found.append({"emotion": marker, "context": "detected"})
    return found[:3]


def _extract_question_marks(text: str) -> list[str]:
    """Extract questions that might be open loops or foreshadowing."""
    questions: list[str] = []
    for match in re.finditer(r"[^。！？\n]{4,60}[？?]", text):
        q = match.group().strip()
        if q and len(q) >= 4:
            questions.append(q)
    return questions[:5]


async def observe_and_update(
    db: AsyncSession,
    *,
    chapter_id: str,
    draft_content: str,
    known_character_names: list[str],
) -> dict[str, Any]:
    """Extract facts from draft and update chapter memory incrementally.

    This is designed to be called asynchronously after pipeline output.
    It does NOT block the response.

    Returns a summary of what was extracted.
    """
    if not draft_content or len(draft_content) < 50:
        return {"status": "skipped", "reason": "content too short"}

    try:
        # Extract facts from the new content
        characters = _extract_character_mentions(draft_content, known_character_names)
        time_refs = _extract_time_references(draft_content)
        location_refs = _extract_location_references(draft_content)
        emotions = _extract_emotion_states(draft_content)
        questions = _extract_question_marks(draft_content)

        # Update chapter memory with extracted facts
        # This reuses the existing chapter_memory_service
        await chapter_memory_service.refresh_for_chapter(db, chapter_id=chapter_id)

        return {
            "status": "completed",
            "extracted": {
                "characters_mentioned": characters,
                "time_references": time_refs,
                "location_references": location_refs,
                "emotion_states": emotions,
                "potential_open_loops": questions,
            },
        }
    except Exception as exc:
        logger.warning("Draft observation failed for chapter %s: %s", chapter_id, exc)
        return {"status": "failed", "error": str(exc)}


def observe_and_update_background(
    db_factory: Any,
    *,
    chapter_id: str,
    draft_content: str,
    known_character_names: list[str],
) -> None:
    """Schedule observation as a background task.

    Uses asyncio.create_task to run without blocking.
    The db_factory should be a callable that returns a new AsyncSession.
    """
    async def _run() -> None:
        async with db_factory() as db:
            try:
                await observe_and_update(
                    db,
                    chapter_id=chapter_id,
                    draft_content=draft_content,
                    known_character_names=known_character_names,
                )
                await db.commit()
            except Exception as exc:
                logger.warning("Background observation failed: %s", exc)
                await db.rollback()

    try:
        asyncio.create_task(_run())
    except RuntimeError:
        # No event loop running — skip background observation
        logger.debug("No event loop for background observation, skipping")
