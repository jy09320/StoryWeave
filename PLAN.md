# Ouki（偶记）实现规划

当前优先交付同人试读。先读[原作知识库与阅读设计](docs/superpowers/specs/2026-12-30-ouki-canon-library-design.md)，再按 [Ouki 2.0 实施计划](docs/superpowers/plans/2026-12-30-ouki-fanfiction-reader.md) 验收。本文决定旧模块的去留和退役条件，实施计划负责逐项验证。

| 阶段 | 读者能完成的事 | 验收重点 |
|---|---|---|
| M1 原作资料 | 说出想法，选择原作版本，补充或更正资料 | 同一角色在不同作品中的设定互不影响 |
| M2 阅读引擎 | 在剧透之前改变走向，保存或撤销改写 | 角色知情边界、草稿和已确认正文分开处理 |
| M3 在线试读 | 连读两章，手改一句，再用同一原作开新故事 | 读者无需先学编辑器，手写内容不会被旧候选覆盖 |
| M4 小范围试用 | 在长篇作品中继续阅读和调整剧情 | 用盲评、继续阅读率、干预采纳率与成本决定下一轮投入 |

桌面端、可选同步和商业化分别验收。保留 [v1.2 技术基线](plans/ouki-2.0-ai-engine-roadmap.md) 作为性能、检索与记忆的对照依据。

## 旧代码处置

**一篇作品只走一条生成链路。** `canon` 管有出处的原作版本，`reading` 在指定阅读位置合并本篇规则、已采纳正文和人物认知。共用现有账号、项目、章节和模型接入。原作事实、本篇私设、用户手写资料分开存放，旧数据不得按名称自动变成原作事实。

以下路径相对 `backend/app/`，服务文件省略 `services/`，前端相对 `frontend/src/`。里程碑指上表的验收结果。下列退役门槛为拟定验收标准，尚未实测。T1–T8 已完成任务审查。T9–T10 将接入阅读界面、编辑器版本校验和原作资料面板。试读生成默认关闭，旧服务和表仍在保留期。

### 保留复用与冻结

| 决策 | 模块及文件 | 依据与边界 |
|---|---|---|
| 保留复用 | `models/project.py` 的项目、章节、历史版本，`api/routes/projects.py`、`chapters.py`，`pages/project-editor-page.tsx` | 已采纳正文和用户编辑仍在此落地。T6 所有已切换入口共用 `story_revisions.write_revision`，不再建一套作品表。 |
| 保留复用 | `llm_providers/`、`runtime_ai_config.py`、`step_model_router.py`、`model_cards.py`、`llm_resilience.py`、`llm_error_wrapper.py`、`ai_service.py` 的纯文本调用 | 统一凭据、模型路由、重试与流式协议。供应商层不选资料、不判剧情。 |
| 保留复用 | `text_utils.py`、`post_write_normalizer.py`，`continuity_checker_service.py`、`draft_reviser_service.py` 中可独立调用的检查和修正 | 沿用已有文本处理和规则，输入只能来自已筛选的快照。旧整章调度另见 R6。 |
| 保留复用 | `benchmarks/`、`scripts/benchmark_replay.py`（仓库根） | 留作同样本对照，退役后用固定结果和旧版本标签复现，不能为回放保留线上旧引擎。 |
| 冻结 | `characters`、`project_characters`、`world_settings` 的管理与关联，`api/routes/project_settings.py`、`project_asset_ai.py` | 属于用户的共享卡和作品资产，聊天、画像、原创仍依赖。保留编辑和导出，禁止扩建第二套原作库。仅退役 R1 的自动合并与注入。 |
| 冻结 | `api/routes/character_chat.py`、`character_chat_sessions`、`portrait_service.py`、`description_enhancement_service.py`、`langchain_agent/` | 独立功能保留，禁止为阅读器增加另一套上下文或工具链。聊天的记忆读取须随 R2、R3 改接。 |
| 冻结 | `api/routes/story_graph.py`、`pages/project-graph-page.tsx`、`pages/assets/graph-entities-panel.tsx`、`services/story-graph.ts` | 图谱查询和展示有独立用户。先保留查看能力，R5 单独验收替代数据源。 |
| 冻结 | `style_analyzer_service.py`、`genre_profiles/`、`genre_audit_config.py`、`ai_tell_detector.py`、`aigc_detector.py`、`doctor_service.py` | 现有写作工具独立维护，不进入首读、证据筛选或保存主流程。 |

