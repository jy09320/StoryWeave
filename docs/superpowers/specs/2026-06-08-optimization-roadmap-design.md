# 偶记优化设计：参考 InkOS 的四模块升级

> 参照 InkOS（自主 AI 小说代理）的长处，针对偶记的四个核心痛点制定优化方案。

## 背景

偶记（StoryWeave）是 AI 辅助长篇小说写作平台，定位为"人机协作"——创作者主导写作，AI 辅助续写、一致性检查、知识图谱等。InkOS 是同赛道的"全自动"产品，其在状态管理、类型规则、模型路由、Pipeline 效率等方面有值得借鉴之处。

### 四个核心痛点

1. **Pipeline 调用等待极长** — 6 阶段严格串行，3 次 LLM 调用中只有 Writer 用了 streaming
2. **类型适配不够精细** — Genre audit 只有权重乘子，缺少硬约束规则
3. **风格控制不够强** — 风格分析器已有统计能力但 prompt 注入薄弱，无克隆链路
4. **模型路由生态不完善** — StepModelRouter 已实现但未接入生产，Provider 二元分发，10 个预设太少

---

## 模块一：Pipeline 并行化

**目标：** 感知延迟降 30-50%

### 1.1 上下文加载并行化

`_load_generation_context`（`ai_service.py:348-414`）中 4 个顺序 DB 查询改为 `asyncio.gather()`：

```python
project, chapter, prev_chapter, memories = await asyncio.gather(
    get_project(project_id),
    get_chapter(chapter_id),
    get_previous_chapter(project_id, chapter_order),
    get_chapter_memories(project_id, chapter_order),
)
```

### 1.2 Planner + Retriever 并发

当前 Retriever 必须等 Planner 输出 `writing_goal`/`must_include`/`relevant_open_loops` 才能开始。但图谱检索（entities/events/relations/open_loops）完全不依赖 Planner。

**拆分为两阶段并发：**
- **Retriever-A**（无依赖）：图谱 4 个查询 + 章节记忆 → 与 Planner 同时启动
- **Retriever-B**（依赖 Planner）：文档块检索 → Planner 完成后立即执行

图谱查询内部也用 `asyncio.gather()` 并行（当前是 4 个顺序查询，位于 `context_retrieval_service.py:264-396`）。

### 1.3 Planner/Checker 改流式

当前只有 Writer 用了 `generate_plain_text_stream()`。Planner（`continuation_planner_service.py:58`）和 Checker（`continuity_checker_service.py:69`）用的是 `generate_plain_text()`（非流式阻塞）。

改为流式 + SSE 进度推送，前端可在 Planner 阶段就展示实时状态。

### 1.4 Checker 提前退出

在 Checker 内部，先执行规则检查 `_build_rule_based_report()`。如果规则检查已发现 severity="critical"，跳过 LLM 检查，直接进入 Reviser。

### 1.5 并行化后的 Pipeline 时序

```
                    ┌── Retriever-A (图谱 DB) ──┐
[DB Load] ──> [Planner LLM] ──> [Retriever-B (文档块)] ──> [Bundle] ──> [Writer LLM stream] ──> [Checker] ──> [Reviser?]
              └── Retriever-A 并发 ──────────────┘
```

| 场景 | 当前 LLM 调用 | 优化后 | 感知延迟变化 |
|------|-------------|--------|------------|
| Happy path | 3 次串行 | Planner∥Retriever-A + Writer stream + Checker stream | -30~40% |
| 触发修订 | 5 次串行 | 同上 + Checker 提前退出可能省 1 次 | -40~50% |
| Critical 问题 | 5 次串行 | 规则检查直接跳过 LLM Checker | -50%+ |

---

## 模块二：模型路由生态重构

**目标：** 激活已有基础设施，扩展 Provider 覆盖，修复隐蔽陷阱

### 2.1 激活 StepModelRouter

`StepModelRouter`（`step_model_router.py`）已实现但从未接入生产。Pipeline 所有步骤共用同一模型。

**改动：**
- 在 `continuation_pipeline_service.py` 的 `run_pipeline()` 入口处，根据用户路由配置实例化 router
- 每个步骤调用 `router.get_config_for_step(step_name)` 获取该步骤的 provider/model/temperature/max_tokens
- 前端路由配置面板已就绪（`GET /runtime-settings/routing-profiles`），只需打通后端消费链路

**效果：** 用户可为 Planner/Checker 用便宜模型（如 DeepSeek），Writer/Reviser 用强模型（如 Claude），成本降 40-60%。

### 2.2 Provider 策略模式

