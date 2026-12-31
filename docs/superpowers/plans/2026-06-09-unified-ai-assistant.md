# 统一 AI 助手实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将角色助手、世界观助手、故事问答合并为一个统一的 AI 对话助手，自动识别用户意图并调用对应工具。

**Architecture:** 扩展现有 LangGraph ReAct agent，注册 4 个工具（角色分析、世界观分析、故事问答、章节大纲生成）。前端合并为统一聊天界面，保留会话分组但移除功能类型区分。

**Tech Stack:** Python 3.12, FastAPI, LangGraph, LangChain, React, TypeScript, SSE

---

## 文件结构

### 后端文件

| 文件 | 操作 | 职责 |
|------|------|------|
| `backend/app/services/langchain_agent/tools/tool_definitions.py` | 修改 | 添加 `story_qa` 和 `generate_chapter_outline` 工具 |
| `backend/app/services/langchain_agent/graph.py` | 修改 | 添加统一 agent 的系统提示词和图构建 |
| `backend/app/api/routes/project_asset_ai.py` | 修改 | 添加统一对话端点和章节大纲应用端点 |
| `backend/app/schemas/project.py` | 修改 | 添加统一助手的请求/响应模型 |
| `backend/tests/test_unified_assistant.py` | 新建 | 统一助手的单元测试 |

### 前端文件

| 文件 | 操作 | 职责 |
|------|------|------|
| `frontend/src/pages/project-ai-workspace-page.tsx` | 修改 | 统一聊天界面，移除三个独立分组 |
| `frontend/src/components/unified-assistant-panel.tsx` | 新建 | 统一助手面板组件 |
| `frontend/src/components/tool-result-card.tsx` | 新建 | 工具结果预览卡片组件 |
| `frontend/src/services/ai-assets.ts` | 修改 | 添加统一助手 API 调用 |
| `frontend/src/types/api.ts` | 修改 | 添加统一助手类型定义 |
| `frontend/src/lib/project-ai-workspace.ts` | 修改 | 简化会话管理，移除 assetType |

---

## Task 1: 后端 — 添加 story_qa 工具定义

**Files:**
- Modify: `backend/app/services/langchain_agent/tools/tool_definitions.py`
- Test: `backend/tests/test_unified_assistant.py`

- [ ] **Step 1: 写失败的测试**

```python
# backend/tests/test_unified_assistant.py
"""Tests for unified AI assistant tools."""

from __future__ import annotations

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
        tools = make_unified_tools(mock_db, mock_project)
        tool_names = [t.name for t in tools]
        assert "story_qa" in tool_names

    @pytest.mark.asyncio
    async def test_story_qa_returns_json(self, mock_db, mock_project):
        """story_qa tool should return JSON with answer, sources, query_terms."""
        import json

        with patch("app.services.langchain_agent.tools.tool_definitions.ai_service") as mock_ai:
            mock_ai.story_qa = AsyncMock(return_value={
                "answer": "主角在第3章出场。",
                "sources": [{"type": "chapter", "label": "第3章", "excerpt": "..."}],
                "query_terms": ["主角", "出场"],
            })
            tools = make_unified_tools(mock_db, mock_project)
            story_qa_tool = next(t for t in tools if t.name == "story_qa")
            result = await story_qa_tool.ainvoke({"question": "主角第一次出场在哪一章？"})
            parsed = json.loads(result)
            assert "answer" in parsed
            assert "sources" in parsed
            assert "query_terms" in parsed
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestStoryQATool -v`
Expected: FAIL (make_unified_tools 不存在)

- [ ] **Step 3: 实现 story_qa 工具**

在 `backend/app/services/langchain_agent/tools/tool_definitions.py` 末尾添加：