冻结从本计划生效，待退役部分也按冻结管理。只接受安全、数据完整性、阻断性缺陷修复，以及有对应编号的拆分、计量、迁移和回归测试。禁止在冻结模块新增业务分支、提示词、配置开关或常驻双写。冻结功能若另行重启，先调整本表并说明谁负责同一职责。

### 替代后删除

每行只删除列出的旧职责。R1、R6 共用的取材分支和 R2、R3 共用的证据路径须等双方达标。通过专属门槛后才可停用对应入口，删除还须通过下文共同条件。未列为删除对象的公共接口、用户资产和存量数据继续保留。

| 编号与旧职责 | 替代路径与最早验收点 | 专属门槛 |
|---|---|---|
| R1 同名合并及全局设定直接注入。`project_settings.py`、`project_asset_ai.py` 的旧导入分支，`ai_service.py` 的旧角色和世界观拼接 | M1 验证 `canon_ingest.py` 预览，M3 验收 T10 预览及 `reading_context.py` 按项目选取，M4 验收存量入口切换 | 同名跨账号、跨版本、A/B 私设和重复导入用例全部通过，共享卡被隐式修改 0 次。旧客户端已迁移。 |
| R2 `chapter_memory_service.py` 的同步抽取、`chapters.py` 的旧刷新和记忆读写分支、`draft_observer_service.py` 的草稿触发刷新 | M2 由 `story_revisions.py`、`reading_jobs.py`、`reading_memory.py` 按章版本重算，M4 验收侧栏、聊天和旧 API 迁移 | 人工及来源不明内容 100% 可找回，乱序、重试、回改、撤销后过时结果生效 0 次。10/100/300 章低负载保存 p95 各 ≤ 1 秒。 |
| R3 `story_memory_service.py` 的全项目旧聚合及旧摘要直读 | M2 改由采纳事件触发 `reading_memory.py`，M4 验收 `reading_context.py` 和聊天改读有效版本 | 未采纳候选入库为事实 0 次。重排、删除和回改后，固定样本中的人物认知、未决伏笔和证据与从头重算一致率 100%。 |
| R4 `chapter_chunk_service.py` 的旧索引维护、`context_retrieval_service.py` 的近期候选兜底和旧召回入口 | M4 在 `reading_memory.py` 重建可定位片段，由 `reading_context.py` 先过滤时点再排序。可复用切分和词法评分 | 同一组 10 个早期伏笔定位 ≥ 8 且不少于旧版，30 例分别报告召回与入模，错版、未来、跨账号命中均为 0。 |
| R5 `story_graph_service.py` 的全量重建和旧图谱注入 | M4 可停模型侧注入。M4 后单独验收图谱页及实体面板从已采纳事件、关系和伏笔生成只读视图，再退役重建器与表 | 移除注入后沿用 R4 质量门槛，严重冲突不增加。两处界面和原 API 的实体、别名、关系、未决项及来源定位样本 100% 对齐，缺任一项则保留对应存储和维护。 |
| R6 `continuation_pipeline_service.py` 旧调度、`continuation_planner_service.py` 的旧规划分支、`ai_service.py` 旧直写取材、检查器及修订器的整章编排、`run_store.py` 的旧续写任务 | M2 用 `reader_stream.py`、`reader_actions.py` 承接，M3 切 Web，M4 验收编辑器、`api/routes/ai.py` 的生成、结果、订阅与调试入口及回放调用方 | 30 例同条件对照，盲评胜多于负、严重冲突不增加。剧透、越权、手写覆盖、重复采纳均为 0，断流恢复测试全过，旧任务已排空。保留通用生成、问答及共享运行存储的其他用途。 |

