"""Post-write surface normalizer — cleans AI artifacts from generated text.

Ported from InkOS normalizePostWriteSurface().
Pure string cleanup, no LLM calls.
"""

from __future__ import annotations

import re


# Patterns that indicate LLM meta-commentary leaking into prose
_META_LINE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\[(?:polisher|writer|reviser|editor|checker)[\s-]?note\]", re.IGNORECASE),
    re.compile(r"^【(?:润色|写作|修订|编辑|检查)(?:者|器)?(?:备注|说明|注释)?】"),
    re.compile(r"^(?:Here is|Here's|Below is|I've revised|I've rewritten)", re.IGNORECASE),
    re.compile(r"^(?:以下是|这是我|我已经|修改如下|改写如下)"),
]

# Em-dash normalization (Chinese prose should use ， not ——)
_EM_DASH_PATTERN = re.compile(r"——+")

# Consecutive blank lines (> 2 newlines in a row)
_MULTI_BLANK = re.compile(r"\n{3,}")


def normalize(content: str) -> str:
    """Clean AI artifacts from generated text.

    Operations:
    1. Strip meta-commentary lines (LLM leaking notes)
    2. Normalize em-dashes to commas for Chinese text
    3. Strip leading/trailing whitespace per paragraph
    4. Collapse consecutive blank lines
    """
    if not content:
        return content

    lines = content.split("\n")
    cleaned_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        # Skip meta-commentary lines
        if any(pat.match(stripped) for pat in _META_LINE_PATTERNS):
            continue
        cleaned_lines.append(stripped)

    result = "\n".join(cleaned_lines)

    # Normalize em-dashes (Chinese convention: use ， or 直接衔接)
    result = _EM_DASH_PATTERN.sub("，", result)

    # Collapse multiple blank lines to max 2 newlines
    result = _MULTI_BLANK.sub("\n\n", result)

    return result.strip()
