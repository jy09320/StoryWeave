# Ouki（偶记）

开源同人写作工具，支持个人自部署和自带模型 Key（BYOK）。

[2.0 同人阅读与创作计划](PLAN.md) · [Docker 部署与旧版升级](DOCKER.md) · [参与开发](CONTRIBUTING.md) · [English](README.en.md)

## 项目简介

Ouki 帮你从一句梗出发，整理人物与世界观设定，续写章节并亲手修改正文。自部署可开启阅读页，导入角色卡和世界书。短篇可通过 API 发起，工作台的模式选择和导出见[实施计划](docs/superpowers/plans/2026-12-30-ouki-fanfiction-reader.md#task-10d-同一阅读页完成改稿和交付)。[免费演示站](https://ouki.go.altare.global) 供试用，不承诺 SLA，模型费用由用户自行承担。

## 核心特性

### 创作工作台
- **Dashboard**：项目列表、快速创建（支持 AI 起草项目大纲）
- **项目工作台**：章节管理、角色绑定、世界观设定、AI 知识导入
- **资产中心**：全局角色库（跨项目复用）、剧情实体浏览、肖像画廊

### 富文本编辑器
- TipTap 编辑器 + 自动保存 + 版本历史
- `@角色` 提及标记、Bubble Menu、Slash Command
- 编辑器内直接触发 AI 续写

### AI 续写流水线
- **Pipeline 链路**：Planner（结构化规划）→ Writer（生成）→ Checker（连续性校验）
- **直写链路**：SSE 流式续写，适合快速出稿
- 连续性风险报告：时间线冲突、人设冲突、世界观冲突、伏笔错位
- 调试模式：查看规划方案、上下文包、检索结果

### 结构化记忆系统
- **章节记忆**：关键事件、角色状态变化、关系变化、伏笔开启/回收、时间线标记
- **项目记忆**：全局主线摘要、活跃冲突、角色弧线、未解伏笔
- **证据溯源**：每条记忆关联原文片段与置信度
- 正文分块与关键词检索，支持相关历史片段召回

### 剧情图谱
- 自动从章节内容抽取实体（人物/物品/地点/概念）、事件、关系、未解伏笔
- D3.js 力导向图可视化，支持实体类型筛选、章节范围滑块、节点详情面板
- 跨项目实体浏览

### 角色扮演对话
- 与角色进行 SSE 流式 AI 对话
- 系统提示词基于角色档案（性格、背景、关系）动态构建
- 自动加载关联项目的剧情上下文（角色弧线、关系变化、近期状态）

### AI 世界观构建
- LangGraph ReAct 对话式 Agent，支持文件上传导入素材
- 「AI 草拟 → 用户确认」工作流：AI 生成补丁，用户审核后应用
- 固定工具链（编排器）+ 对话式 Agent 双模式

### 角色肖像生成
- 基于角色外貌描述 AI 生成立绘（通义万象 2.7）
- ACG/同人项目支持：AI 自动补充原作形象描述，用户确认后生成

### AI 运行时配置
- 多配置管理：支持创建多组 AI 配置（不同提供商、模型、API Key）
- 支持 OpenAI、Anthropic 及 OpenAI 兼容端点
- 能力探测（文本生成、结构化输出、工具调用）+ 远程模型发现

## 技术栈

| 层 | 选型 |
|---|---|
| 前端框架 | React 19 + TypeScript + Vite |
| UI 组件 | shadcn/ui + Radix UI + Tailwind CSS v4 |
| 富文本 | TipTap |
| 路由/状态 | React Router v7 + TanStack Query |
| 后端框架 | Python 3.12 + FastAPI |
| ORM/数据库 | SQLAlchemy 2.0 + Alembic + PostgreSQL 16 |
| AI 集成 | OpenAI SDK / Anthropic SDK / LangGraph |
| 图像生成 | 通义万象 DashScope API |
| 部署 | Docker Compose + Caddy（生产）/ Nginx（开发） |

## 快速开始

安装并启动 Docker Desktop 或带 Compose v2 的 Docker Engine，确保支持 `docker compose up --wait`。下载解压本仓库，在项目根目录选一条命令。**已部署旧版请在更新前先[备份配置和数据](DOCKER.md#升级与备份)。**

Windows PowerShell

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

macOS / Linux（需要 OpenSSL）

```sh
sh scripts/start.sh
```

首次启动会生成私有配置和随机密钥，构建镜像并自动迁移数据库。再次执行保留原配置与数据卷。打开 [127.0.0.1:3001](http://127.0.0.1:3001)，注册后可以先手写和编辑，第一次使用 AI 时再配置模型。

### 从一句梗开始试读

1. 在已开启试读的工作台填写原作名称、愿望和可选的分歧点，点「开始试读」。若有同名版本，选定版本后再开始。
2. 缺少 Key 时，在弹窗里填入可信任的 OpenAI 兼容服务 Base URL、模型 ID 和个人 Key，点「创建配置」。首次配置自动生效。可选的「测试连接」会发起真实请求，提供商可能收费。
3. 点「返回草稿」保留刚才的梗和选项。需要改 Key 时点「配置模型」再编辑。确认无误后再次点「开始试读」，阅读、手改或采纳正文。未核实内容需要单独确认。

若没有试读入口，可以从编辑器的 AI 面板或设置中心配置模型。自部署的阅读开关与自定义网关见[部署说明](DOCKER.md#模型地址与个人凭据)。

**Key 保存在服务端数据库中，管理员或备份访问者可能读取明文。** 建议自部署，使用可撤销、有限额的独立 Key。不要将 Key 提交到仓库或交给不信任的站点。模型调用可能产生费用。

配置只使用本人保存的服务地址和 Key。更换服务商或地址时请重填 Key。编辑时留空可保留原 Key，点击「清除已保存的 Key」可停用这份凭据。删除活跃配置后需手动选择其他配置。已经发给提供商的请求无法撤回。使用自建网关前，请先阅读[模型地址与升级说明](DOCKER.md#模型地址与个人凭据)。

### 单章短篇（API）

在 `POST /api/canon/stories` 的建篇请求中加入 `"mode": "short"`，用 `wish` 填一句话梗。导入角色卡建篇时，改在 `POST /api/canon/assets/apply` 的 `selection.story` 中设置同一字段。新短篇只创建一章。用返回的项目和章节编号调用 `POST /api/reading/runs`，省略模式时沿用作品设置。旧作品默认连载（`serial`）。同一请求重试请沿用原请求编号和模式。

短篇以新增 1,000 至 1,600 字为目标。服务端检查结束信号、末句标点和明显的待续提示。模型漏发信号也可能显示「短篇尚未完成」。可重试或手改补全，核对后点「保存全文」。结尾检查不评判情节质量，仍请自行审阅。短篇不自动生成下一章。

### 阅读时检查和改稿

首段写完就单独检查。后面已经到达的短段会一起检查，最多三段，仍按原顺序显示。原作依据不足、引语有歧义或检查超时的段落会标为「未核实」，采纳前需要确认。点「取消生成」会立即停止页面追加，保留已显示的段落。

生成结束后，可点「深度检查（调用一次模型）」。它会将当前阅读依据、最近最多 12 个已采纳前章的结尾和当前可见候选或已保存手稿的末尾 8000 字交给你的模型，额外消耗一次调用。检查期间仍能手改，结果只作建议，旧版本的建议会被丢弃。

### 核对资料和另开故事

在「资料与版本」选择「角色卡与世界书」，可[导入角色卡 V2 / V3 或世界书](docs/character-card-preview.md)。也可以在开启试读的工作台点「用角色卡开篇」，无需绑定原作。预览、保存和移除都不调用模型。条目默认只供查阅，逐条设置适用范围后才可用于本篇。选好开篇并点「开始试读」才会生成草稿。

在阅读页打开「资料与版本」。已绑定原作的项目也能从项目工作台点「导入资料」。可粘贴文本或上传不超过 500 KB 的 TXT、Markdown 文件。预览会在服务端保存来源，默认选中「仅本篇」。核对后点「应用到本篇」，私设只在当前故事使用。

需要修订原作库时，先选「更正原作资料」。点「核对修订」查看来源段落、差异和可能受影响的章节。确认版本后，现有故事仍沿用原版。选择已确认版本或原来的空库，点「从下次续写起使用」并确认即可切换。已有正文保持原样。检索服务未接通时仍可手动导入。

开启试读后，在「原作资料」选择已确认的版本，点「新故事」。新故事只引用所选原作版本，愿望、私设和章节独立。未绑定的旧项目保留原有导入方式，「迁移预览」仅供核对。

停止并保留数据用 `docker compose --env-file .env.docker down`。端口、健康检查、备份与报错处理见 [Docker 指南](DOCKER.md)。手动开发环境和测试见 [贡献指南](CONTRIBUTING.md)。

## 项目结构

```
ouki/
├── backend/
│   ├── app/
│   │   ├── api/routes/              # REST API 路由
│   │   │   ├── ai.py                # AI 续写、检索预览、故事问答
│   │   │   ├── chapters.py          # 章节 CRUD、版本历史、记忆管理
│   │   │   ├── characters.py        # 角色 CRUD、外貌增强、肖像生成
│   │   │   ├── character_chat.py    # 角色扮演对话
│   │   │   ├── projects.py          # 项目 CRUD、AI 起草
│   │   │   ├── project_settings.py  # 项目设置、角色关联、知识导入
│   │   │   ├── project_asset_ai.py  # 资产 AI Agent（LangGraph）
│   │   │   ├── story_graph.py       # 剧情图谱查询
│   │   │   └── runtime_settings.py  # AI 运行时配置
│   │   ├── models/                  # SQLAlchemy 数据模型
│   │   ├── schemas/                 # Pydantic 请求/响应模型
│   │   └── services/                # 业务逻辑层
│   │       ├── ai_service.py                    # AI 核心服务
│   │       ├── continuation_pipeline_service.py  # 续写流水线编排
│   │       ├── continuation_planner_service.py   # 规划器
│   │       ├── continuity_checker_service.py     # 连续性校验器
│   │       ├── context_retrieval_service.py      # 上下文检索
│   │       ├── chapter_memory_service.py         # 章节记忆抽取
│   │       ├── story_memory_service.py           # 项目记忆聚合
│   │       ├── story_graph_service.py            # 剧情图谱构建
│   │       ├── portrait_service.py               # 肖像生成
│   │       └── langchain_agent/                  # LangGraph Agent
│   ├── alembic/                     # 数据库迁移
│   ├── scripts/                     # 工具脚本（种子数据等）
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── app-shell.tsx         # 应用外壳 + 侧边栏 + AI 助手面板
│       │   ├── asset-workspace/      # 资产工作台（树面板 + 标签页编辑器）
│       │   ├── editor/               # TipTap 富文本编辑器
│       │   ├── ai/                   # AI 模型选择、运行时配置面板
│       │   └── ui/                   # shadcn/ui 组件
│       ├── pages/
│       │   ├── home-page.tsx         # 首页（带动画演示）
│       │   ├── dashboard-page.tsx    # 工作台
│       │   ├── assets/               # 资产中心（角色、实体、肖像）
│       │   ├── project-*.tsx         # 项目相关页面
│       │   ├── ai-toolbox-page.tsx   # AI 工具箱
│       │   └── settings-page.tsx     # 全局设置
│       ├── services/                 # API 调用层
│       └── types/                    # TypeScript 类型定义
├── docs/
│   └── superpowers/                  # 功能设计文档与实现计划
├── scripts/                          # 项目级工具脚本
├── deploy/production/                # 生产部署配置
├── docker-compose.yml
└── PLAN.md                           # 项目规划总览
```

## API 端点

| 端点 | 说明 |
|---|---|
| `POST /api/ai/continuation/generate` | Pipeline 续写（生产） |
| `POST /api/ai/continuation/stream` | Pipeline 续写（SSE 流式） |
| `POST /api/ai/continuation/debug` | Pipeline 续写（含中间产物） |
| `POST /api/ai/generate` | 直写续写（SSE 流式） |
| `POST /api/ai/context-preview` | 查看上下文装配结果 |
| `POST /api/ai/retrieval-preview` | 查看检索结果 |
| `POST /api/ai/story-qa` | 故事问答 |
| `POST /api/characters/{id}/portrait` | 角色肖像生成 |
| `POST /api/characters/{id}/enhance-description` | AI 外貌增强 |
| `POST /api/characters/{id}/chat-sessions/{sid}/messages` | 角色扮演对话 |
| `POST /api/projects/{id}/ai-assets/chat` | 资产 AI Agent 对话 |
| `POST /api/projects/{id}/import` | AI 知识导入 |
| `GET /api/projects/{id}/story-graph` | 剧情图谱数据 |

## 开发规范

### Git 提交规范
格式：`type(scope): 描述`

允许的 type：`feat` / `fix` / `refactor` / `docs` / `style` / `test` / `chore`

### 代码规范
- 前端：ESLint + TypeScript strict mode
- 后端：Python type hints + Pydantic validation

## 当前进度

**已完成：**
- Phase 1：MVP 基础链路（项目/章节/编辑器/AI 流式续写/版本历史）
- Phase 1.5：信息架构升级（Dashboard、工作台、AI 工具箱）
- Phase 2：角色库、世界观、AI 上下文注入
- Phase 3（部分）：多阶段续写流水线、长期记忆系统、多用户认证
- 剧情图谱系统（实体/事件/关系/伏笔抽取 + D3.js 可视化）
- 角色扮演对话
- LangGraph 资产 AI Agent
- 角色肖像生成 + ACG 外貌增强

**进行中：**
- Benchmark 体系落地
- 生成后记忆回写钩子
- Checker 自动重写闭环

详见 [`PLAN.md`](./PLAN.md) 和 [`plans/phase3-progress.md`](./plans/phase3-progress.md)

## 许可证

[MIT License](LICENSE)