### 兼容期限与退役顺序

1. **M1–M3 过渡。** 设计中的“未绑定项目继续走旧流程”仅适用于尚未迁移的存量作品。保留 `source_work` 展示值。T10 预览项目归属、版本选择、私设和未识别资料。未确认前不改绑定、不后台双跑。
2. **M4 演练，验收后分批切换。** 先在副本验证，再由所有者确认。同人项目选定版本，原创或不想绑定的项目拟用同一阅读引擎的“仅本篇”模式，依据限于本篇资料和已采纳正文。该模式须单独验收，不能伪造原作或用空绑定推断已迁移。用显式迁移状态区别旧项目。M4 验收须包含两种模式的可用性验证，通过后停止新增旧链路项目。无法确认归属、离线或未选择的项目列入未迁移清单，保留原数据和访问权限。
3. **按编号停用。** 每轮发布核对全部项目、客户端、定时任务和直接查表点。每个编号须先满足专属条件，受影响项目 100% 完成迁移核对或经本人确认仅归档，未决项目为 0。停旧写、排空任务、切读，保留只读副本。切换失败暂停扩批，按项目恢复上一个通过隔离验证的版本，依据新正文重放增量。禁止把绑定项目回落到无过滤的旧生成。
4. **删代码。** 从停用后起算，发现依赖就重新计时。 连续 30 天且覆盖至少一个完整发布周期，目标旧分支调用、旧入口请求（含被拒绝的旧客户端请求）、待退役表的业务读写及在途任务均为 0，仓库中除待删实现、历史迁移和专用验证外无调用方。报告同时给出新路径成功量、覆盖项目数、监控完整度和隔离回放结果。无流量、缺日志或缺样本不能判通过。代码清理单独提交，回归通过后再考虑表。
5. **删表。** 代码退役后再跨一个完整发布周期，具备经验证的备份、恢复记录且未出现回退，才另开 Alembic 变更。共享表须等最后一个依赖编号通过。每次只处理已验收范围，禁止顺带级联清理。具体步骤见[切换与清理清单](docs/superpowers/plans/2026-12-30-ouki-fanfiction-reader.md#存量项目切换与清理)。
6. **到期处理。** T12 在 `docs/ouki-reader-release.md` 按 R1–R6 登记负责人、分母、实测值、阻塞项、回退点和下次复核日期。M4 后首个版本逐项决定清理或限期补齐。第二个版本仍被阻塞时，须明确选择有截止日的迁移任务或缩小范围、正式保留独立能力并重写边界。不得默认续期，也不得到期强删。

### 数据迁移与恢复

先在隔离副本按所有者、项目、章节、版本清点，记录主键映射、行数和内容校验值。备份并试恢复，找不到所有者或来源的记录隔离核查。迁移按项目可重试，切换前锁定预期版本，补齐增量并复核。正文、历史和用户输入逐项比对，派生数据按来源覆盖率和查询结果验证。差异未解释即暂停。

| 旧表 | 处理与风险 |
|---|---|
| `projects`、`chapters`、`chapter_versions`、`characters`、`project_characters`、`world_settings`、`character_chat_sessions` | 原位保留主键、关系和历史。用当前章建立版本基线，旧历史不一定含最新正文。共享卡不按名称迁移，显式选择的卡片和世界观只转为本篇规则预览，保留项目角色备注，防止删卡级联丢聊天。 |
| `chapter_memories`（R2） | 旧接口允许手改，缺少可靠来源标记。保留原始字段与 JSON，逐章提供本人可读、可导出的副本，确认后才转为本篇规则或笔记。可重算部分从已采纳正文重建，不能用新摘要覆盖原件。 |
| `project_story_memories`（R3） | 按章节顺序从有效版本重算。核对剧情线、未决项、世界规则和来源章，来源为空或无法重建的内容保留原件待核实，禁止整行当作原作证据。 |
| `memory_evidence_links`（R2、R3 及实际引用方） | `memory_kind + memory_owner_id` 为多态引用，先映射归属和来源章版本，再核对摘录、偏移和置信度，避免删章级联丢证。失配项隔离，未解释孤链为 0 后才能退旧映射。 |
| `document_chunks`（R4） | 仓库模型和迁移 `0007` 存文本、偏移与标签，现有检索为关键词评分，未见向量列。按有效章节版本重建并核对片段定位。上线前另查实库扩展、向量列和外部索引，若存在，登记模型、维度、归属和覆盖率，先并行建索引并验证切回，再单独退旧索引。 |
| `story_entities`、`story_events`、`story_relations`、`story_open_loops`（R5） | 保留旧 ID 映射、别名、人工属性和失去来源章的记录。先核对外部引用、关系端点及历史定位，不能因生成不再使用图谱就清表。 |

删表时同步检查 `models/project.py`、`models/__init__.py`、`core/init_db.py` 的启动建表与版本标记、外键及级联。追加迁移，保留历史迁移。空库、存量升级、重启均不得重建退役表。回退演练须从备份恢复并重放切换后写入，单纯降级表结构不能恢复内容。

## 历史参考

以下为早期工作台记录。Phase 1–3 用于追溯，后续风格、模板、协作、导出按需求重新排期，不与 M1–M4 并行执行。

### 工作台技术栈

### 前端

| 层 | 选型 |
|---|---|
| 框架 | React 19 + Vite |
| 语言 | TypeScript |
| 路由 | React Router v7 |
| UI 组件库 | shadcn/ui + Radix UI |
| 状态管理 | TanStack Query + React 局部状态 |
| HTTP 请求 | Axios |
| 样式 | Tailwind CSS v4 |

### 后端

| 层 | 选型 |
|---|---|
| 框架 | Python FastAPI |
| ORM | SQLAlchemy 2.0 + Alembic |
| 数据库 | PostgreSQL 16 |
| AI 集成 | openai SDK + anthropic SDK |
| 流式输出 | SSE |
| 验证 | Pydantic v2 |

---

### 工作台结构

```mermaid
flowchart TD
  A[Dashboard 首页] --> B[项目工作台]
  B --> C[章节编辑器]
  C --> D[AI 面板 · Pipeline 链路]
  B --> E[角色管理]
  B --> F[世界观设定]
  A --> G[AI 工具箱]
```

工作台已有能力包括
- 项目 / 章节管理
- Tiptap 富文本编辑器 + 自动保存
- AI 续写（旧链路 SSE 流式 + 新 Pipeline 链路）
- 版本历史查看与恢复
- 角色库 + 项目角色关联
- 世界观设定
- 章节级结构化记忆（ChapterMemory）+ 项目级长期记忆（ProjectStoryMemory）
- 正文分块与关键词检索
- 多阶段续写流水线：Planner → Retriever → Writer → Checker
- Pipeline 调试接口（`/api/ai/continuation/debug`）
- 多用户 JWT 认证与数据隔离

---

### 早期设计与进度记录

- [Phase 1 基础链路](plans/phase1-completed-summary.md) · [Phase 2 角色与世界观](plans/phase2-detailed-plan.md)
- [Phase 3 上下文工程](plans/phase3-context-engineering-plan.md) · [阶段记录](plans/phase3-progress.md)
- [续写流水线](plans/continuation-pipeline-design.md) · [记忆结构](plans/memory-schema-design.md) · [评测设计](plans/benchmark-design.md)
