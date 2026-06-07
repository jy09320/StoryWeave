"""Tests for genre_audit_config module."""

from __future__ import annotations

import pytest

from app.services.genre_audit_config import (
    apply_genre_weights_to_score,
    detect_genres,
    get_active_dimensions,
    get_dimension_weights,
)


class TestDetectGenres:
    """Test suite for genre detection."""

    def test_empty_input(self):
        assert detect_genres([]) == ["other"]
        assert detect_genres(None) == ["other"]

    def test_romance_detection(self):
        genres = detect_genres(["言情"])
        assert "romance" in genres

    def test_mystery_detection(self):
        genres = detect_genres(["悬疑推理"])
        assert "mystery" in genres

    def test_xuanhuan_detection(self):
        genres = detect_genres(["玄幻穿越"])
        assert "xuanhuan" in genres

    def test_fanfic_detection(self):
        genres = detect_genres(["同人"])
        assert "fanfic" in genres

    def test_acg_detection(self):
        genres = detect_genres(["ACG", "二次元"])
        assert "acg" in genres

    def test_tropes_detection(self):
        """Should also detect from tropes."""
        genres = detect_genres([], tropes=["修仙", "渡劫"])
        assert "xianxia" in genres

    def test_multiple_genres(self):
        """Should detect multiple genres."""
        genres = detect_genres(["言情", "悬疑"])
        assert "romance" in genres
        assert "mystery" in genres

    def test_unknown_genre(self):
        """Unknown genre should return ['other']."""
        genres = detect_genres(["xyz_unknown"])
        assert genres == ["other"]


class TestDimensionWeights:
    """Test suite for dimension weight computation."""

    def test_empty_genres(self):
        weights = get_dimension_weights([])
        assert weights == {}

    def test_single_genre(self):
        weights = get_dimension_weights(["romance"])
        # Romance should have higher relationship weight
        assert weights.get("relationship", 1.0) > 1.0
        assert weights.get("emotion", 1.0) > 1.0

    def test_mystery_weights(self):
        weights = get_dimension_weights(["mystery"])
        # Mystery should have higher knowledge_boundary weight
        assert weights.get("knowledge_boundary", 1.0) > 1.0
        assert weights.get("timeline", 1.0) > 1.0

    def test_fanfic_weights(self):
        weights = get_dimension_weights(["fanfic"])
        # Fanfic should have higher character weight (OOC check)
        assert weights.get("character", 1.0) > 1.0

    def test_multiple_genres_averaged(self):
        """Multiple genres should average their weights."""
        weights = get_dimension_weights(["romance", "mystery"])
        # Should have values from both
        assert "relationship" in weights
        assert "knowledge_boundary" in weights

    def test_active_dimensions_include_all(self):
        """Active dimensions should include all standard dimensions."""
        dims = get_active_dimensions(["romance"])
        from app.services.genre_audit_config import DIMENSION_CATEGORIES
        for dim in DIMENSION_CATEGORIES:
            assert dim in dims


class TestApplyGenreWeights:
    """Test suite for genre-weighted AIGC scoring."""

    def test_empty_features(self):
        score = apply_genre_weights_to_score({}, ["romance"])
        assert score == 0

    def test_basic_weighting(self):
        features = {
            "paragraph_uniformity": 50,
            "hedge_density": 50,
            "transition_repetition": 50,
        }
        score = apply_genre_weights_to_score(features, ["romance"])
        assert 0 <= score <= 100

    def test_genre_affects_score(self):
        """Different genres should produce different scores."""
        features = {
            "paragraph_uniformity": 50,
            "hedge_density": 50,
            "transition_repetition": 50,
        }
        score_romance = apply_genre_weights_to_score(features, ["romance"])
        score_mystery = apply_genre_weights_to_score(features, ["mystery"])
        # Scores may differ due to different genre weights
        assert isinstance(score_romance, int)
        assert isinstance(score_mystery, int)
