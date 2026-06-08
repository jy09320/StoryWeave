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
        assert "generate_chapter_outline" in tool_names


class TestChapterOutlineTool:
    """Test the generate_chapter_outline tool."""

    @pytest.fixture
    def mock_db(self):
        return AsyncMock()

    @pytest.fixture
    def mock_project(self):
        project = MagicMock()
        project.id = "test-project-id"
        project.title = "测试小说"
        return project

    @pytest.mark.asyncio
    async def test_chapter_outline_tool_exists(self, mock_db, mock_project):
        """make_unified_tools should include generate_chapter_outline tool."""
        tools = make_unified_tools(db=mock_db, project=mock_project)
        tool_names = [t.name for t in tools]
        assert "generate_chapter_outline" in tool_names

    @pytest.mark.asyncio
    async def test_chapter_outline_returns_json(self, mock_db, mock_project):
        """generate_chapter_outline should return JSON with chapters list."""
        with patch("app.services.ai_service.ai_service") as mock_ai:
            mock_ai.generate_text = AsyncMock(return_value=json.dumps({
                "chapters": [
                    {"title": "第一章：开端", "summary": "主角登场", "key_events": ["穿越"]},
                    {"title": "第二章：觉醒", "summary": "发现能力", "key_events": ["获得系统"]},
                ]
            }, ensure_ascii=False))
            tools = make_unified_tools(db=mock_db, project=mock_project)
            outline_tool = next(t for t in tools if t.name == "generate_chapter_outline")
            result = await outline_tool.ainvoke({
                "topic": "一个穿越到修仙世界的故事",
                "chapter_count": 2,
            })
            parsed = json.loads(result)
            assert "chapters" in parsed
            assert len(parsed["chapters"]) == 2
            assert "title" in parsed["chapters"][0]

    @pytest.mark.asyncio
    async def test_chapter_outline_handles_invalid_json(self, mock_db, mock_project):
        """generate_chapter_outline should handle non-JSON LLM output gracefully."""
        with patch("app.services.ai_service.ai_service") as mock_ai:
            mock_ai.generate_text = AsyncMock(return_value="这是第一章的标题\n这是第二章的标题")
            tools = make_unified_tools(db=mock_db, project=mock_project)
            outline_tool = next(t for t in tools if t.name == "generate_chapter_outline")
            result = await outline_tool.ainvoke({"topic": "测试"})
            parsed = json.loads(result)
            assert "chapters" in parsed
            assert parsed["chapters"] == []
            assert len(parsed.get("notes", [])) > 0


class TestUnifiedGraph:
    """Test the unified agent graph construction."""

    def test_build_unified_graph_exists(self):
        """build_unified_graph should be importable."""
        from app.services.langchain_agent.graph import build_unified_graph
        assert callable(build_unified_graph)

    def test_unified_graph_has_system_prompt(self):
        """Unified graph should use a system prompt that mentions all tools."""
        from app.services.langchain_agent.graph import UNIFIED_SYSTEM_PROMPT
        assert "draft_character_actions" in UNIFIED_SYSTEM_PROMPT
        assert "draft_world_setting_update" in UNIFIED_SYSTEM_PROMPT
        assert "story_qa" in UNIFIED_SYSTEM_PROMPT
        assert "generate_chapter_outline" in UNIFIED_SYSTEM_PROMPT
        assert "query_characters" in UNIFIED_SYSTEM_PROMPT
        assert "query_world_setting" in UNIFIED_SYSTEM_PROMPT

    def test_build_unified_graph_returns_compiled_graph(self):
        """build_unified_graph should return a compiled graph object."""
        from langchain_core.tools import tool
        from app.services.langchain_agent.graph import build_unified_graph

        @tool
        def dummy_tool(query: str) -> str:
            """A dummy tool for testing."""
            return query

        mock_llm = MagicMock()
        mock_llm.bind_tools.return_value = MagicMock()
        graph = build_unified_graph(tools=[dummy_tool], llm=mock_llm)
        assert graph is not None
        assert hasattr(graph, "ainvoke")


class TestUnifiedAssistantAPI:
    """Test the unified assistant API endpoint."""

    def test_unified_chat_endpoint_exists(self):
        """The unified chat endpoint should be registered."""
        from app.api.routes.project_asset_ai import router
        routes = [r.path for r in router.routes]
        assert any("ai-assistant/chat" in r for r in routes)

    def test_apply_chapters_endpoint_exists(self):
        """The apply-chapters endpoint should be registered."""
        from app.api.routes.project_asset_ai import router
        routes = [r.path for r in router.routes]
        assert any("apply-chapters" in r for r in routes)