```python
def make_unified_tools(db, project):
    """Create tools for the unified AI assistant.

    Includes all asset tools plus story_qa and generate_chapter_outline.
    """
    asset_tools = make_asset_tools(db, project)

    @tool
    async def story_qa(question: str) -> str:
        """回答关于故事内容的问题。当用户询问角色、剧情、世界观相关问题时使用。

        Args:
            question: 用户的问题
        """
        from app.services.ai_service import ai_service
        result = await ai_service.story_qa(
            db,
            project_id=project.id,
            question=question,
        )
        return json.dumps(result, ensure_ascii=False)

    return asset_tools + [story_qa]
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestStoryQATool -v`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add backend/app/services/langchain_agent/tools/tool_definitions.py backend/tests/test_unified_assistant.py
git commit -m "feat: 添加 story_qa 工具到统一助手"
```

---

## Task 2: 后端 — 添加 generate_chapter_outline 工具

**Files:**
- Modify: `backend/app/services/langchain_agent/tools/tool_definitions.py`
- Modify: `backend/app/schemas/project.py`
- Test: `backend/tests/test_unified_assistant.py`

- [ ] **Step 1: 写失败的测试**

```python
# backend/tests/test_unified_assistant.py (追加)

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
        tools = make_unified_tools(mock_db, mock_project)
        tool_names = [t.name for t in tools]
        assert "generate_chapter_outline" in tool_names

    @pytest.mark.asyncio
    async def test_chapter_outline_returns_json(self, mock_db, mock_project):
        """generate_chapter_outline should return JSON with chapters list."""
        import json

        with patch("app.services.langchain_agent.tools.tool_definitions.ai_service") as mock_ai:
            mock_ai.generate_text = AsyncMock(return_value=json.dumps({
                "chapters": [
                    {"title": "第一章：开端", "summary": "主角登场", "key_events": ["穿越"]},
                    {"title": "第二章：觉醒", "summary": "发现能力", "key_events": ["获得系统"]},
                ]
            }, ensure_ascii=False))
            tools = make_unified_tools(mock_db, mock_project)
            outline_tool = next(t for t in tools if t.name == "generate_chapter_outline")
            result = await outline_tool.ainvoke({
                "topic": "一个穿越到修仙世界的故事",
                "chapter_count": 2,
            })
            parsed = json.loads(result)
            assert "chapters" in parsed
            assert len(parsed["chapters"]) == 2
            assert "title" in parsed["chapters"][0]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestChapterOutlineTool -v`
Expected: FAIL

- [ ] **Step 3: 添加 ChapterOutlineResult schema**

在 `backend/app/schemas/project.py` 中添加：

```python
class ChapterOutlineItem(BaseModel):
    title: str
    summary: str = ""
    key_events: list[str] = Field(default_factory=list)

