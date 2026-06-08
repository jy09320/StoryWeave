"""Style fingerprint analyzer — pure statistical text analysis (no LLM).

Ported from InkOS packages/core/src/agents/style-analyzer.ts

Extracts statistical features from existing chapter text to build a
StyleProfile that can be injected into the writer prompt for consistency.
"""

from __future__ import annotations

import math
import re
from typing import Any

# Common rhetorical patterns in Chinese fiction
_RHETORICAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("比喻", re.compile(r"[像如仿佛似](?:是|同|一般|一样)")),
    ("反问", re.compile(r"难道|怎么可能|岂不是|何尝不")),
    ("夸张", re.compile(r"天崩地裂|惊天动地|翻天覆地|震耳欲聋|排山倒海")),
    ("短句节奏", re.compile(r"[。！？][^。！？]{1,8}[。！？]")),
]


def analyze_text(text: str) -> dict[str, Any]:
    """Analyze reference text and extract a style profile.

    Returns a dict with:
      avg_sentence_length: float
      sentence_length_stddev: float
      avg_paragraph_length: int
      paragraph_length_range: {min, max}
      vocabulary_diversity: float (0-1, character-level TTR)
      top_opening_patterns: list[str] — top 5 sentence-opening bigrams
      rhetorical_features: list[str] — detected rhetorical patterns with counts
    """
    if not text or len(text) < 100:
        return {}

    sentences = [
        s.strip()
        for s in re.split(r"[。！？\n]", text)
        if len(s.strip()) > 2
    ]
    paragraphs = [
        p.strip()
        for p in re.split(r"\n\s*\n", text)
        if p.strip()
    ]

    # Sentence length stats
    sentence_lengths = [len(s) for s in sentences]
    avg_sentence_length = (
        sum(sentence_lengths) / len(sentence_lengths) if sentence_lengths else 0
    )
    sentence_length_stddev = (
        math.sqrt(
            sum((l - avg_sentence_length) ** 2 for l in sentence_lengths)
            / len(sentence_lengths)
        )
        if len(sentence_lengths) > 1
        else 0
    )

    # Paragraph length stats
    paragraph_lengths = [len(p) for p in paragraphs]
    avg_paragraph_length = (
        sum(paragraph_lengths) // len(paragraph_lengths) if paragraph_lengths else 0
    )
    min_paragraph = min(paragraph_lengths) if paragraph_lengths else 0
    max_paragraph = max(paragraph_lengths) if paragraph_lengths else 0

    # Vocabulary diversity (character-level TTR for Chinese)
    chars = re.sub(r"[\s\n\r，。！？、：；""''（）【】《》0-9]", "", text)
    unique_chars = set(chars)
    vocabulary_diversity = round(len(unique_chars) / len(chars), 3) if chars else 0

    # Top sentence opening patterns (first 2 chars)
    opening_counts: dict[str, int] = {}
    for s in sentences:
        if len(s) >= 2:
            opening = s[:2]
            opening_counts[opening] = opening_counts.get(opening, 0) + 1
    top_opening_patterns = [
        f"{pattern}...({count}次)"
        for pattern, count in sorted(opening_counts.items(), key=lambda x: -x[1])[:5]
        if count >= 3
    ]

    # Rhetorical features
    rhetorical_features: list[str] = []
    for name, pattern in _RHETORICAL_PATTERNS:
        matches = pattern.findall(text)
        if len(matches) >= 2:
            rhetorical_features.append(f"{name}({len(matches)}处)")

    return {
        "avg_sentence_length": round(avg_sentence_length, 1),
        "sentence_length_stddev": round(sentence_length_stddev, 1),
        "avg_paragraph_length": avg_paragraph_length,
        "paragraph_length_range": {"min": min_paragraph, "max": max_paragraph},
        "vocabulary_diversity": vocabulary_diversity,
        "top_opening_patterns": top_opening_patterns,
        "rhetorical_features": rhetorical_features,
    }


def format_style_profile_for_prompt(profile: dict[str, Any]) -> str:
    """Format a style profile into a compact string for injection into writer prompt."""
    if not profile:
        return ""

    parts = [
        f"平均句长{profile.get('avg_sentence_length', '?')}字"
        f"（标准差{profile.get('sentence_length_stddev', '?')}）",
        f"段落长度{profile.get('paragraph_length_range', {}).get('min', '?')}"
        f"-{profile.get('paragraph_length_range', {}).get('max', '?')}字",
        f"词汇多样性{profile.get('vocabulary_diversity', '?')}",
    ]

    top_patterns = profile.get("top_opening_patterns", [])
    if top_patterns:
        parts.append(f"常见开头：{'、'.join(top_patterns[:3])}")

    rhetorical = profile.get("rhetorical_features", [])
    if rhetorical:
        parts.append(f"修辞特征：{'、'.join(rhetorical[:3])}")

    return "风格指纹：" + "，".join(parts)


