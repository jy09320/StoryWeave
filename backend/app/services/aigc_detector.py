"""AIGC (AI-Generated Content) detection — statistical analysis of text naturalness.

Computes an "AI probability" score (0-100) based on multiple statistical features.
Higher score = more likely AI-generated.

Ported from InkOS packages/core/src/agents/detector.ts

Pure rule-based analysis, no LLM calls.
"""

from __future__ import annotations

import math
import re
from typing import Any

# -- Feature weights for the composite score --
_WEIGHTS = {
    "paragraph_uniformity": 20,    # CV of paragraph lengths
    "hedge_density": 15,           # Filler word density
    "transition_repetition": 15,   # Formulaic transition repetition
    "list_structure": 10,          # List-like consecutive sentences
    "sentence_uniformity": 15,     # CV of sentence lengths
    "vocabulary_diversity": 15,    # Character-level TTR
    "opening_diversity": 10,       # Sentence opening variety
}

# Hedge words (Chinese)
_HEDGE_WORDS = [
    "似乎", "可能", "或许", "大概", "某种程度上", "一定程度上",
    "在某种意义上", "仿佛", "宛如", "不禁",
]

# Transition words (Chinese)
_TRANSITION_WORDS = [
    "然而", "不过", "与此同时", "另一方面",
    "尽管如此", "话虽如此", "但值得注意的是",
]


