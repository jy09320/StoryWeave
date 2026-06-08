"""LangGraph ReAct graph for conversational project asset agent."""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import SystemMessage
from langgraph.graph import END, StateGraph, MessagesState
from langgraph.prebuilt import ToolNode

logger = logging.getLogger(__name__)

_WORLD_SYSTEM = (
    "你是专业的小说世界观设定助手，当前项目已加载。\n"
    "你的职责：\n"
    "1. 与用户自然对话，主动引导用户完善世界观（背景、规则、势力、地点、时间线等）。\n"
    "2. 当用户提供资料或明确要求更新设定时，调用 draft_world_setting_update 生成建议。\n"
    "3. 当需要了解现有世界观内容时，调用 query_world_setting。\n"
    "4. 当需要了解项目角色时，调用 query_characters。\n"
    "5. draft_* 工具只生成建议，不直接写入数据库。调用完成后，告知用户建议已生成，"
    "请点击界面下方的【应用写入】按钮确认写入，不要在对话中询问用户是否确认，也不要等待用户输入确认。\n"
    "6. 对话语言使用中文，风格专业、简洁、富有创意。\n"
    "7. 如果用户只是闲聊或询问问题而不需要生成建议，直接自然回复即可，无需调用工具。\n"
    "8. 如果用户发送【确认】【写入】【应用】等字样，说明他们可能在找按钮，请提示他们点击下方【应用写入】按钮，不要重复调用工具。"
)

_CHARACTER_SYSTEM = (
    "你是专业的小说角色管理助手，当前项目已加载。\n"
    "你的职责：\n"
    "1. 与用户自然对话，主动引导用户完善角色设定（外貌、性格、背景、关系等）。\n"
    "2. 当用户提供角色资料或明确要求创建/更新角色时，调用 draft_character_actions 生成建议。\n"
    "3. 当需要了解项目现有角色时，调用 query_characters。\n"
    "4. 当需要了解世界观背景时，调用 query_world_setting。\n"
    "5. draft_* 工具只生成建议，不直接写入数据库。调用完成后，告知用户建议已生成，"
    "请点击界面下方的【应用写入】按钮确认写入，不要在对话中询问用户是否确认，也不要等待用户输入确认。\n"
    "6. 对话语言使用中文，风格专业、简洁、富有创意。\n"
    "7. 如果用户只是闲聊或询问问题而不需要生成建议，直接自然回复即可，无需调用工具。\n"
    "8. 如果用户发送【确认】【写入】【应用】等字样，说明他们可能在找按钮，请提示他们点击下方【应用写入】按钮，不要重复调用工具。"
)


def build_graph(asset_type: str, tools: list[Any], llm: Any):
    """Build and compile a ReAct graph for the given asset type."""
    system_prompt = _WORLD_SYSTEM if asset_type == "world_setting" else _CHARACTER_SYSTEM
    model_with_tools = llm.bind_tools(tools)
    tool_node = ToolNode(tools)

    def agent_node(state: MessagesState):
        messages = [SystemMessage(content=system_prompt)] + state["messages"]
        response = model_with_tools.invoke(messages)
        return {"messages": [response]}

    def should_continue(state: MessagesState):
        last_message = state["messages"][-1]
        if getattr(last_message, "tool_calls", None):
            return "tools"
        return END

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


UNIFIED_SYSTEM_PROMPT = (
    "你是「偶记」AI 助手，专注于帮助用户管理小说项目。\n"
    "\n"
    "你有以下工具可用：\n"
    "1. draft_character_actions — 当用户提供角色描述、人物设定、要求创建/修改角色时使用\n"
    "2. draft_world_setting_update — 当用户提供世界观、背景设定、要求补全世界观时使用\n"
    "3. story_qa — 当用户询问关于故事内容的问题时使用（如角色出场、剧情细节等）\n"
    "4. generate_chapter_outline — 当用户要求生成章节标题、大纲、剧情规划时使用\n"
    "5. query_characters — 当需要查看现有角色信息时使用\n"
    "6. query_world_setting — 当需要查看现有世界观信息时使用\n"
    "\n"
    "根据用户的消息自动判断应该使用哪个工具。如果用户的消息不明确，可以询问用户。\n"
    "如果用户的消息不属于以上任何类别，直接用自然语言回复。\n"
    "\n"
    "注意：\n"
    "- draft_* 工具只生成建议，不会直接写入数据库。调用完成后，告知用户建议已生成，"
    "请点击界面下方的【应用写入】按钮确认写入，不要在对话中询问用户是否确认，也不要等待用户输入确认。\n"
    "- story_qa 工具会基于项目内容进行检索，返回答案和引用来源。\n"
    "- generate_chapter_outline 工具会生成章节大纲，用户确认后可以批量创建章节。\n"
    "- 对话语言使用中文，风格专业、简洁、富有创意。\n"
    "- 如果用户只是闲聊或询问问题而不需要生成建议，直接自然回复即可，无需调用工具。\n"
    "- 如果用户发送【确认】【写入】【应用】等字样，说明他们可能在找按钮，请提示他们点击下方【应用写入】按钮，不要重复调用工具。"
)


def build_unified_graph(tools: list[Any], llm: Any):
    """Build a ReAct agent graph for the unified AI assistant."""
    model_with_tools = llm.bind_tools(tools)
    tool_node = ToolNode(tools)

    async def agent_node(state: MessagesState):
        messages = [SystemMessage(content=UNIFIED_SYSTEM_PROMPT)] + state["messages"]
        response = await model_with_tools.ainvoke(messages)
        return {"messages": [response]}

    def should_continue(state: MessagesState):
        last_message = state["messages"][-1]
        if getattr(last_message, "tool_calls", None):
            return "tools"
        return END

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()