将 `AIService`（1294 行）的二元 if/else 重构为 Provider 接口：

```python
class LLMProvider(Protocol):
    async def generate_stream(self, messages, model, temperature, max_tokens) -> AsyncIterator[str]: ...
    async def generate_text(self, messages, model, temperature, max_tokens) -> str: ...
    def supports_structured_output(self) -> bool: ...
    def supports_tool_calling(self) -> bool: ...
```

每个 provider 实现该接口。`AIService` 变为路由器。新增 provider 只需添加实现类。

当前 `AIService` 有 6 个方法重复 if/else 分发（`generate_stream`, `generate_text`, `generate_plain_text_stream`, `generate_plain_text`, `generate_runtime_probe_text`, `story_qa`），全部收敛到 Provider 接口。

### 2.3 扩展 Provider 预设

从 10 个扩展到 ~25 个：

| 新增 Provider | API 格式 | 备注 |
|---|---|---|
| Google Gemini | gemini（需新 Provider 实现） | model card 已存在但无 provider 入口 |
| Mistral | openai 兼容 | |
| Groq | openai 兼容 | |
| Together AI | openai 兼容 | |
| Fireworks AI | openai 兼容 | |
| 百度文心 | openai 兼容 | |
| 讯飞星火 | openai 兼容 | |
| 阿里通义 | openai 兼容 | 独立于百炼 |
| Azure OpenAI | openai 兼容 | 特殊 header |
| PPIO | openai 兼容 | |
| Cohere | openai 兼容 | |
| Replicate | openai 兼容 | |
| Cloudflare Workers AI | openai 兼容 | |
| xAI (Grok) | openai 兼容 | |

大部分新增只需在 `PROVIDER_PRESETS` 加一行。Google Gemini 需要实现 `GeminiProvider`。

### 2.4 模型归属校验

在 config 保存时校验 `model_id` 是否属于所选 `provider`：
- 从 `MODEL_CARDS` 查找该 provider 下的合法 model_id 列表
- 精确匹配优先，模糊匹配作为 fallback（提示用户确认）
- 保存时返回警告

### 2.5 修复隐蔽陷阱

**Anthropic 配置覆盖（`ai_service.py:602-609`）：**
当前 `resolve_runtime_config` 对 Anthropic 静默忽略用户 DB 配置，硬编码使用环境变量。修复为也尊重用户 DB 配置，环境变量作为 fallback。

**Model Card 约束绕过：**
`_apply_model_card_constraints` 只在 `generate_plain_text` 和 `generate_plain_text_stream` 中调用。Pipeline 使用的 `generate_stream` 和 `generate_text` 绕过了约束。修复为在所有分发路径中应用约束。

**Client 缓存用 API key 做 key（`ai_service.py:32-33`）：**
改为用 key 的哈希值做缓存 key，避免明文持久化。

### 2.6 能力门控

- Pipeline 每个步骤声明所需能力（如 Planner 需要 structured_output，Writer 需要 streaming）
- 能力探测结果持久化到 DB
- Router 分发前检查模型能力，不具备则自动降级或警告

---

## 模块三：Genre Profile 重构

**目标：** 从权重乘子升级为硬约束引擎

### 3.1 当前状态

`genre_audit_config.py` 有 13 个类型、11 个维度，但只是 float 权重乘子（0.7-1.5）。类型检测是关键词匹配。无硬约束规则。

### 3.2 新 Genre Profile 格式

参考 InkOS 的 Markdown + YAML frontmatter 格式，设计结构化 JSON 配置：

```json
{
  "id": "xuanhuan",
  "name": "玄幻",
  "hard_rules": {
    "banned_expressions": ["突然变得仁慈", "毫无理由地放弃", "实力暴涨却没有代价"],
    "pacing": {
      "max_chapters_without_payoff": 3,
      "cliffhanger_frequency": "every_chapter"
    },
    "numerical_system": {
      "resource_decay_formula": "收益 = 基础值 × max(0.3, 1 - 0.15*(N-1))",
      "power_ceiling_rules": ["主角不能无代价突破大境界", "战力提升必须有对应描写"]
    }
  },
  "audit_dimensions": {
    "power_consistency": { "weight": 1.5, "description": "战力体系一致性" },
    "resource_logic": { "weight": 1.3, "description": "资源/道具逻辑" },
    "world_rule_compliance": { "weight": 1.4, "description": "世界观规则遵守" }
  },
  "fatigue_words": {
    "high_frequency": ["竟然", "居然", "不由得", "心中一动", "暗自思忖"],
    "banned_openings": ["话说", "却说", "且说"]
  },
  "style_constraints": {
    "dialogue_ratio": { "min": 0.25, "max": 0.45 },
    "avg_sentence_length": { "target": 25, "tolerance": 8 },
    "paragraph_length": { "min": 2, "max": 8 }
  }
}
```