def _compute_paragraph_uniformity(text: str) -> float:
    """Score 0-100: higher = more uniform (more AI-like)."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) < 3:
        return 0
    lengths = [len(p) for p in paragraphs]
    mean = sum(lengths) / len(lengths)
    if mean <= 0:
        return 0
    variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
    cv = math.sqrt(variance) / mean
    # CV < 0.15 is very uniform (AI-like), CV > 0.5 is natural
    if cv >= 0.5:
        return 0
    if cv <= 0.1:
        return 100
    return max(0, min(100, int((1 - (cv - 0.1) / 0.4) * 100)))


def _compute_hedge_density(text: str) -> float:
    """Score 0-100: higher = more hedge words (more AI-like)."""
    if not text:
        return 0
    total_chars = len(text)
    hedge_count = sum(len(re.findall(re.escape(w), text)) for w in _HEDGE_WORDS)
    density = hedge_count / (total_chars / 1000)
    # density > 5 is very AI-like, density < 1 is natural
    if density <= 1:
        return 0
    if density >= 5:
        return 100
    return max(0, min(100, int((density - 1) / 4 * 100)))


def _compute_transition_repetition(text: str) -> float:
    """Score 0-100: higher = more repeated transitions (more AI-like)."""
    counts: dict[str, int] = {}
    for word in _TRANSITION_WORDS:
        count = len(re.findall(re.escape(word), text))
        if count > 0:
            counts[word] = count
    if not counts:
        return 0
    max_count = max(counts.values())
    # Same transition 5+ times is very AI-like
    if max_count >= 5:
        return 100
    if max_count <= 1:
        return 0
    return max(0, min(100, int((max_count - 1) / 4 * 100)))


def _compute_list_structure(text: str) -> float:
    """Score 0-100: higher = more list-like (more AI-like)."""
    sentences = [s.strip() for s in re.split(r"[。！？\n]", text) if len(s.strip()) > 2]
    if len(sentences) < 3:
        return 0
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
    if max_consecutive >= 5:
        return 100
    if max_consecutive <= 2:
        return 0
    return max(0, min(100, int((max_consecutive - 2) / 3 * 100)))


def _compute_sentence_uniformity(text: str) -> float:
    """Score 0-100: higher = more uniform sentence lengths (more AI-like)."""
    sentences = [s.strip() for s in re.split(r"[。！？\n]", text) if len(s.strip()) > 2]
    if len(sentences) < 5:
        return 0
    lengths = [len(s) for s in sentences]
    mean = sum(lengths) / len(lengths)
    if mean <= 0:
        return 0
    variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
    cv = math.sqrt(variance) / mean
    if cv >= 0.5:
        return 0
    if cv <= 0.15:
        return 100
    return max(0, min(100, int((1 - (cv - 0.15) / 0.35) * 100)))


def _compute_vocabulary_diversity(text: str) -> float:
    """Score 0-100: higher = lower diversity (more AI-like).

    AI text tends to have moderate vocabulary diversity — not too low (repetitive)
    and not too high (creative). We score middle-range diversity as more AI-like.
    """
    chars = re.sub(r"[\s\n\r，。！？、：；""''（）【】《》0-9]", "", text)
    if len(chars) < 100:
        return 0
    unique_ratio = len(set(chars)) / len(chars)
    # Chinese text: unique_ratio typically 0.05-0.15
    # AI text tends to cluster around 0.08-0.12
    # Natural text varies more widely
    if unique_ratio < 0.05 or unique_ratio > 0.15:
        return 0
    # Score higher for middle range
    center = 0.10
    distance = abs(unique_ratio - center)
    if distance >= 0.04:
        return 0
    return max(0, min(100, int((1 - distance / 0.04) * 60)))


def _compute_opening_diversity(text: str) -> float:
    """Score 0-100: higher = less diverse openings (more AI-like)."""
    sentences = [s.strip() for s in re.split(r"[。！？\n]", text) if len(s.strip()) >= 4]
    if len(sentences) < 6:
        return 0
    openings: dict[str, int] = {}
    for s in sentences:
        opening = s[:2]
        openings[opening] = openings.get(opening, 0) + 1
    # Check if any opening dominates
    max_count = max(openings.values())
    dominance = max_count / len(sentences)
    # If one opening is used > 20% of the time, it's suspicious
    if dominance <= 0.1:
        return 0
    if dominance >= 0.3:
        return 100
    return max(0, min(100, int((dominance - 0.1) / 0.2 * 100)))


def analyze(text: str) -> dict[str, Any]:
    """Analyze text for AI-generated content probability.

    Returns:
        {
            "ai_score": int (0-100, higher = more likely AI),
            "verdict": str ("likely_human" | "uncertain" | "likely_ai"),
            "features": dict[str, int],  # per-feature scores
            "summary": str,
        }
    """
    if not text or len(text) < 100:
        return {
            "ai_score": 0,
            "verdict": "uncertain",
            "features": {},
            "summary": "文本过短，无法分析。",
        }

    features = {
        "paragraph_uniformity": _compute_paragraph_uniformity(text),
        "hedge_density": _compute_hedge_density(text),
        "transition_repetition": _compute_transition_repetition(text),
        "list_structure": _compute_list_structure(text),
        "sentence_uniformity": _compute_sentence_uniformity(text),
        "vocabulary_diversity": _compute_vocabulary_diversity(text),
        "opening_diversity": _compute_opening_diversity(text),
    }

    # Weighted average
    total_weight = sum(_WEIGHTS.values())
    weighted_sum = sum(
        features[k] * _WEIGHTS.get(k, 10) for k in features
    )
    ai_score = round(weighted_sum / total_weight) if total_weight > 0 else 0
    ai_score = max(0, min(100, ai_score))

    # Verdict
    if ai_score >= 65:
        verdict = "likely_ai"
    elif ai_score >= 35:
        verdict = "uncertain"
    else:
        verdict = "likely_human"

    # Summary
    top_features = sorted(features.items(), key=lambda x: -x[1])[:3]
    if verdict == "likely_ai":
        summary = f"AI 生成概率较高（{ai_score}/100）。"
    elif verdict == "uncertain":
        summary = f"无法确定（{ai_score}/100）。"
    else:
        summary = f"较大概率为人类撰写（{ai_score}/100）。"

    top_labels = {
        "paragraph_uniformity": "段落等长",
        "hedge_density": "套话密度",
        "transition_repetition": "公式化转折",
        "list_structure": "列表式结构",
        "sentence_uniformity": "句式均匀",
        "vocabulary_diversity": "词汇单一",
        "opening_diversity": "开头重复",
    }
    if top_features and top_features[0][1] > 30:
        labels = [top_labels.get(k, k) for k, v in top_features if v > 30]
        if labels:
            summary += f" 主要特征：{'、'.join(labels)}。"

    return {
        "ai_score": ai_score,
        "verdict": verdict,
        "features": features,
        "summary": summary,
    }
