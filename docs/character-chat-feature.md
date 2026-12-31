# 全局角色库 AI 对话功能开发文档

## 功能概述

将全局角色库（`/characters`）从只读展示改造为支持"与角色 AI 对话"的完整功能页。

- AI 以角色第一人称口吻对话，结合角色资料 + 项目剧情上下文
- 对话历史持久化到数据库（刷新不丢失）
- 用户可自建 OC（原创角色），无关联项目也可使用 AI 对话
- 页面采用两栏 + Tab 切换布局

---

## 完成情况

### ✅ 已完成

#### 数据库层

- **`backend/alembic/versions/0010_add_character_chat_sessions.py`**
  - 新增 `character_chat_sessions` 表
  - 字段：`id`（ULID）、`owner_id`（FK→users CASCADE）、`character_id`（FK→characters CASCADE）、`project_id`（FK→projects SET NULL，可空）、`title`、`messages`（JSON）、`model_id`、`created_at`、`updated_at`
  - 已建索引：`owner_id`、`character_id`

- **`backend/app/models/project.py`**
  - 新增 `CharacterChatSession` ORM 模型
  - 在 `Character` 模型上添加 `chat_sessions` relationship（cascade all, delete-orphan）

#### 后端 API

- **`backend/app/schemas/project.py`**
  - 新增 `CharacterChatMessage`、`CharacterChatSessionCreate`、`CharacterChatRequest`、`CharacterChatSessionResponse` 四个 Schema 类

- **`backend/app/api/routes/character_chat.py`**（新建，406 行）
  - `GET  /api/characters/{character_id}/chat-sessions` — 列出角色所有会话
  - `POST /api/characters/{character_id}/chat-sessions` — 新建会话
  - `GET  /api/characters/{character_id}/chat-sessions/{session_id}` — 获取单个会话
  - `DELETE /api/characters/{character_id}/chat-sessions/{session_id}` — 删除会话
  - `POST /api/characters/{character_id}/chat-sessions/{session_id}/messages` — SSE 流式对话
  - `_build_character_system_prompt()` — 构建角色扮演系统提示词
  - `_load_drama_context()` — 从项目加载剧情上下文（character_arcs / StoryRelation / ChapterMemory）

- **`backend/app/main.py`**
  - 已注册 `character_chat.router`，前缀 `/api/characters`

#### 前端类型与服务层

- **`frontend/src/types/api.ts`**
  - 新增 `CharacterChatMessage`、`CharacterChatSession`、`CharacterChatSessionCreatePayload`、`CharacterChatRequest` 四个接口

- **`frontend/src/services/characters.ts`**（新建，129 行）
  - `listCharacters` / `createCharacter` / `updateCharacter` / `deleteCharacter`
  - `listCharacterChatSessions` / `createCharacterChatSession` / `getCharacterChatSession` / `deleteCharacterChatSession`
  - `streamCharacterChat()` — SSE 流式对话（ReadableStream + TextDecoder，处理 text/done/error 事件）

---

### ⬜ 待完成

#### 前端页面改造 ✅

- **`frontend/src/pages/characters-page.tsx`** ✅ 已完成（~1154 行）

  两栏布局 + Tab 切换已实现：
  - 左栏 `CharacterList` + 底部 `[+ 新建角色]` 按钮
  - 右栏 Tab 切换：`[角色详情]` / `[AI 对话]`
  - `CharacterChatPanel` 组件：会话管理 / 项目选择器 / 气泡对话 / SSE 流式输出
  - 切换角色自动重置 chat 状态
  - 无会话时首次发送自动创建会话

#### 数据库迁移（开发者操作）

```bash
# 在 backend/ 目录下执行
alembic upgrade head
```

---

## 关键技术点

| 问题 | 解决方案 |
|------|----------|
| 多轮对话 | 组装 `[system] + history + [new_user_msg]` 直接调用 raw client |
| JSON 列更新检测 | 必须重新赋值 `session.messages = new_list`，不能原地 mutate |
| project_id 可选 | `_load_drama_context` 收到 `None` 时直接返回 `None`，系统提示词跳过剧情节 |
| SSE 解析 | ReadableStream + TextDecoder + 双换行分割事件块 |

---

## 文件改动清单

| 文件 | 状态 |
|------|------|
| `backend/alembic/versions/0010_add_character_chat_sessions.py` | ✅ 已完成 |
| `backend/app/models/project.py` | ✅ 已完成 |
| `backend/app/schemas/project.py` | ✅ 已完成 |
| `backend/app/api/routes/character_chat.py` | ✅ 已完成 |
| `backend/app/main.py` | ✅ 已完成 |
| `frontend/src/types/api.ts` | ✅ 已完成 |
| `frontend/src/services/characters.ts` | ✅ 已完成 |
| `frontend/src/pages/characters-page.tsx` | ✅ 已完成 |
| `alembic upgrade head`（迁移执行） | ⬜ 待执行 |