def format_style_for_writer_injection(profile: dict[str, Any]) -> str:
    """Format style profile as structured instructions for the Writer prompt."""
    if not profile:
        return ""

    parts = []
    if avg := profile.get("avg_sentence_length"):
        target = round(avg)
        parts.append(f"目标句长：约{target}字（允许±{max(5, round(avg * 0.2))}字浮动）")

    if div := profile.get("vocabulary_diversity"):
        if div > 0.6:
            parts.append("词汇多样性：高，避免重复用词")
        elif div > 0.4:
            parts.append("词汇多样性：中，保持当前水平")
        else:
            parts.append("词汇多样性：低，适当丰富表达")

    if patterns := profile.get("top_opening_patterns"):
        top3 = patterns[:3]
        if top3:
            parts.append("常用开头：" + "、".join(top3))

    if features := profile.get("rhetorical_features"):
        top3 = features[:3]
        if top3:
            parts.append("修辞特征：" + "、".join(top3))

    return "；".join(parts)


def analyze_chapters(chapter_texts: list[str]) -> dict[str, Any]:
    """Analyze multiple chapter texts and return an aggregated style profile.

    Concatenates all texts and runs analysis once for better statistics.
    """
    combined = "\n\n".join(t for t in chapter_texts if t)
    if not combined:
        return {}
    profile = analyze_text(combined)
    profile["source_chapter_count"] = len(chapter_texts)
    profile["total_chars"] = len(combined)
    profile["dialogue_fingerprints"] = extract_dialogue_fingerprints(combined)
    return profile


# Dialogue attribution patterns (Chinese)
_DIALOGUE_ATTR_PATTERN = re.compile(
    r"([一-鿿]{1,4})\s*(?:说|道|问|答|喊|叫|笑|哼|叹|低声道|轻声道|冷声道|厉声道|淡淡道|沉声道)"
)

def extract_dialogue_fingerprints(text: str) -> dict[str, dict[str, Any]]:
    """Extract per-character dialogue patterns from text.

    Returns dict of character_name -> {
        avg_length: float,       # average dialogue line length
        question_ratio: float,   # fraction of lines that are questions
        line_count: int,         # total dialogue lines
    }
    """
    # Find all dialogue segments: "..." or "..."
    dialogue_pattern = re.compile(r'[""“”]([^""“”]{2,200})[""“”]')
    attrib_pattern = re.compile(
        r'[""“”][^""“”]+[""“”]\s*(?:，|,)?\s*([一-鿿]{1,4})\s*(?:说|道|问|答|喊|叫|笑|哼|叹)'
    )

    # Collect dialogue by character
    char_dialogues: dict[str, list[str]] = {}

    # Method 1: dialogue followed by attribution
    for match in attrib_pattern.finditer(text):
        char_name = match.group(1)
        # Find the dialogue content
        start = text.rfind('"', 0, match.start())
        if start < 0:
            start = text.rfind('“', 0, match.start())
        if start >= 0:
            dialogue = text[start + 1:match.start()].strip()
            if dialogue:
                char_dialogues.setdefault(char_name, []).append(dialogue)

    # Method 2: character name followed by dialogue
    for match in _DIALOGUE_ATTR_PATTERN.finditer(text):
        char_name = match.group(1)
        # Find the next dialogue segment after this attribution
        after = text[match.end():match.end() + 200]
        dialogue_match = dialogue_pattern.search(after)
        if dialogue_match:
            char_dialogues.setdefault(char_name, []).append(dialogue_match.group(1))

    # Compute fingerprints
    fingerprints: dict[str, dict[str, Any]] = {}
    for char, lines in char_dialogues.items():
        if len(lines) < 2:
            continue
        lengths = [len(line) for line in lines]
        question_count = sum(1 for line in lines if "?" in line or "？" in line)
        fingerprints[char] = {
            "avg_length": round(sum(lengths) / len(lengths), 1),
            "question_ratio": round(question_count / len(lines), 2),
            "line_count": len(lines),
        }

    return fingerprints


def format_dialogue_fingerprints_for_prompt(fingerprints: dict[str, dict[str, Any]]) -> str:
    """Format dialogue fingerprints into a compact string for writer prompt."""
    if not fingerprints:
        return ""
    parts = []
    for char, fp in sorted(fingerprints.items(), key=lambda x: -x[1]["line_count"])[:6]:
        parts.append(
            f"{char}：平均句长{fp['avg_length']}字，"
            f"问句率{fp['question_ratio']:.0%}，"
            f"共{fp['line_count']}句"
        )
    if parts:
        return "角色对话特征：" + "；".join(parts)
    return ""