class ChapterOutlineResult(BaseModel):
    chapters: list[ChapterOutlineItem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
```

- [ ] **Step 4: 实现 generate_chapter_outline 工具**

在 `backend/app/services/langchain_agent/tools/tool_definitions.py` 的 `make_unified_tools` 函数中添加：

```python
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
        from app.services.ai_service import ai_service
        from app.core.config import settings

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
            # 尝试提取 JSON 块
            import re
            match = re.search(r'\{[\s\S]*\}', result)
            if match:
                parsed = json.loads(match.group())
            else:
                parsed = {"chapters": [], "notes": ["无法解析大纲结果"]}

        return json.dumps(parsed, ensure_ascii=False)
```

- [ ] **Step 5: 运行测试确认通过**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestChapterOutlineTool -v`
Expected: PASS

- [ ] **Step 6: 提交**

```bash
git add backend/app/services/langchain_agent/tools/tool_definitions.py backend/app/schemas/project.py backend/tests/test_unified_assistant.py
git commit -m "feat: 添加 generate_chapter_outline 工具到统一助手"
```

---

## Task 3: 后端 — 统一 Agent 图构建

**Files:**
- Modify: `backend/app/services/langchain_agent/graph.py`
- Test: `backend/tests/test_unified_assistant.py`

- [ ] **Step 1: 写失败的测试**

```python
# backend/tests/test_unified_assistant.py (追加)

class TestUnifiedGraph:
    """Test the unified agent graph construction."""

    def test_build_unified_graph_exists(self):
        """build_unified_graph should be importable."""
        from app.services.langchain_agent.graph import build_unified_graph
        assert callable(build_unified_graph)

    def test_unified_graph_has_system_prompt(self):
        """Unified graph should use a system prompt that mentions all tools."""
        from app.services.langchain_agent.graph import UNIFIED_SYSTEM_PROMPT
        assert "analyze_characters" in UNIFIED_SYSTEM_PROMPT or "角色" in UNIFIED_SYSTEM_PROMPT
        assert "story_qa" in UNIFIED_SYSTEM_PROMPT or "问答" in UNIFIED_SYSTEM_PROMPT
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestUnifiedGraph -v`
Expected: FAIL

- [ ] **Step 3: 实现统一图构建**

在 `backend/app/services/langchain_agent/graph.py` 中添加：

```python
UNIFIED_SYSTEM_PROMPT = """你是「偶记」AI 助手，专注于帮助用户管理小说项目。

你有以下工具可用：
1. draft_character_actions — 当用户提供角色描述、人物设定、要求创建/修改角色时使用
2. draft_world_setting_update — 当用户提供世界观、背景设定、要求补全世界观时使用
3. story_qa — 当用户询问关于故事内容的问题时使用（如角色出场、剧情细节等）
4. generate_chapter_outline — 当用户要求生成章节标题、大纲、剧情规划时使用
5. query_characters — 当需要查看现有角色信息时使用
6. query_world_setting — 当需要查看现有世界观信息时使用

根据用户的消息自动判断应该使用哪个工具。如果用户的消息不明确，可以询问用户。
如果用户的消息不属于以上任何类别，直接用自然语言回复。

注意：
- draft_* 工具只生成建议，不会直接写入数据库。告诉用户点击「应用写入」按钮来保存。
- story_qa 工具会基于项目内容进行检索，返回答案和引用来源。
- generate_chapter_outline 工具会生成章节大纲，用户确认后可以批量创建章节。"""


def build_unified_graph(tools: list[Any], llm: Any):
    """Build a ReAct agent graph for the unified AI assistant."""
    model_with_tools = llm.bind_tools(tools)
    tool_node = ToolNode(tools)

    async def agent_node(state: MessagesState):
        messages = [SystemMessage(content=UNIFIED_SYSTEM_PROMPT)] + state["messages"]
        response = await model_with_tools.ainvoke(messages)
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.set_entry_point("agent")

    def should_continue(state: MessagesState):
        last_message = state["messages"][-1]
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        return END

    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestUnifiedGraph -v`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add backend/app/services/langchain_agent/graph.py backend/tests/test_unified_assistant.py
git commit -m "feat: 添加统一 Agent 图构建和系统提示词"
```

---

## Task 4: 后端 — 统一对话 API 端点

**Files:**
- Modify: `backend/app/api/routes/project_asset_ai.py`
- Modify: `backend/app/schemas/project.py`
- Test: `backend/tests/test_unified_assistant.py`

- [ ] **Step 1: 写失败的测试**

```python
# backend/tests/test_unified_assistant.py (追加)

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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestUnifiedAssistantAPI -v`
Expected: FAIL

- [ ] **Step 3: 添加请求/响应模型**

在 `backend/app/schemas/project.py` 中添加：

```python
class UnifiedAssistantRequest(BaseModel):
    message: str
    session_id: str | None = None
    file_ids: list[str] = Field(default_factory=list)
    model_provider: str | None = None
    model_id: str | None = None

class ToolCallResult(BaseModel):
    tool_name: str
    result: dict[str, Any] = Field(default_factory=dict)
    status: str = "success"  # "success" | "error"

class ApplyAction(BaseModel):
    action_type: str  # "create_character" | "update_character" | "update_world_setting" | "create_chapters"
    data: dict[str, Any] = Field(default_factory=dict)
    preview: dict[str, Any] = Field(default_factory=dict)

class UnifiedAssistantResponse(BaseModel):
    reply: str
    tool_calls: list[ToolCallResult] = Field(default_factory=list)
    apply_actions: list[ApplyAction] = Field(default_factory=list)

class ApplyChaptersRequest(BaseModel):
    chapters: list[ChapterOutlineItem]

class ApplyChaptersResponse(BaseModel):
    created_chapters: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
```

- [ ] **Step 4: 实现统一对话端点**

在 `backend/app/api/routes/project_asset_ai.py` 中添加：

```python
@router.post("/{project_id}/ai-assistant/chat")
async def unified_assistant_chat(
    project_id: str,
    req: UnifiedAssistantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """统一对话端点，自动识别意图并调用对应工具。"""
    project = await db.get(Project, project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Project not found")

    # 加载文件内容（如果有）
    file_contents = []
    for fid in req.file_ids:
        fc = _FILE_STORE.get(fid)
        if fc:
            file_contents.append(fc)

    # 创建统一工具
    from app.services.langchain_agent.tools.tool_definitions import make_unified_tools
    tools = make_unified_tools(db, project)

    # 创建统一 agent
    from app.services.langchain_agent.graph import build_unified_graph
    from app.services.ai_service import ai_service

    runtime_config = await ai_service.resolve_runtime_config(
        db, req.model_provider, req.model_id, current_user.id
    )
    llm = ai_service._build_llm(runtime_config)

    graph = build_unified_graph(tools, llm)

    # 构建消息
    from langchain_core.messages import HumanMessage
    messages = [HumanMessage(content=req.message)]

    # 如果有文件内容，添加到消息中
    if file_contents:
        file_text = "\n\n".join(file_contents)
        messages = [HumanMessage(content=f"{req.message}\n\n参考文件内容：\n{file_text}")]

    # 执行 agent
    result = await graph.ainvoke({"messages": messages})

    # 提取结果
    reply = ""
    tool_calls = []
    apply_actions = []

    for msg in result["messages"]:
        if hasattr(msg, "content") and msg.content:
            if msg.type == "ai":
                reply = msg.content
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append(ToolCallResult(
                    tool_name=tc["name"],
                    result=tc.get("args", {}),
                    status="success",
                ))

    return UnifiedAssistantResponse(
        reply=reply,
        tool_calls=tool_calls,
        apply_actions=apply_actions,
    )
```

- [ ] **Step 5: 实现章节大纲应用端点**

```python
@router.post("/{project_id}/ai-assistant/apply-chapters")
async def apply_chapters(
    project_id: str,
    req: ApplyChaptersRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """批量创建章节。"""
    project = await db.get(Project, project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Project not found")

    from app.models.chapter import Chapter
    created = []
    errors = []

    # 获取当前最大排序号
    max_order = 0
    existing = await db.execute(
        select(Chapter).where(Chapter.project_id == project_id)
    )
    for ch in existing.scalars():
        if ch.sort_order and ch.sort_order > max_order:
            max_order = ch.sort_order

    for i, item in enumerate(req.chapters):
        try:
            chapter = Chapter(
                project_id=project_id,
                title=item.title,
                sort_order=max_order + i + 1,
                content="",
            )
            db.add(chapter)
            await db.flush()
            created.append({"id": chapter.id, "title": chapter.title})
        except Exception as e:
            errors.append(f"创建章节「{item.title}」失败: {str(e)}")

    await db.commit()
    return ApplyChaptersResponse(created_chapters=created, errors=errors)
```

- [ ] **Step 6: 运行测试确认通过**

Run: `cd backend && python -m pytest tests/test_unified_assistant.py::TestUnifiedAssistantAPI -v`
Expected: PASS

- [ ] **Step 7: 提交**

```bash
git add backend/app/api/routes/project_asset_ai.py backend/app/schemas/project.py backend/tests/test_unified_assistant.py
git commit -m "feat: 添加统一 AI 助手对话端点和章节应用端点"
```

---

## Task 5: 前端 — 类型定义和 API 服务

**Files:**
- Modify: `frontend/src/types/api.ts`
- Modify: `frontend/src/services/ai-assets.ts`

- [ ] **Step 1: 添加类型定义**

在 `frontend/src/types/api.ts` 中添加：

```typescript
// 统一 AI 助手
export interface UnifiedAssistantPayload {
  message: string
  session_id?: string
  file_ids?: string[]
  model_provider?: string | null
  model_id?: string | null
}

export interface ToolCallResult {
  tool_name: string
  result: Record<string, unknown>
  status: 'success' | 'error'
}

export interface ApplyAction {
  action_type: 'create_character' | 'update_character' | 'update_world_setting' | 'create_chapters'
  data: Record<string, unknown>
  preview: Record<string, unknown>
}

export interface UnifiedAssistantResponse {
  reply: string
  tool_calls: ToolCallResult[]
  apply_actions: ApplyAction[]
}

export interface ChapterOutlineItem {
  title: string
  summary?: string
  key_events?: string[]
}

export interface ApplyChaptersPayload {
  chapters: ChapterOutlineItem[]
}

export interface ApplyChaptersResponse {
  created_chapters: { id: string; title: string }[]
  errors: string[]
}
```

- [ ] **Step 2: 添加 API 服务函数**

在 `frontend/src/services/ai-assets.ts` 中添加：

```typescript
export async function sendUnifiedAssistantMessage(
  projectId: string,
  payload: UnifiedAssistantPayload,
): Promise<UnifiedAssistantResponse> {
  const { data } = await apiClient.post<UnifiedAssistantResponse>(
    `/projects/${projectId}/ai-assistant/chat`,
    payload,
  )
  return data
}

export async function applyChapters(
  projectId: string,
  payload: ApplyChaptersPayload,
): Promise<ApplyChaptersResponse> {
  const { data } = await apiClient.post<ApplyChaptersResponse>(
    `/projects/${projectId}/ai-assistant/apply-chapters`,
    payload,
  )
  return data
}
```

- [ ] **Step 3: 提交**

```bash
git add frontend/src/types/api.ts frontend/src/services/ai-assets.ts
git commit -m "feat: 添加统一 AI 助手前端类型和 API 服务"
```

---

## Task 6: 前端 — 工具结果预览卡片组件

**Files:**
- Create: `frontend/src/components/tool-result-card.tsx`

- [ ] **Step 1: 创建 ToolResultCard 组件**

```tsx
// frontend/src/components/tool-result-card.tsx
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Loader2, Check, FileText, Users, Globe, BookOpen } from 'lucide-react'
import type { ToolCallResult, ApplyAction } from '@/types/api'

interface ToolResultCardProps {
  toolCall: ToolCallResult
  applyAction?: ApplyAction
  onApply?: (action: ApplyAction) => void
  isApplying?: boolean
}

export function ToolResultCard({ toolCall, applyAction, onApply, isApplying }: ToolResultCardProps) {
  const { tool_name, result } = toolCall

  if (tool_name === 'draft_character_actions') {
    return <CharacterResultCard result={result} applyAction={applyAction} onApply={onApply} isApplying={isApplying} />
  }
  if (tool_name === 'draft_world_setting_update') {
    return <WorldSettingResultCard result={result} applyAction={applyAction} onApply={onApply} isApplying={isApplying} />
  }
  if (tool_name === 'story_qa') {
    return <StoryQAResultCard result={result} />
  }
  if (tool_name === 'generate_chapter_outline') {
    return <ChapterOutlineResultCard result={result} applyAction={applyAction} onApply={onApply} isApplying={isApplying} />
  }

  return null
}

function CharacterResultCard({ result, applyAction, onApply, isApplying }: Omit<ToolResultCardProps, 'toolCall'> & { result: Record<string, unknown> }) {
  const actions = (result.actions ?? []) as Array<{ action: string; name: string; description?: string }>
  const notes = (result.notes ?? []) as string[]

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <Users className="size-4" />
          角色分析结果
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {actions.map((a, i) => (
          <div key={i} className="rounded-md border p-2 text-sm">
            <div className="font-medium">{a.name}</div>
            <div className="text-muted-foreground">{a.description}</div>
            <Badge variant="outline" className="mt-1">{a.action}</Badge>
          </div>
        ))}
        {notes.length > 0 && (
          <div className="text-xs text-muted-foreground">{notes.join(' ')}</div>
        )}
        {applyAction && onApply && (
          <Button size="sm" onClick={() => onApply(applyAction)} disabled={isApplying}>
            {isApplying ? <Loader2 className="size-3 animate-spin" /> : <Check className="size-3" />}
            应用写入
          </Button>
        )}
      </CardContent>
    </Card>
  )
}

function WorldSettingResultCard({ result, applyAction, onApply, isApplying }: Omit<ToolResultCardProps, 'toolCall'> & { result: Record<string, unknown> }) {
  const patch = (result.patch ?? {}) as Record<string, unknown>
  const notes = (result.notes ?? []) as string[]
  const fields = Object.entries(patch).filter(([_, v]) => v != null)

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <Globe className="size-4" />
          世界观分析结果
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {fields.map(([key, value]) => (
          <div key={key} className="rounded-md border p-2 text-sm">
            <div className="font-medium">{key}</div>
            <div className="text-muted-foreground line-clamp-3">{String(value).slice(0, 200)}</div>
          </div>
        ))}
        {notes.length > 0 && (
          <div className="text-xs text-muted-foreground">{notes.join(' ')}</div>
        )}
        {applyAction && onApply && (
          <Button size="sm" onClick={() => onApply(applyAction)} disabled={isApplying}>
            {isApplying ? <Loader2 className="size-3 animate-spin" /> : <Check className="size-3" />}
            应用写入
          </Button>
        )}
      </CardContent>
    </Card>
  )
}

function StoryQAResultCard({ result }: { result: Record<string, unknown> }) {
  const answer = (result.answer ?? '') as string
  const sources = (result.sources ?? []) as Array<{ type: string; label: string; excerpt?: string }>
  const queryTerms = (result.query_terms ?? []) as string[]

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <FileText className="size-4" />
          故事问答结果
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        <div className="text-sm">{answer}</div>
        {sources.length > 0 && (
          <div className="space-y-1">
            <div className="text-xs font-medium text-muted-foreground">引用来源：</div>
            {sources.map((s, i) => (
              <div key={i} className="rounded-md border p-2 text-xs">
                <Badge variant="outline" className="mr-1">{s.type}</Badge>
                <span className="font-medium">{s.label}</span>
                {s.excerpt && <div className="mt-1 text-muted-foreground">{s.excerpt}</div>}
              </div>
            ))}
          </div>
        )}
        {queryTerms.length > 0 && (
          <div className="text-xs text-muted-foreground">
            检索词：{queryTerms.join('、')}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function ChapterOutlineResultCard({ result, applyAction, onApply, isApplying }: Omit<ToolResultCardProps, 'toolCall'> & { result: Record<string, unknown> }) {
  const chapters = (result.chapters ?? []) as Array<{ title: string; summary?: string; key_events?: string[] }>
  const notes = (result.notes ?? []) as string[]

  return (
    <Card className="mt-2">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <BookOpen className="size-4" />
          章节大纲
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {chapters.map((ch, i) => (
          <div key={i} className="rounded-md border p-2 text-sm">
            <div className="font-medium">{ch.title}</div>
            {ch.summary && <div className="text-muted-foreground">{ch.summary}</div>}
            {ch.key_events && ch.key_events.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1">
                {ch.key_events.map((e, j) => (
                  <Badge key={j} variant="secondary" className="text-xs">{e}</Badge>
                ))}
              </div>
            )}
          </div>
        ))}
        {notes.length > 0 && (
          <div className="text-xs text-muted-foreground">{notes.join(' ')}</div>
        )}
        {applyAction && onApply && (
          <Button size="sm" onClick={() => onApply(applyAction)} disabled={isApplying}>
            {isApplying ? <Loader2 className="size-3 animate-spin" /> : <Check className="size-3" />}
            批量创建章节
          </Button>
        )}
      </CardContent>
    </Card>
  )
}
```

- [ ] **Step 2: 提交**

```bash
git add frontend/src/components/tool-result-card.tsx
git commit -m "feat: 添加工具结果预览卡片组件"
```

---

## Task 7: 前端 — 统一助手面板组件

**Files:**
- Create: `frontend/src/components/unified-assistant-panel.tsx`

- [ ] **Step 1: 创建 UnifiedAssistantPanel 组件**

```tsx
// frontend/src/components/unified-assistant-panel.tsx
import { useState, useRef, useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Send, Loader2 } from 'lucide-react'
import { ToolResultCard } from '@/components/tool-result-card'
import { sendUnifiedAssistantMessage, applyCharacterPatch, applyWorldSettingPatch, applyChapters } from '@/services/ai-assets'
import { toast } from 'sonner'
import type { UnifiedAssistantResponse, ToolCallResult, ApplyAction } from '@/types/api'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  toolCalls?: ToolCallResult[]
  applyActions?: ApplyAction[]
}

interface UnifiedAssistantPanelProps {
  projectId: string
}

export function UnifiedAssistantPanel({ projectId }: UnifiedAssistantPanelProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [applyingAction, setApplyingAction] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages])

  const handleSend = async () => {
    if (!input.trim() || isLoading) return

    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: input.trim(),
    }
    setMessages(prev => [...prev, userMessage])
    setInput('')
    setIsLoading(true)

    try {
      const response = await sendUnifiedAssistantMessage(projectId, {
        message: userMessage.content,
      })

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: response.reply,
        toolCalls: response.tool_calls,
        applyActions: response.apply_actions,
      }
      setMessages(prev => [...prev, assistantMessage])
    } catch (error) {
      toast.error('AI 助手请求失败')
    } finally {
      setIsLoading(false)
    }
  }

  const handleApply = async (action: ApplyAction) => {
    setApplyingAction(JSON.stringify(action))
    try {
      if (action.action_type === 'create_character' || action.action_type === 'update_character') {
        await applyCharacterPatch(projectId, { actions: action.data.actions as any[] })
        toast.success('角色已写入')
      } else if (action.action_type === 'update_world_setting') {
        await applyWorldSettingPatch(projectId, { patch: action.data.patch as any })
        toast.success('世界观已更新')
      } else if (action.action_type === 'create_chapters') {
        await applyChapters(projectId, { chapters: action.data.chapters as any[] })
        toast.success('章节已创建')
      }
    } catch (error) {
      toast.error('应用写入失败')
    } finally {
      setApplyingAction(null)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <ScrollArea className="flex-1 p-4" ref={scrollRef}>
        <div className="space-y-4">
          {messages.map(msg => (
            <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-[80%] rounded-lg p-3 ${msg.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-muted'}`}>
                <div className="text-sm">{msg.content}</div>
                {msg.toolCalls?.map((tc, i) => (
                  <ToolResultCard
                    key={i}
                    toolCall={tc}
                    applyAction={msg.applyActions?.[i]}
                    onApply={handleApply}
                    isApplying={applyingAction === JSON.stringify(msg.applyActions?.[i])}
                  />
                ))}
              </div>
            </div>
          ))}
          {isLoading && (
            <div className="flex justify-start">
              <div className="rounded-lg bg-muted p-3">
                <Loader2 className="size-4 animate-spin" />
              </div>
            </div>
          )}
        </div>
      </ScrollArea>
      <div className="border-t p-4">
        <div className="flex gap-2">
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.shiftKey && handleSend()}
            placeholder="输入消息..."
            disabled={isLoading}
          />
          <Button onClick={handleSend} disabled={isLoading || !input.trim()}>
            <Send className="size-4" />
          </Button>
        </div>
      </div>
    </div>
  )
}
```

- [ ] **Step 2: 提交**

```bash
git add frontend/src/components/unified-assistant-panel.tsx
git commit -m "feat: 添加统一 AI 助手面板组件"
```

---

## Task 8: 前端 — 修改工作区页面使用统一助手

**Files:**
- Modify: `frontend/src/pages/project-ai-workspace-page.tsx`
- Modify: `frontend/src/lib/project-ai-workspace.ts`

- [ ] **Step 1: 简化会话管理**

修改 `frontend/src/lib/project-ai-workspace.ts`，移除 `assetType` 字段：

```typescript
// 将 AISession 的 assetType 改为可选（向后兼容）
export interface AISession {
  id: string
  title: string
  messages: Message[]
  createdAt: number
  updatedAt: number
}

