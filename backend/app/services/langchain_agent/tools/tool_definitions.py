"""LangChain tool definitions for the conversational asset agent.

Tools are created via a factory so that db and project can be injected
as closures without polluting the tool signatures (LLM only sees the
documented parameters).
"""
from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING, Any

from langchain_core.tools import tool

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.project import Project

logger = logging.getLogger(__name__)


def make_asset_tools(*, db: "AsyncSession", project: "Project") -> list[Any]:
    """Return the four asset tools with db/project captured in closures."""
    owner_id = getattr(project, "owner_id", None)

    @tool
    async def query_world_setting() -> str:
        """查询当前项目的世界观设定信息。当需要了解项目现有世界观内容时调用此工具。"""
        from app.services.langchain_agent.tools.world_setting_tools import get_world_setting_context
        ctx = await get_world_setting_context(db=db, project=project)
        return json.dumps(ctx, ensure_ascii=False)

    @tool
    async def query_characters() -> str:
        """查询当前项目已绑定的角色列表。当需要了解项目现有角色信息时调用此工具。"""
        from app.services.langchain_agent.tools.character_tools import get_character_context
        ctx = await get_character_context(db=db, project=project)
        return json.dumps(ctx, ensure_ascii=False)

    @tool
    async def draft_world_setting_update(message: str, command: str = "", guidance: str = "") -> str:
        """根据用户的描述或资料，生成世界观设定的修改建议（draft）。
        返回的是建议内容，不会直接写入数据库，需要用户确认后才会生效。
        当用户提供了世界观相关资料、明确要求更新世界观设定，或对话中需要生成具体世界观建议时调用此工具。

        Args:
            message: 用户的主要描述或请求内容
            command: 具体指令，例如"补全规则"、"完善势力"（可为空）
            guidance: 额外约束，例如"保持奇幻风格"（可为空）
        """
        from app.services.langchain_agent.tools.world_setting_tools import (
            get_world_setting_context,
            propose_world_setting_patch,
        )
        context = await get_world_setting_context(db=db, project=project)
        patch_raw, notes, applied_sources = await propose_world_setting_patch(
            db=db,
            project=project,
            owner_id=owner_id or "",
            context=context,
            source_text=None,
            command=command or None,
            message=message,
            guidance=guidance or None,
        )
        result = {
            "patch": patch_raw,
            "notes": notes,
            "applied_sources": applied_sources,
        }
        return json.dumps(result, ensure_ascii=False)

    @tool
    async def draft_character_actions(message: str, command: str = "", guidance: str = "") -> str:
        """根据用户的描述或资料，生成角色创建/更新的建议动作列表（draft）。
        返回的是建议内容，不会直接写入数据库，需要用户确认后才会生效。
        当用户提供了角色相关资料、明确要求创建或更新角色，或对话中需要生成具体角色建议时调用此工具。

        Args:
            message: 用户的主要描述或角色信息
            command: 具体指令，例如"创建主角"、"补全背景"（可为空）
            guidance: 额外约束，例如"风格偏阴暗"（可为空）
        """
        from app.services.langchain_agent.tools.character_tools import (
            get_character_context,
            propose_character_patch,
        )
        context = await get_character_context(db=db, project=project)
        actions_raw, notes = await propose_character_patch(
            db=db,
            project=project,
            owner_id=owner_id or "",
            context=context,
            source_text=None,
            command=command or None,
            message=message,
            guidance=guidance or None,
        )
        result = {
            "actions": actions_raw,
            "notes": notes,
        }
        return json.dumps(result, ensure_ascii=False)

    return [query_world_setting, query_characters, draft_world_setting_update, draft_character_actions]


def make_unified_tools(*, db: "AsyncSession", project: "Project") -> list[Any]:
    """Create tools for the unified AI assistant.

    Includes all asset tools plus story_qa and generate_chapter_outline.
    """
    from app.services.ai_service import ai_service

    asset_tools = make_asset_tools(db=db, project=project)

    @tool
    async def story_qa(question: str) -> str:
        """回答关于故事内容的问题。当用户询问角色、剧情、世界观相关问题时使用。

        Args:
            question: 用户的问题
        """
        result = await ai_service.story_qa(
            db,
            project_id=project.id,
            question=question,
        )
        return json.dumps(result, ensure_ascii=False)

    @tool
    async def generate_chapter_outline(
        topic: str,
        chapter_count: int = 5,
        style: str = "detailed",
    ) -> str:
        """根据用户描述的主题/剧情方向，生成章节标题和简要大纲。

        当用户要求生成章节标题、大纲、剧情规划时使用。

        Args:
            topic: 故事主题或剧情方向描述
            chapter_count: 期望的章节数量，默认5章
            style: 大纲风格，"detailed"（详细）或"brief"（简要）
        """
        prompt = f"""你是一个小说大纲规划专家。请根据以下信息生成章节大纲。

项目标题：{getattr(project, 'title', '未命名')}
主题/方向：{topic}
章节数量：{chapter_count}章
大纲风格：{'详细（每章包含摘要和关键事件）' if style == 'detailed' else '简要（仅标题和一句话摘要）'}

请以 JSON 格式返回：
{{
  "chapters": [
    {{"title": "章节标题", "summary": "章节摘要", "key_events": ["事件1", "事件2"]}}
  ]
}}

只返回 JSON，不要有其他文字。"""

        result = await ai_service.generate_text(
            db,
            instruction="你是一个小说大纲规划专家。",
            text=prompt,
            model_provider=None,
            model_id=None,
            temperature=0.8,
            max_tokens=2000,
            owner_id=None,
        )

        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            match = re.search(r'\{[\s\S]*\}', result)
            if match:
                try:
                    parsed = json.loads(match.group())
                except json.JSONDecodeError:
                    parsed = {"chapters": [], "notes": ["无法解析大纲结果"]}
            else:
                parsed = {"chapters": [], "notes": ["无法解析大纲结果"]}

        return json.dumps(parsed, ensure_ascii=False)

    return asset_tools + [story_qa, generate_chapter_outline]
