# 统一 AI 助手设计文档

> **目标：** 将 AI 工作区中的角色助手、世界观助手、故事问答三个独立功能合并为一个统一的 AI 对话助手，自动识别用户意图并调用对应工具。

---

## 1. 背景与动机

当前 AI 工作区有三个独立的功能入口：
- **角色助手** — 分析角色信息，生成结构化角色建议，可写入数据库
- **世界观助手** — 分析世界观信息，生成结构化世界观补丁，可写入数据库
- **故事问答** — 回答关于故事的问题，基于 RAG 检索，只读

用户需要手动选择功能类型，这增加了认知负担。目标是合并为一个统一的对话界面，AI 自动识别用户意图并调用对应工具。

---

## 2. 设计方案

### 2.1 后端：扩展 LangGraph Agent + 工具注册

扩展现有的 `agent_orchestrator`（`backend/app/services/langchain_agent/orchestrator.py`），注册三个工具：

| 工具名 | 功能 | 返回类型 | 可写入 |
|--------|------|----------|--------|
| `analyze_characters` | 分析角色信息 | `CharacterActionItem[]` | 是 |
| `analyze_world_setting` | 分析世界观信息 | `WorldSettingPatch` | 是 |
| `story_qa` | 回答故事问题 | `StoryQAResponse` | 否 |
| `generate_chapter_outline` | 生成章节标题/大纲 | `ChapterOutlineResult` | 是 |

**工具注册方式：**
```python
# backend/app/services/langchain_agent/tools.py

@tool
def analyze_characters(user_message: str, file_contents: list[str]) -> CharacterAnalysisResult:
    """分析用户提供的角色信息，生成结构化的角色建议。"""
    # 调用现有的 character_analysis_service
    ...

@tool
def analyze_world_setting(user_message: str, file_contents: list[str]) -> WorldSettingAnalysisResult:
    """分析用户提供的世界观信息，生成结构化的世界观补丁。"""
    # 调用现有的 world_setting_analysis_service
    ...

@tool
def story_qa(question: str) -> StoryQAResponse:
    """回答关于故事的问题，基于项目内容进行检索增强生成。"""
    # 调用现有的 ai_service.story_qa()
    ...

@tool
def generate_chapter_outline(
    topic: str,
    chapter_count: int = 5,
    style: str = "detailed",
) -> ChapterOutlineResult:
    """根据用户描述的主题/剧情方向，生成章节标题和简要大纲。"""
    # 调用 LLM 生成章节大纲
    # 返回 ChapterOutlineResult，包含 chapters: list[ChapterOutline]
    # 每个 ChapterOutline 有 title, summary, key_events
    ...
```

**Agent 配置：**
```python
# backend/app/services/langchain_agent/orchestrator.py

def create_unified_agent(llm, project_id: str, db: AsyncSession):
    tools = [analyze_characters, analyze_world_setting, story_qa, generate_chapter_outline]
    prompt = ChatPromptTemplate.from_messages([
        ("system", UNIFIED_AGENT_SYSTEM_PROMPT),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])
    return create_openai_tools_agent(llm, tools, prompt)
```

**系统提示词：**
```
你是「偶记」AI 助手，专注于帮助用户管理小说项目。

你有以下工具可用：
1. analyze_characters — 当用户提供角色描述、人物设定时使用
2. analyze_world_setting — 当用户提供世界观、背景设定时使用
3. story_qa — 当用户询问关于故事内容的问题时使用
4. generate_chapter_outline — 当用户要求生成章节标题、大纲、剧情规划时使用

根据用户的消息自动判断应该使用哪个工具。如果用户的消息不明确，可以询问用户。
如果用户的消息不属于以上任何类别，直接用自然语言回复。
```

### 2.2 统一 API 端点

新增一个统一的对话端点：

```python
# backend/app/api/routes/project_asset_ai.py

@router.post("/{project_id}/ai-assistant/chat")
async def unified_assistant_chat(
    project_id: str,
    req: UnifiedAssistantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """统一 AI 助手对话端点，自动识别意图并调用对应工具。"""
    # 1. 加载项目上下文
    # 2. 创建统一 agent
    # 3. 处理用户消息
    # 4. 返回结果（包含工具调用结果和自然语言回复）
```

**请求模型：**
```python
class UnifiedAssistantRequest(BaseModel):
    message: str
    session_id: str | None = None
    file_ids: list[str] = Field(default_factory=list)
    model_provider: str | None = None
    model_id: str | None = None
```

