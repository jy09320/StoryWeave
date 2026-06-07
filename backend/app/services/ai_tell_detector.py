"""Structural AI-tell detection — pure rule-based analysis (no LLM).

Detects patterns common in AI-generated Chinese text:
- Paragraph length uniformity (low variance CV < 0.15)
- Hedge/filler word density (> 3 per 1k chars)
- Formulaic transition repetition (same word >= 3 times)
- List-like structure (>= 3 consecutive sentences with same 2-char prefix)

Ported from InkOS packages/core/src/agents/ai-tells.ts
"""

from __future__ import annotations

import math
import re
from typing import Any

# -- Hedge / filler words --
_HEDGE_WORDS_ZH: list[str] = [
    "似乎", "可能", "或许", "大概",
    "某种程度上", "一定程度上", "在某种意义上",
]

# Additional AI-marker hedges commonly seen in Chinese AI output
_EXTRA_HEDGE_WORDS: list[str] = [
    "仿佛", "宛如", "不禁",
]

# -- Formulaic transition words --
_TRANSITION_WORDS_ZH: list[str] = [
    "然而", "不过", "与此同时", "另一方面",
    "尽管如此", "话虽如此", "但值得注意的是",
]

# Sentence split pattern for Chinese prose
_SENTENCE_SPLIT = re.compile(r"[。！？\n]")

# Paragraph split pattern
_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


def analyze(content: str) -> list[dict[str, Any]]:
    """Analyze text for structural AI-tell patterns.

    Returns a list of issue dicts with keys:
      severity: "warning" | "info"
      category: str
      description: str
      suggestion: str
    """
    if not content or len(content) < 50:
        return []

    issues: list[dict[str, Any]] = []

    # -- Dim 20: Paragraph length uniformity --
    paragraphs = [
        p.strip()
        for p in _PARAGRAPH_SPLIT.split(content)
        if p.strip()
    ]
    if len(paragraphs) >= 3:
        lengths = [len(p) for p in paragraphs]
        mean = sum(lengths) / len(lengths)
        if mean > 0:
            variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
            std_dev = math.sqrt(variance)
            cv = std_dev / mean
            if cv < 0.15:
                issues.append({
                    "severity": "warning",
                    "category": "段落等长",
                    "description": (
                        f"段落长度变异系数仅{cv:.3f}（阈值<0.15），"
                        "段落长度过于均匀，呈现AI生成特征"
                    ),
                    "suggestion": "增加段落长度差异：短段落用于节奏加速或冲击，长段落用于沉浸描写",
                })

    # -- Dim 21: Hedge word density --
    total_chars = len(content)
    if total_chars > 0:
        all_hedges = _HEDGE_WORDS_ZH + _EXTRA_HEDGE_WORDS
        hedge_count = sum(
            len(re.findall(re.escape(word), content))
            for word in all_hedges
        )
        hedge_density = hedge_count / (total_chars / 1000)
        if hedge_density > 3:
            issues.append({
                "severity": "warning",
                "category": "套话密度",
                "description": (
                    f"套话词（似乎/可能/仿佛等）密度为{hedge_density:.1f}次/千字"
                    "（阈值>3），语气过于模糊犹豫"
                ),
                "suggestion": "用确定性叙述替代模糊表达：去掉「似乎」直接描述状态，用具体细节替代「可能」",
            })

    # -- Dim 22: Formulaic transition repetition --
    transition_counts: dict[str, int] = {}
    for word in _TRANSITION_WORDS_ZH:
        count = len(re.findall(re.escape(word), content))
        if count > 0:
            transition_counts[word] = count
    repeated = [(w, c) for w, c in transition_counts.items() if c >= 3]
    if repeated:
        detail = "、".join(f'"{w}"×{c}' for w, c in repeated)
        issues.append({
            "severity": "warning",
            "category": "公式化转折",
            "description": f"转折词重复使用：{detail}。同一转折模式≥3次暴露AI生成痕迹",
            "suggestion": "用情节自然转折替代转折词，或换用不同的过渡手法（动作切入、时间跳跃、视角切换）",
        })

    # -- Dim 23: List-like structure (consecutive same-prefix sentences) --
    sentences = [
        s.strip()
        for s in _SENTENCE_SPLIT.split(content)
        if len(s.strip()) > 2
    ]
    if len(sentences) >= 3:
        consecutive = 1
        max_consecutive = 1
        for i in range(1, len(sentences)):
            prev_prefix = sentences[i - 1][:2]
            curr_prefix = sentences[i][:2]
            if prev_prefix == curr_prefix:
                consecutive += 1
                max_consecutive = max(max_consecutive, consecutive)
            else:
                consecutive = 1
        if max_consecutive >= 3:
            issues.append({
                "severity": "info",
                "category": "列表式结构",
                "description": (
                    f"检测到{max_consecutive}句连续以相同开头的句子，"
                    "呈现列表式AI生成结构"
                ),
                "suggestion": "变换句式开头：用不同主语、时间词、动作词开头，打破列表感",
            })

    return issues
