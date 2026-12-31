<div align="center">

# Ouki（偶记）

**面向同人作者的 AI 长篇小说创作与阅读平台**

导入原作，记住设定；续写时不 OOC，改方向时不剧透。

[![在线体验](https://img.shields.io/badge/在线体验-ouki.go.altare.global-4a7ebb?style=for-the-badge)](https://ouki.go.altare.global)
![Python](https://img.shields.io/badge/Python_3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=flat-square&logo=postgresql&logoColor=white)

</div>

> 本项目原名 StoryWeave，现更名为 **Ouki（偶记）**。

## 为什么做 Ouki

写同人文最难的不是文笔，是**记性**：原作设定记不住、角色性格写着写着就 OOC、前文埋的伏笔到后面全忘了。把原作丢给通用大模型，它要么剧透、要么把不同作品的同名角色搞混、要么自信地编造设定。

Ouki 的思路是把「原作知识」和「创作」分开管理：先把原作整理成结构化的资料库，续写时按需检索、按知识边界投喂，让模型只知道它该知道的。

## 核心能力

### 📚 原作资料库（Canon Library）
- 导入原作后自动抽取角色、世界观、时间线等结构化设定
- **同一角色在不同作品中隔离**，不会串戏
- 模型推测与原作事实分开标记，推测不能作为 OOC 判据

### 📖 阅读引擎（Reading Engine）
- 读到一半想改走向？在剧透之前改方向，保存 / 撤销重写
- **知识边界**：角色只知道他该知道的事，读者视角与角色视角分离
- 草稿与确认正文分离，展示 / 保存 / 采纳是三种不同状态

### ✍️ AI 续写流水线
- Planner（结构化规划）→ Retriever（设定检索）→ Writer（生成）→ Checker（连续性校验）
- SSE 流式输出，连续性风险报告（时间线 / 人设 / 世界观冲突、伏笔错位）
- 调试模式可查看规划方案、上下文包与检索结果

### 🧠 结构化记忆
- 章节记忆：关键事件、角色状态与关系变化、伏笔开启 / 回收
- 项目记忆：主线摘要、活跃冲突、角色弧线、未解伏笔
- 每条记忆关联原文证据与置信度，可溯源

### 🎭 更多工具
- 角色扮演对话（基于角色档案动态构建系统提示词）
- AI 世界观构建（LangGraph ReAct Agent，「AI 草拟 → 用户确认」工作流）
- 角色肖像生成、剧情图谱可视化（D3.js）
- 多 AI 配置管理：OpenAI / Anthropic / OpenAI 兼容端点，自带 Key 即可

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | React 19 + TypeScript + Vite + shadcn/ui + Tailwind CSS v4 |
| 富文本 | TipTap（自动保存、版本历史、@角色提及） |
| 后端 | Python 3.12 + FastAPI |
| 数据库 | PostgreSQL 16 + SQLAlchemy 2.0 + Alembic |
| AI 集成 | OpenAI SDK / Anthropic SDK / LangGraph |
| 部署 | Docker Compose + Caddy（生产）/ Nginx（开发） |

## 快速开始

### Docker 一键启动

```bash
cp .env.docker.example .env.docker
docker compose up -d
```

访问 `http://localhost:3001`

### 手动启动

```bash
# 后端
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload

# 前端
cd frontend
npm install
npm run dev
```

后端 `.env` 主要配置：`DATABASE_URL`、AI 提供商的 API Key（也可在应用内「AI 运行时配置」里填）、`SECRET_KEY`。前端 `.env` 配置 `VITE_API_BASE_URL`。

## 项目结构

```
Ouki/
├── backend/
│   ├── app/
│   │   ├── api/routes/     # REST API 路由
│   │   ├── models/         # SQLAlchemy 数据模型
│   │   ├── schemas/        # Pydantic 请求/响应模型
│   │   └── services/       # 业务逻辑：续写流水线、原作资料、阅读引擎、记忆、图谱
│   └── alembic/            # 数据库迁移
├── frontend/
│   └── src/
│       ├── components/     # 编辑器、工作台、AI 面板、UI 组件
│       ├── pages/          # 首页、工作台、资产中心、项目页、设置
│       └── services/       # API 调用层
├── docs/                   # 设计文档与实现计划
├── deploy/production/      # 生产部署配置
├── docker-compose.yml
└── PLAN.md                 # 项目规划总览
```

## 当前进度

- ✅ 创作工作台、富文本编辑器、多阶段续写流水线
- ✅ 结构化记忆、剧情图谱、角色扮演对话、世界观 Agent
- ✅ 多用户认证、在线部署
- 🚧 Ouki 2.0：原作资料库（M1）与阅读引擎（M2）开发中
- 📋 在线试读（M3）、小范围试用与盲评（M4）规划中

详见 [`PLAN.md`](PLAN.md)。

## 许可证

MIT License