// 修改默认会话创建，只创建一个「AI 助手」会话
export function getDefaultSessions(projectId: string): AISession[] {
  return [
    {
      id: `${projectId}-unified-${Date.now()}`,
      title: 'AI 助手',
      messages: [],
      createdAt: Date.now(),
      updatedAt: Date.now(),
    },
  ]
}
```

- [ ] **Step 2: 修改工作区页面**

修改 `frontend/src/pages/project-ai-workspace-page.tsx`：

1. 移除三个独立的会话分组（角色助手/世界观助手/故事问答）
2. 改为一个「AI 助手」分组
3. 使用 `UnifiedAssistantPanel` 替代 `ProjectAssetAIPanel` 和 `StoryQAPanel`

```tsx
// 在渲染内容区域，替换原来的条件渲染
{selectedSession && (
  <UnifiedAssistantPanel projectId={projectId} />
)}
```

- [ ] **Step 3: 提交**

```bash
git add frontend/src/pages/project-ai-workspace-page.tsx frontend/src/lib/project-ai-workspace.ts
git commit -m "feat: 修改工作区页面使用统一 AI 助手"
```

---

## Task 9: 集成测试和验证

**Files:**
- Test: `backend/tests/test_unified_assistant.py`

- [ ] **Step 1: 运行全量后端测试**

Run: `cd backend && python -m pytest tests/ -v`
Expected: 所有测试通过

- [ ] **Step 2: 手动测试统一对话端点**

```bash
TOKEN=$(curl -s -X POST http://localhost:8001/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"3079966793@qq.com","password":"123456tpf"}' | \
  python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 测试故事问答
curl -s -X POST "http://localhost:8001/api/projects/{project_id}/ai-assistant/chat" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message":"主角第一次出场在哪一章？"}' | python -m json.tool

# 测试章节大纲生成
curl -s -X POST "http://localhost:8001/api/projects/{project_id}/ai-assistant/chat" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"message":"帮我生成一个修仙小说的5章大纲"}' | python -m json.tool
```

- [ ] **Step 3: 验证前端 UI**

1. 打开浏览器访问项目工作区
2. 确认只有一个「AI 助手」分组
3. 测试发送不同类型的消息
4. 验证工具结果卡片正确显示
5. 验证「应用写入」按钮功能正常

- [ ] **Step 4: 最终提交**

```bash
git add -A
git commit -m "feat: 统一 AI 助手功能完成"
```

---

## 自检清单

- [ ] 所有工具都能正确注册到 agent
- [ ] SSE 流式响应正常工作
- [ ] 预览卡片正确显示结构化结果
- [ ] 应用写入功能正常（角色、世界观、章节）
- [ ] 会话管理简化后正常工作
- [ ] 错误处理完善（超时、API 错误等）
- [ ] 测试覆盖核心功能