### 3.3 集成点

- **Writer prompt**：注入 `hard_rules` 和 `fatigue_words` 作为写作约束
- **Checker**：`audit_dimensions` 替换当前的权重乘子，提供更细粒度的检查
- **Planner**：`pacing` 规则影响续写规划（如"三章内必须有爽点"）
- **Style Analyzer**：`style_constraints` 作为偏离检测的基准线

### 3.4 迁移策略

- 新旧格式并存，通过 feature flag 切换
- 为每个类型编写新配置（可参考 InkOS 的 genre 文件作为起点）
- 迁移完成后废弃旧的 `genre_audit_config.py`

---

## 模块四：风格指纹增强 + Anti-AI-Tell 预防

**目标：** 风格控制从统计描述升级为可约束/可克隆

### 4.1 风格指纹增强注入

当前 `style_analyzer_service.py` 已提取：句长/段长/词汇多样性/修辞特征/角色对话指纹。但注入 prompt 时只是简单字符串拼接。

**改进：**
- 将风格指纹结构化为 JSON，注入 Writer 系统提示
- 增加"偏离惩罚"指令：当生成文本偏离指纹超过阈值时，Writer 应主动修正
- 参考 InkOS 的 `style analyze` + `style import` 链路，增加从参考文本提取指纹并保存到项目的功能

### 4.2 风格克隆链路

新增 `inkos style import` 等效功能：
1. 用户上传参考文本（或选择已有章节）
2. `style_analyzer_service.analyze()` 提取统计指纹
3. 指纹保存到 `projects` 表的新字段 `style_fingerprint`（JSON）
4. Pipeline 写入时自动加载该项目的风格指纹
5. Checker 增加风格偏离检测维度

### 4.3 Anti-AI-Tell Prompt 层预防

当前偶记有 `ai_tell_detector.py` 做事后检测。改为 prompt 层面预防：

- **疲劳词表**：从 Genre Profile 的 `fatigue_words` 注入 Writer 系统提示，明确列出禁用词
- **禁用句式**：如"在这个__的世界里"、"不禁__了起来"等常见 AI 句式
- **多样性约束**：要求连续段落不得以相同句式开头，对话标签不得连续重复

在 Checker 中保留事后检测作为兜底，但主要防线前移到 Writer prompt。

---

## 实施路线图

### 第一次迭代（P0 + P1）
- Pipeline 并行化：asyncio.gather 并行加载 + Planner∥Retriever 并发 + 流式 Planner/Checker
- 激活 StepModelRouter
- 修复 Anthropic 配置陷阱 + Model Card 约束绕过

### 第二次迭代（P2）
- Genre Profile 新格式设计 + 玄幻/都市/同人三个类型先行
- 风格指纹增强注入 + 风格克隆链路
- Anti-AI-Tell prompt 层预防

### 第三次迭代（P3）
- Provider 策略模式重构
- 扩展 Provider 预设到 25+
- 模型归属校验 + 能力门控

---

## 关键文件清单

| 文件 | 涉及模块 |
|------|---------|
| `backend/app/services/continuation_pipeline_service.py` | 模块一（并行化 + StepModelRouter 接入） |
| `backend/app/services/continuation_planner_service.py` | 模块一（流式） |
| `backend/app/services/continuity_checker_service.py` | 模块一（流式 + 提前退出） |
| `backend/app/services/context_retrieval_service.py` | 模块一（图谱查询并行） |
| `backend/app/services/ai_service.py` | 模块一（上下文加载并行）+ 模块二（策略模式 + 修复陷阱） |
| `backend/app/services/step_model_router.py` | 模块二（激活） |
| `backend/app/services/model_cards.py` | 模块二（扩展预设 + 归属校验） |
| `backend/app/services/runtime_ai_config.py` | 模块二（能力持久化） |
| `backend/app/services/genre_audit_config.py` | 模块三（重构） |
| `backend/app/services/style_analyzer_service.py` | 模块四（增强注入 + 克隆） |
| `backend/app/services/draft_reviser_service.py` | 模块四（Anti-AI-Tell） |
| `backend/app/api/routes/runtime_settings.py` | 模块二（能力门控 API） |
| `backend/app/models/project.py` | 模块三/四（新字段） |
