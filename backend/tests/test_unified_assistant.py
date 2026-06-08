"""Tests for unified AI assistant tools."""
from __future__ import annotations

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.langchain_agent.tools.tool_definitions import make_unified_tools


class TestStoryQATool:
    """Test the story_qa tool."""

    @pytest.fixture
    def mock_db(self):
        return AsyncMock()

    @pytest.fixture
    def mock_project(self):
        project = MagicMock()
        project.id = "test-project-id"
        return project

    @pytest.mark.asyncio
    async def test_story_qa_tool_exists(self, mock_db, mock_project):
        """make_unified_tools should include story_qa tool."""
        tools = make_unified_tools(db=mock_db, project=mock_project)
        tool_names = [t.name for t in tools]
        assert "story_qa" in tool_names

    @pytest.mark.asyncio
    async def test_story_qa_returns_json(self, mock_db, mock_project):
        """story_qa tool should return JSON with answer, sources, query_terms."""
        with patch("app.services.ai_service.ai_service") as mock_ai:
            mock_ai.story_qa = AsyncMock(return_value={
                "answer": "主角在第3章出场。",
                "sources": [{"type": "chapter", "label": "第3章", "excerpt": "..."}],
                "query_terms": ["主角", "出场"],
            })
            tools = make_unified_tools(db=mock_db, project=mock_project)
            story_qa_tool = next(t for t in tools if t.name == "story_qa")
            result = await story_qa_tool.ainvoke({"question": "主角第一次出场在哪一章？"})
            parsed = json.loads(result)
            assert "answer" in parsed
            assert "sources" in parsed
            assert "query_terms" in parsed

    @pytest.mark.asyncio
    async def test_make_unified_tools_includes_asset_tools(self, mock_db, mock_project):
        """make_unified_tools should include all asset tools plus story_qa."""
        tools = make_unified_tools(db=mock_db, project=mock_project)
        tool_names = {t.name for t in tools}
        assert "query_world_setting" in tool_names
        assert "query_characters" in tool_names
        assert "draft_world_setting_update" in tool_names
        assert "draft_character_actions" in tool_names
        assert "story_qa" in tool_names
