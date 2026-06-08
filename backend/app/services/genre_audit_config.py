"""Genre-aware audit configuration — adjust checker dimensions by genre.

Ported from InkOS GenreProfile.auditDimensions

Different genres need different quality checks:
- Romance: emphasize relationship dynamics, emotional expression
- Mystery/Thriller: emphasize knowledge boundary, timeline consistency
- Fantasy/Wuxia: emphasize power scaling, world rule compliance
- ACG/Fanfic: emphasize character fidelity (OOC check)
- Horror: emphasize atmosphere, tension management
"""

from __future__ import annotations

from typing import Any

# Dimension categories that can be weighted
DIMENSION_CATEGORIES = [
    "timeline",           # 时间线一致性
    "character",          # 角色一致性
    "world_rule",         # 世界规则
    "knowledge_boundary", # 知识边界
    "open_loop",          # 伏笔推进
    "style",              # 文风/表达
    "ai_tell",            # AI 痕迹
    "relationship",       # 关系动态
    "emotion",            # 情感弧线
    "atmosphere",         # 氛围/张力
    "pacing",             # 节奏
]

# Genre → dimension weights (1.0 = normal, >1.0 = stricter, <1.0 = relaxed)
_GENRE_WEIGHTS: dict[str, dict[str, float]] = {
    # 言情 / Romance
    "romance": {
        "relationship": 1.5,
        "emotion": 1.5,
        "character": 1.3,
        "knowledge_boundary": 0.7,
        "world_rule": 0.7,
        "atmosphere": 1.2,
    },
    # 悬疑 / Mystery
    "mystery": {
        "knowledge_boundary": 1.5,
        "timeline": 1.5,
        "open_loop": 1.3,
        "relationship": 0.8,
        "emotion": 0.8,
    },
    # 推理 / Detective
    "detective": {
        "knowledge_boundary": 1.5,
        "timeline": 1.5,
        "open_loop": 1.3,
        "character": 1.2,
    },
    # 惊悚 / Thriller
    "thriller": {
        "atmosphere": 1.5,
        "pacing": 1.3,
        "timeline": 1.3,
        "knowledge_boundary": 1.3,
    },
    # 玄幻 / Xuanhuan
    "xuanhuan": {
        "world_rule": 1.5,
        "character": 1.2,
        "timeline": 1.0,
        "relationship": 0.8,
    },
    # 仙侠 / Xianxia
    "xianxia": {
        "world_rule": 1.5,
        "character": 1.2,
        "timeline": 1.0,
    },
    # 都市 / Urban
    "urban": {
        "character": 1.3,
        "relationship": 1.2,
        "timeline": 1.0,
        "world_rule": 0.8,
    },
    # 科幻 / Sci-fi
    "scifi": {
        "world_rule": 1.5,
        "timeline": 1.3,
        "knowledge_boundary": 1.2,
        "relationship": 0.8,
    },
    # 恐怖 / Horror
    "horror": {
        "atmosphere": 1.5,
        "pacing": 1.3,
        "emotion": 1.2,
        "relationship": 0.8,
        "world_rule": 0.8,
    },
    # 同人 / Fanfic
    "fanfic": {
        "character": 1.5,  # OOC check is critical
        "world_rule": 1.3,
        "relationship": 1.3,
        "knowledge_boundary": 1.2,
    },
    # ACG
    "acg": {
        "character": 1.5,
        "world_rule": 1.3,
        "relationship": 1.2,
        "atmosphere": 1.1,
    },
    # 历史 / Historical
    "historical": {
        "timeline": 1.5,
        "world_rule": 1.3,
        "knowledge_boundary": 1.3,
        "character": 1.2,
    },
    # 武侠 / Wuxia
    "wuxia": {
        "world_rule": 1.4,
        "character": 1.3,
        "atmosphere": 1.2,
        "relationship": 0.9,
    },
}