**响应模型：**
```python
class UnifiedAssistantResponse(BaseModel):
    reply: str  # AI 的自然语言回复
    tool_calls: list[ToolCallResult] = Field(default_factory=list)
    apply_actions: list[ApplyAction] = Field(default_factory=list)

class ToolCallResult(BaseModel):
    tool_name: str
    result: dict[str, Any]
    status: str  # "success" | "error"

class ApplyAction(BaseModel):
    action_type: str  # "create_character" | "update_character" | "update_world_setting" | "create_chapters"
    data: dict[str, Any]
    preview: dict[str, Any]  # 预览数据
```

### 2.3 前端：统一聊天界面

**UI 变更：**

1. **左侧会话列表**：移除「角色助手/世界观助手/故事问答」三个分组，改为一个「AI 助手」分组
2. **聊天界面**：使用统一的 `UnifiedAssistantPanel` 组件，替代现有的 `ProjectAssetAIPanel` 和 `StoryQAPanel`
3. **结果展示**：当工具返回结构化结果时，在对话中展示预览卡片，用户点击「应用写入」后调用 apply 端点

**组件结构：**
```
project-ai-workspace-page.tsx
├── UnifiedAssistantPanel.tsx (新组件)
│   ├── ChatMessage.tsx (复用现有)
│   ├── ToolResultCard.tsx (新组件)
│   │   ├── CharacterPreviewCard.tsx
│   │   ├── WorldSettingPreviewCard.tsx
│   │   ├── StoryQAResultCard.tsx
│   │   └── ChapterOutlinePreviewCard.tsx (新)
│   └── ChatInput.tsx (复用现有)
└── SessionSidebar.tsx (简化)
```

**ToolResultCard 组件：**
- 角色分析结果：显示角色名称、描述、关键特征等字段
- 世界观分析结果：显示世界观标题、概述、规则等字段
- 故事问答结果：显示答案和引用来源
- 章节大纲结果：显示章节列表，每章有标题、摘要、关键事件

每个卡片底部有「应用写入」按钮（故事问答除外）。

### 2.4 会话管理

**变更：**
- 移除 `assetType` 字段（不再区分功能类型）
- 每个会话可以包含任何类型的对话
- 会话列表显示为「AI 助手」分组下的多个会话

**localStorage 格式变更：**
```typescript
// 旧格式
interface AISession {
  id: string
  assetType: 'project_character' | 'world_setting' | 'story_qa'
  title: string
  messages: Message[]
}

// 新格式
interface AISession {
  id: string
  title: string
  messages: Message[]
  // 移除 assetType
}
```

---

## 3. 数据流

```
用户输入消息
    ↓
前端发送 POST /{project_id}/ai-assistant/chat
    ↓
后端创建统一 Agent
    ↓
Agent 分析用户意图
    ↓
调用对应工具（analyze_characters / analyze_world_setting / story_qa / generate_chapter_outline）
    ↓
工具返回结构化结果
    ↓
Agent 生成自然语言回复 + 工具结果
    ↓
前端展示对话消息 + 预览卡片
    ↓
用户点击「应用写入」（可选）
    ↓
前端调用 apply 端点写入数据库
```

**章节大纲应用流程：**
```
用户确认章节大纲
    ↓
前端调用 POST /{project_id}/ai-assistant/apply-chapters
    ↓
后端批量创建章节（Chapter 模型）
    ↓
返回创建的章节列表
    ↓
前端跳转到编辑器或显示成功提示
```

---

## 4. 错误处理

| 错误场景 | 处理方式 |
|----------|----------|
| Agent 无法识别意图 | 返回自然语言回复，询问用户更明确的描述 |
| 工具调用失败 | 返回错误信息，建议用户重试 |
| 应用写入失败 | 显示错误提示，保留预览卡片 |
| LLM 超时 | 返回超时提示，建议切换更快的模型 |

---

## 5. 迁移策略

1. **后端**：新增统一端点，保留旧端点（向后兼容）
2. **前端**：新 UI 使用统一端点，旧 UI 仍可用
3. **渐进迁移**：先实现核心功能（角色/世界观/问答），再加章节大纲工具

---

## 6. 测试计划

- **单元测试**：测试每个工具的独立功能
- **集成测试**：测试 Agent 的意图识别和工具调用
- **E2E 测试**：测试完整的用户流程（输入 → 预览 → 应用）
- **边界测试**：测试模糊意图、多意图、无意图等场景

---

## 7. 待确认事项

- [ ] Agent 的 LLM 模型选择（是否用更快的模型做意图识别）
- [ ] 工具调用的最大次数限制
- [ ] 是否支持多步工具调用（如「创建角色然后问她第一次出场」）
- [ ] 文件上传的处理方式（是否在工具调用前预处理）