# Keyword → genre mapping for auto-detection
_GENRE_KEYWORDS: dict[str, list[str]] = {
    "romance": ["言情", "恋爱", "爱情", "甜宠", "虐恋", "婚后", "总裁"],
    "mystery": ["悬疑", "推理", "探案", "破案", "侦探", "解密"],
    "detective": ["推理", "侦探", "探案", "破案", "犯罪"],
    "thriller": ["惊悚", "恐怖", "灵异", "诡异", "诡异"],
    "xuanhuan": ["玄幻", "异界", "穿越", "系统", "升级"],
    "xianxia": ["仙侠", "修仙", "修真", "渡劫", "飞升"],
    "urban": ["都市", "现代", "职场", "校园", "娱乐圈"],
    "scifi": ["科幻", "末日", "废土", "机甲", "星际", "太空"],
    "horror": ["恐怖", "灵异", "鬼怪", "惊悚"],
    "fanfic": ["同人", "二创", "衍生", "原作"],
    "acg": ["ACG", "动漫", "游戏", "二次元", "轻小说"],
    "historical": ["历史", "古代", "架空历史", "宫斗", "权谋"],
    "wuxia": ["武侠", "江湖", "门派", "武林"],
}


def detect_genres(genres: list[str] | None, tropes: list[str] | None = None) -> list[str]:
    """Detect genre IDs from genre/trope strings."""
    if not genres and not tropes:
        return ["other"]

    all_text = " ".join(genres or []) + " " + " ".join(tropes or [])
    detected: list[str] = []
    for genre_id, keywords in _GENRE_KEYWORDS.items():
        if any(kw in all_text for kw in keywords):
            detected.append(genre_id)
    return detected or ["other"]


def get_dimension_weights(genres: list[str]) -> dict[str, float]:
    """Get merged dimension weights for the given genres.

    When multiple genres match, weights are averaged.
    """
    if not genres:
        return {}

    # Collect weights from all matching genres
    merged: dict[str, list[float]] = {}
    for genre in genres:
        weights = _GENRE_WEIGHTS.get(genre, {})
        for dim, weight in weights.items():
            merged.setdefault(dim, []).append(weight)

    # Average
    return {dim: sum(vals) / len(vals) for dim, vals in merged.items()}


def get_active_dimensions(genres: list[str]) -> dict[str, float]:
    """Get the active dimension set with weights for the given genres.

    Returns a dict of dimension → weight. Dimensions not in the dict
    use the default weight of 1.0.
    """
    weights = get_dimension_weights(genres)
    # Ensure all standard dimensions are present with default weight
    for dim in DIMENSION_CATEGORIES:
        if dim not in weights:
            weights[dim] = 1.0
    return weights


def get_genre_profile(genres: list[str]) -> "GenreProfile | None":
    """Load the first matching genre profile from the genre_profiles module."""
    from app.services.genre_profiles.base import load_profile

    for genre in genres:
        profile = load_profile(genre)
        if profile:
            return profile
    return None


def apply_genre_weights_to_score(
    features: dict[str, int],
    genres: list[str],
) -> int:
    """Apply genre weights to an AIGC score.

    Some features matter more or less depending on genre.
    For example, romance tolerates more formulaic transitions.
    """
    weights = get_dimension_weights(genres)

    # Map AIGC features to dimension categories
    feature_to_dimension = {
        "paragraph_uniformity": "style",
        "hedge_density": "ai_tell",
        "transition_repetition": "style",
        "list_structure": "ai_tell",
        "sentence_uniformity": "style",
        "vocabulary_diversity": "ai_tell",
        "opening_diversity": "style",
    }

    weighted_sum = 0
    total_weight = 0
    for feature, value in features.items():
        dim = feature_to_dimension.get(feature, "style")
        weight = weights.get(dim, 1.0)
        weighted_sum += value * weight
        total_weight += weight

    return round(weighted_sum / total_weight) if total_weight > 0 else 0
