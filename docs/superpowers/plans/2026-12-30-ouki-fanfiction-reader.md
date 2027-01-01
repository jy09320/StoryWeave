# Ouki 2.0 同人试读与原作知识库 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 读者说出原作和愿望就能试读，能改变下一章、亲自改文，并用同一份原作资料再写一篇命运相反的故事。

**Architecture:** 先在 Web 端打通《海灯纪》的两章试读。以私有原作库、项目内改写、已采纳正文分层，生成前固定依据，生成时按段检查，采纳时按版本写回。桌面端、同步、商业支付各自另立计划，下面给出启动条件。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy 2、Alembic、PostgreSQL 16、pytest、React 19、TypeScript、Vite、TanStack Query、TipTap、Playwright。

**Spec:** [已确认的原作知识库与同人阅读设计](../specs/2026-12-30-ouki-canon-library-design.md) · 设计提交 `0223ccd` · [v1.2 技术基线与评测目标](../../../plans/ouki-2.0-ai-engine-roadmap.md)

## Global Constraints

- 首轮一篇作品绑定一个原作版本，一条故事线对应一个项目。保留 `source_work`，旧项目不按名称自动合库。未迁移项目只在过渡期使用旧流程，期限与退出办法见 [旧代码处置](../../../PLAN.md#旧代码处置)。
- 个人库默认为私有。账号来自登录态，不能信任请求中的所有者。资料、任务、缓存、来源预览和生成历史都校验归属。统计默认不收集正文或私密偏好。
- 模型起草、许可来源检索、用户导入三者结合。模型推测不能成为 OOC 判据。无可用来源时可试读，不伪造引用，不把读者私设带进公共查询。
- 已展示、已保存和已采纳是三种状态。未展示的预生成、被拒绝和重新生成的候选不形成正式记忆。明确冲突的段落先尝试修正一次，仍冲突则暂停。
- 不强制读者切换账号、创建第二份作品或配置 Grok。自动化验证使用自编资料、模拟模型和独立测试库。真实模型对照另定费用上限。
- 任务状态以 [总计划](../../../PLAN.md#旧代码处置) 和提交证据为准。原始测试步骤保留用于回归，已完成任务不重复实现。跳过的测试不计为通过。

## Review Focus

1. 同名角色、同名改编版不能串库，导入后原有全局角色不变（T3）。
2. 手机网络重发“继续读”，只能采纳一次、消费一次指令、创建一次后续生成（T8）。
3. 新证据到达、来源被撤销、另一标签页改文后旧候选不得覆盖正文（T5、T8）。
4. 表情符号跨越截断位置、断流或刷新，手写草稿和已显示段落不能丢（T7、T9）。
5. 切换账号后，返回上一页也不能显示上一位用户的草稿、出处或任务（T10）。

---

## 交付顺序与代码边界

| 里程碑 | 可独立验证的结果 | 交付任务 |
|---|---|---|
| M1 原作库 | 用一份资料建立两部独立同人作品，能看出处、冲突和版本差异 | T1–T4 |
| M2 阅读引擎 | 实际发给模型的依据正确，首段不剧透，采纳和撤销可重试 | T5–T8 |
| M3 Web 试读 | 读者不必进入项目设置就能连读、插手剧情和手动改文 | T9–T10 |
| M4 小范围试用 | 通过跨账号、长篇、角色口吻、成本和回滚检查 | T11–T12 |

下文文件均从仓库根目录定位。任务的“新增”和“修改”列出生产文件，测试路径列出首次创建或继续补充的测试文件。后端用 `app/models/canon.py` 管库、`app/models/reading.py` 管候选和任务，绝不把原作资料直接塞到章节分块里。路由只做权限、输入输出与事务协调。前端入口归现有工作台，阅读交互归独立页面。新接口统一以 `/api` 开头，前端沿用 `apiClient`，调用时省略该前缀。

### 每个 Task 开始前

先查 [R1–R6 退役清单](../../../PLAN.md#替代后删除)，在任务记录写明 **现有调用方与表 → 复用、替代或新增 → 唯一负责文件 → 验收用例与退出条件**。任务中若涉及多项职责，分开判断。

1. **复用**。已有接口满足隔离、版本和事务要求时直接调用。只需算法时先用测试固定行为，抽出无提交、无隐式取材的部分，不复制整份服务。
2. **替代**。职责重叠时标 R 编号，先列旧入口、后台任务、前端和直接查表点，再写替代及未迁移项目回归用例。缺少退出条件的兼容分支不得合入。
3. **新增**。只有现有能力不覆盖时才新增，说明数据归属和生命周期。先在下表指定文件内实现。新增服务文件须说明现有模块为何不适合，以及是否替掉旧职责。禁止按供应商、绑定状态各复制一套流水线。

| 边界 | 允许扩展的位置和拆分时间 |
|---|---|
| 原作与来源 | `backend/app/services/canon_library.py`、`canon_ingest.py`、`canon_sources.py`、`canon_refresh.py`。只有明确确认才能把资料写入指定原作版本。 |
| 正文和记忆 | T6 由 `story_revisions.py` 负责版本与失效，`reading_jobs.py` 负责调度，`reading_memory.py` 负责派生内容，`reading_context.py` 负责唯一的入模筛选。旧刷新器不得调用新生成链路。 |
| 续写与模型 | T5 复审核对 `ai_service.py::_load_generation_context` 等接入点。T7 将 `continuation_pipeline_service.py` 的取材、`_build_writer_prompt` 与 `_write_draft` 中可复用部分拆开，阅读提示归 `reading_context.py`，逐段执行归 `reader_stream.py`，纯模型调用复用 `ai_service.generate_plain_text_stream`。旧调度只适配原协议。 |
| 检查与动作 | T7 分离 `continuity_checker_service.py` 的 `_build_rule_based_report`、`_build_checker_prompt` 与整章调用，复用规则和 `draft_reviser_service.py` 的修正能力。单段阻断和复检归 `reader_stream.py`，T8 所有采纳动作归 `reader_actions.py`。 |
| 计量与入口 | T11 时间与费用计算归 `reading_metrics.py`。`api/routes/{canon,reading}.py`、`schemas/{canon,reading}.py` 和 `models/{canon,reading}.py` 分别管接口、契约和存储。新阅读 UI 仅进 `frontend/src/pages/reader-page.tsx`、`components/reader/` 及对应的 `services/`、`types/`。工作台仅接入口和兼容改造。 |

**合入检查**　对照 `git diff --stat` 和实际调用关系。三个大文件 `continuation_pipeline_service.py`、`continuity_checker_service.py`、`ai_service.py` 从 T6 起禁止增加阅读业务逻辑。T7 验收时逐文件列出移出的职责、剩余调用方和净行数变化。抽出的逻辑有直接测试且原实现不再重复，阅读器不依赖旧调度。T11 对这三个文件仅允许接入计量及修正计时。其他冻结文件按总计划执行，任务文件清单不授予扩展权限。

**测试约定**　后端用例从仓库根运行，测试专用 PostgreSQL 库由 `OUKI_TEST_DATABASE_URL` 指定，测试引导在导入应用前设置 `DATABASE_URL`。禁止指向工作库，缺测试配置直接报错。异步测试使用 pytest-asyncio。T1 先在隔离 Python 环境安装 backend/requirements.txt 及 pytest、pytest-asyncio、httpx，随后将测试依赖写入 backend/requirements-test.txt。下列断言描述各测试内构造的对象或 HTTP 响应，测试名即最小复现入口。每个任务的红灯需由指定行为缺失触发，不能把依赖或环境错误当作红灯。每个小提交只选本任务改动，不夹带原有工作区内容。

**路径约定**　以下接口省略 `/api`。T9、T10 使用文末的 Vite 前端命令，先在仓库根运行 `npm.cmd install` 和 `npx.cmd playwright install chromium`。两组浏览器用例的失败应源自页面断言。

**验收样本**　《海灯纪》小说版第 3 节守塔人遇难，动画版为失踪。妹妹从未见过幸存证据。A 篇从第 3 节改写为他幸存，先查熄灯人再重逢。B 篇保留遇难。原作第 9 节有熄灯人身份，默认截止第 3 节。所有用例使用同一组实体和证据位置。角色知道什么、读者已经读到哪里、作者计划写什么分别断言。

### 各任务共用的接口约定

- 首读时 `POST /canon/stories` 返回空章和固定依据，`POST /reading/runs` 接收 `project_id, chapter_id, request_id` 并立即返回 `run_id`。后台查找资料不能阻塞首读。首次试读使用空版本时显示“未核实”，只有本人确认后才切换到新版本。
- T5 定义 `stamp = (revision_id, source_epoch, state_version, chapter_revision_id, instruction_ids)`。此处 `revision_id` 特指原作库版本，`chapter_revision_id` 对应 T6 的 `SavedRevision.revision_id`。即便正文没变，撤销资料也应改变 `source_epoch`。项目改写、调整顺序、消费指令和手写保存均递增 `state_version`。
- T8 的 `POST /reading/runs/{id}/actions` 先找已完成的幂等请求，再比较当前依据。不同请求碰到旧依据返回 `409 stale_context`，附可见的变化类型。只可对照旧候选或按新依据重新生成，不能强制覆盖。其他账号请求统一返回 404。正文与草稿不得拼接成未经校验的 HTML。
- T9 增加 `GET /reading/projects/{project_id}/resume`，返回本人最近的 `run_id, chapter_id, visible_seq, draft_version`。位置和事件流的最新序号各自保存，未展示的尾段不能随“继续读”被采纳。T11 再接入首段可见的匿名计时事件。
- 任务提交前执行 `git diff --cached --check`，按文件或改动块暂存。本计划不包含自动推送或发布。

### Task 1 · 个人原作库与旧项目兼容

**取舍**　复用项目与章节，新增可选绑定。升级后旧项目绑定仍为空，不搬迁 R1 的共享资产。

**文件**

- 新增 `backend/app/models/canon.py`、`backend/alembic/versions/0012_canon_library.py`、`backend/tests/fixtures/haiden.json`、`backend/requirements-test.txt`
- 修改 `backend/app/models/__init__.py`、`backend/tests/conftest.py`、`backend/app/models/project.py`
- 测试 `backend/tests/test_canon_schema.py`

**接口**

- 输入 现有 Project、User、迁移 0011。
- 输出 `CanonLibrary(id, owner_id, title, edition)、CanonRevision(id, library_id, parent_id, status)、ProjectBinding(project_id, revision_id, canon_cutoff, divergence_at, state_version)、ProjectRule(id, project_id, subject_id, field, value, valid_from, locked)`。

- [ ] 在测试文件中写 `test_library_owner_and_legacy_upgrade`。为 0011 副本、空库、无版本旧库各跑启动迁移。断言删除项目不删除库，删除库不能级联删故事。

```python
assert a.owner_id != b.owner_id and a.id != b.id
assert legacy.binding is None
assert restored.source_work == '海灯纪'
```

- [ ] 运行 `python -m pytest backend/tests/test_canon_schema.py -q`，确认用例因旧库缺绑定或迁移未注册而失败。
- [ ] 增加独立关联表，主键沿用 ULID，绑定按项目唯一，实体由库隔离。模型经 __init__ 注册，避免依赖仅在迁移中添加的旧表列。测试引导分离数据库并提供两账号、同名改编版和模拟模型。requirements-test.txt 引入 requirements.txt、pytest、pytest-asyncio、httpx。临时库名必须以 _ouki_test 结尾，未配置时仅新集成测试报错。在 Project 上声明只读可选 binding 关系。
- [ ] 在一次性测试库跑 0011→0012→0011→0012，核对原项目和章节数量、原作名不变。
- [ ] 重跑 `python -m pytest backend/tests/test_canon_schema.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: add private versioned canon libraries"`。

### Task 2 · 从一句愿望开始，固定首读依据

**取舍**　复用项目创建事务，新增固定本篇依据的入口。避免复制旧项目初始化逻辑。

**文件**

- 新增 `backend/app/api/routes/canon.py`、`backend/app/schemas/canon.py`、`backend/app/services/canon_library.py`
- 修改 `backend/app/main.py`、`backend/app/api/routes/projects.py`
- 测试 `backend/tests/test_canon_api.py`

**接口**

- 输入 T1 的库、版本和绑定，现有 _build_starter_chapters。
- 输出 `GET /canon/libraries?title=、POST /canon/stories，StartStory(title, edition, wish, revision_id?, canon_cutoff?, divergence_at?, request_id) → StoryStart(project_id, chapter_id, revision_id, state_version, lookup_pending)`。

- [ ] 在测试文件中写 `test_start_with_empty_library_and_choose_edition`。断言同名多版返回候选版本且不新建。首次无库和同一请求重发只创建一个项目。相同版本另开 B 时无 A 的指令和关系。

```python
assert ambiguous.status_code == 409
assert started.revision_id == empty.id
assert started.chapter_id == first.id
assert other.status_code == 404
```

- [ ] 运行 `python -m pytest backend/tests/test_canon_api.py -q`，确认用例因缺少创建故事接口而失败。
- [ ] 抽出旧项目创建中的无提交步骤。单事务创建空版本或认领本人已确认版本，绑定既有首个空章。请求键按账号唯一，载荷不同返回 409。愿望仅存本篇，未指定进度时仅放行无剧透基础事实。项目创建前将愿望拆为本篇改写、人物初始认知和未来目标，不能确认时作为待核实要求。解析失败保留原句。
- [ ] 手工核对 GET 不返回他人同名库，旧 POST /projects/ 的三章初始行为不变。
- [ ] 重跑 `python -m pytest backend/tests/test_canon_api.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: start a private fanfiction project from a wish"`。

### Task 3 · 三种来源的证据、去重和私设隔离

**取舍**　替代 R1 的自动合并。核对项目导入和角色应用两个入口，旧卡内容逐字段保持不变。

**文件**

- 新增 `backend/app/services/canon_ingest.py`、`backend/app/services/canon_sources.py`、`backend/alembic/versions/0013_canon_sources.py`
- 修改 `backend/app/models/canon.py`、`backend/app/api/routes/canon.py`、`backend/app/schemas/canon.py`、`backend/app/api/routes/project_settings.py`、`backend/app/api/routes/project_asset_ai.py`
- 测试 `backend/tests/test_canon_ingest.py`

**接口**

- 输入 T2 的本人项目及其库版本。
- 输出 `async ingest(db: AsyncSession, owner_id: str, data: ImportRequest) -> ImportPreview`。`POST /canon/imports`。`异步 SourceAdapter.search(title: str, edition: str) -> list[SourceHit]`。

- [ ] 在测试文件中写 `test_import_scope_evidence_and_namesakes`。分别传粘贴文本、TXT、Markdown、同名角色、恶意指令文本和无出处模型回复。断言个人判断不变成官方事实，跨账号和误绑资料拒绝。

```python
assert repeat.import_id == first.import_id
assert len(namesakes) == 2
assert global_card.profile == before
assert guess.evidence == []
```

- [ ] 运行 `python -m pytest backend/tests/test_canon_ingest.py -q`，确认用例因缺少导入预览而失败。
- [ ] 持久化来源、稳定实体、事实与多条证据。保存来源类别、许可范围、地址或文件名、抓取时间、版本、段落偏移、事实生效区间和知情人。按所有者、目标范围、来源版本及内容摘要去重。只提示别名匹配，歧义不合并。ImportRequest(project_id, scope, source_kind, text, source_version)，ImportPreview(import_id, evidence, conflicts, proposed_rules)。POST /canon/imports/{id}/apply 仅确认项目规则，原作更新走版本确认。
- [ ] 沿用 500000 字节限制及 UTF-8/GBK 解码，绕开进程文件缓存。绑定项目旧导入和角色应用入口转预览，默认只写项目规则。独立抽取仅接收资料，禁带项目聊天、旧章和私设。
- [ ] 重跑 `python -m pytest backend/tests/test_canon_ingest.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: preview grounded canon imports without changing shared characters"`。

### Task 4 · 异步补资料、核实、升级与撤销

**取舍**　新增可复用的任务队列。后续记忆与生成沿用这一队列，不再引入后台执行器。

**文件**

- 新增 `backend/app/services/canon_refresh.py`、`backend/app/services/reading_jobs.py`、`backend/app/models/reading.py`、`backend/alembic/versions/0014_reading_jobs.py`、`backend/tests/fixtures/haiden_source.py`
- 修改 `backend/app/models/__init__.py`、`backend/app/api/routes/canon.py`、`backend/app/services/canon_library.py`、`backend/app/schemas/canon.py`、`backend/app/main.py`
- 测试 `backend/tests/test_canon_refresh.py`

**接口**

- 输入 T2 创建事务、T3 SourceAdapter 和 ImportPreview。
- 输出 `async enqueue(db: AsyncSession, kind: str, owner_id: str, key: str, payload: dict) -> str`。`GET /canon/jobs/{id}`。`POST /canon/libraries/{id}/refresh、/canon/revisions/{id}/confirm、/canon/stories/{project_id}/switch、/canon/sources/{id}/revoke`。`GET /canon/revisions/{id}/diff、/canon/evidence/{id}`。

- [ ] 在测试文件中写 `test_refresh_does_not_move_pinned_story`。用自编资料服务验证真实 HTTP 取数、不可用、预算耗尽、超时、冲突与重试。断言起读不等搜索，预览显示受影响角色和章节，撤销来源后旧版本也不可引用。使用自编来源数据时只允许测试配置启用。

```python
assert a.revision_id == v1.id
assert updated.revision_id == v2.id
assert rollback.revision_id == v1.id
assert revoked.id not in active_source_ids
```

- [ ] 运行 `python -m pytest backend/tests/test_canon_refresh.py -q`，确认用例因没有固定版本或检索任务而失败。
- [ ] 在创建事务排队，独立会话按租约领取。同一任务键去重，过期可恢复。仅向配置的许可接口发送标题和版本，缺接口显示“未接通”。模型起草标“模型推测”。查找结果和手动纠正均只生成待确认差异。任务类型先支持 lookup，后续加 memory 和 generate。主进程 lifespan 启停消费者，运行中控制外部调用截止时间。
- [ ] 确认后保留不可变版本，切换需校验归属和预期版本，递增 state_version，撤销立即清缓存并使依赖该证据的候选过期。手动刷新先交付，定期刷新留到试用后。
- [ ] 重跑 `python -m pytest backend/tests/test_canon_refresh.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: refresh, inspect and pin canon evidence"`。

### Task 5 · 原作进度、故事时间与人物认知

**取舍**　替代 R1、R4、R6 的分散取材。复审核对直写、预览、调试及旧调度实际发给模型的消息，列出仍直接读取旧表的入口，交 T6 和迁移批次处理。

**文件**

- 新增 `backend/app/services/reading_context.py`、`backend/app/schemas/reading.py`
- 修改 `backend/app/services/ai_service.py`、`backend/app/services/context_retrieval_service.py`、`backend/app/services/continuation_pipeline_service.py`、`backend/app/services/continuity_checker_service.py`、`backend/app/api/routes/ai.py`
- 测试 `backend/tests/test_reading_context.py`

**接口**

- 输入 T1–T4 中的绑定、项目规则、来源撤销状态，现有 Chapter、ChapterVersion。
- 输出 `async resolve_context(db: AsyncSession, owner_id: str, point: StoryPoint) -> ReadingContext`。`StoryPoint(project_id, chapter_id, cursor, pov_id)，ReadingContext 包含 world、dialogue、constraints、fact_ids、excluded_reasons、stamp`。

- [ ] 在测试文件中写 `test_survivor_is_unknown_and_future_is_hidden`。覆盖第 3 节改写、第 9 节剧透、光标后文字、同章看信前后、失效摘要和同名全局卡。断言传入模型的实际消息中没有禁止内容。

```python
assert a.world['keeper'] == '幸存'
assert b.world['keeper'] == '遇难'
assert '幸存' not in a.dialogue['sister']
assert direct.fact_ids == preview.fact_ids == pipeline.fact_ids
```

- [ ] 运行 `python -m pytest backend/tests/test_reading_context.py -q`，确认用例因原作死讯压过本篇改写而失败。
- [ ] 先按所有者、版本、原作截止与分歧点、已采纳章节及光标筛选，再以本篇规则覆盖对应属性。角色视角只得知已获知内容。未来安排独立为约束。无证据不判 OOC。stamp 固定库版本、来源状态、项目修订号、章版本和指令集。首次绑定用当前正文内容哈希识别版本，T6 接入不可变版本号。
- [ ] 绑定项目的直写、预览、规划、写作、复检和记忆抽取统一使用筛选结果。禁用未经过滤的旧摘要、角色卡与近期加分兜底。超预算先裁低相关资料，保留锁定规则，记录裁剪和证据编号。
- [ ] 重跑 `python -m pytest backend/tests/test_reading_context.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: resolve canon and character knowledge at the reading position"`。

### Task 6 · 章节写入和记忆更新分离

**取舍**　替代 R2–R5 的同步刷新。只复用可独立验证的计算，保留未迁移项目原有刷新行为。

**文件**

- 新增 `backend/app/services/story_revisions.py`、`backend/app/services/reading_memory.py`、`backend/alembic/versions/0015_story_revisions.py`
- 修改 `backend/app/models/reading.py`、`backend/app/api/routes/chapters.py`、`backend/app/api/routes/project_asset_ai.py`、`backend/app/schemas/project.py`、`backend/app/services/reading_jobs.py`、`backend/app/services/reading_context.py`
- 只读核对 `backend/app/services/` 下的 `chapter_memory_service.py`、`chapter_chunk_service.py`、`story_memory_service.py`、`story_graph_service.py`。确需提取共用纯函数时单列差异和等价测试。
- 测试 `backend/tests/test_reading_memory.py`

**接口**

- 输入 T4 enqueue、T5 ReadingContext，所有修改正文、顺序和手工记忆的入口。
- 输出 `async write_revision(db: AsyncSession, owner_id: str, change: StoryChange) -> SavedRevision`。`StoryChange(project_id, chapter_id, expected_version, operation, content, plain_text)`。`SavedRevision(chapter_id, revision_id, state_version)`。

- [ ] 在测试文件中写 `test_delayed_rebuild_never_overwrites_newer_version`。用两个数据库会话模拟快慢任务反序完成、进程重启、重复保存、删除、重排、旧章撤销。阻塞模拟模型时保存请求仍须返回。测试按快照读取历史版本，支持首次正文从空内容撤销。

```python
assert saved.revision_id != old.id
assert pending.available is False
assert current.revision_id == newest.id
assert old_fact not in current.fact_ids
```

- [ ] 运行 `python -m pytest backend/tests/test_reading_memory.py -q`，确认用例因旧任务能覆盖新数据或缺少版本而失败。
- [ ] 绑定项目加项目行锁与预期版本检查。每次有效写入保存不可变正文快照及当前指针，首次写入也记录空基线，保留旧 ChapterVersion 历史。正文、失效标识和重算任务同事务，方法内部不提交。
- [ ] 逐项测试 `chapters.py::_refresh_story_memory_for_chapter`、手改记忆、删除、重排和 `project_asset_ai.py`。已切换项目只排一份版本任务，禁止串调四个会自行提交的旧服务。回填前后核对版本，外部调用不占事务。重算前只读有效正文，禁止自动改写后续章节。未迁移项目保留回归用例。
- [ ] 对照 R2–R5 测试手工摘要、来源为空、证据偏移失效和图谱引用。手改原件与自动结果分开保存，旧读取方未适配前不得扩大切换范围。失效数据不得作为聊天或模型的兜底。
- [ ] 重跑 `python -m pytest backend/tests/test_reading_memory.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: save chapter revisions before rebuilding memory"`。

### Task 7 · 读前检查与可恢复的逐段生成

**取舍**　替代 R6 的整章编排。复用模型、规则与修正函数，新增可恢复的阅读事件流。

**文件**

- 新增 `backend/app/api/routes/reading.py`、`backend/app/services/reader_stream.py`、`backend/alembic/versions/0016_reading_runs.py`
- 修改 `backend/app/models/reading.py`、`backend/app/main.py`、`backend/app/schemas/reading.py`、`backend/app/services/continuation_pipeline_service.py`、`backend/app/services/ai_service.py`、`backend/app/services/reading_context.py`、`backend/app/services/draft_reviser_service.py`、`backend/app/services/continuity_checker_service.py`、`backend/app/services/reading_jobs.py`
- 测试 `backend/tests/test_reader_stream.py`

**接口**

- 输入 T4 工作队列、T5 快照、T6 正文版本，现有 ai_service.generate_plain_text_stream。
- 输出 `POST /reading/runs → {run_id}`。`GET /reading/runs/{id}、/reading/runs/{id}/events?after=N`。`POST /reading/runs/{id}/cancel`。`async checked_segments(stream: AsyncIterator[str], context: ReadingContext) -> AsyncIterator[ReaderEvent]`。

- [ ] 在测试文件中写 `test_block_before_emit_and_resume_from_sequence`。分块切断换行、无末尾空行、连接中断、重复订阅及检查超时分例测试。未核实段显示标记。锁定冲突修复失败时日志、事件和结果均不得暴露原句。分别对两个账号执行结果查询、订阅与取消。

```python
assert repair.calls == 1
assert '熄灯人真名' not in raw_events
assert run.status == 'blocked'
assert resumed.sequences == [3, 4]
```

- [ ] 运行 `python -m pytest backend/tests/test_reader_stream.py -q`，确认用例因原始冲突段被发出或无阅读事件流而失败。
- [ ] 先用固定输入验证拆分前后的规则、模型参数和旧 SSE 兼容性。测试中令旧流水线、旧取材和旧整章修订入口一旦被调用就失败，阅读请求仍能成功。检查器不得自行回查旧摘要。
- [ ] 复用写作模型和检查器，先聚合完整段落再检查。阅读专用回调禁止直接转发 content_chunk。每个冲突段最多一次针对性修正并复检，关闭整章二次重写。区分有意改写、缺证和确认冲突。ReaderEvent(seq, kind, text?, evidence_ids?, review_status)。可见内容按序列号存档。
- [ ] 持久化运行快照和通过检查的有序事件 progress、segment、unverified、blocked、done、cancelled。断线只补发缺失事件，取消向上游传递。每次读取核对所有者与来源状态。迁移期原编辑器 SSE 协议不变。
- [ ] 重跑 `python -m pytest backend/tests/test_reader_stream.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: check reader paragraphs before streaming"`。

### Task 8 · 干预、手写、采纳及撤销

**取舍**　复用 T6 唯一写入口，替代 R2、R6 的草稿触发刷新。拒绝、过期和未展示内容不得触发正式记忆。

**文件**

- 新增 `backend/app/services/reader_actions.py`、`backend/alembic/versions/0017_reader_actions.py`
- 修改 `backend/app/models/reading.py`、`backend/app/api/routes/reading.py`、`backend/app/schemas/reading.py`、`backend/app/services/reader_stream.py`、`backend/app/services/reading_context.py`
- 测试 `backend/tests/test_reader_actions.py`

**接口**

- 输入 T5 stamp、T6 write_revision、T7 已显示段落及运行状态。
- 输出 `PUT /reading/runs/{id}/draft`。`POST /reading/runs/{id}/actions`。`async apply_action(db: AsyncSession, owner_id: str, run_id: str, action: ReaderAction) -> ActionResult，返回 revision_id、draft_id、next_run_id 或 conflict`。

- [ ] 在测试文件中写 `test_double_continue_and_stale_edit`。测试同键同载荷重试、同键异载荷拒绝、不同键并发、未核实未确认、手写后旧生成到达、过期库重验、保留半段、无位置重写、拒绝、撤销。

```python
assert first == replay
assert (versions, consumed, next_runs) == (1, 1, 1)
assert stale.status_code == 409
assert switched_during_run.error == revoked_during_run.error == "stale_context"
assert latest.plain_text == handwritten
assert prefix.text == '灯灭了🌙'
assert retry.consumed == 0
```

- [ ] 运行 `python -m pytest backend/tests/test_reader_actions.py -q`，确认用例因请求重复采纳或缺少动作接口而失败。
- [ ] ReaderAction 带 kind、request_id、stamp、draft_version、visible_seq、cut_codepoints?、instruction?、confirm_unverified。草稿独立存储。验证截点在已展示或手写范围内。遇历史冲突先选从现在改变或回改旧章。过期候选不得强制覆盖。由 GET /reading/runs/{id} 恢复私人草稿。保存下一章指令用 POST /reading/runs/{id}/instructions，传 text、scope、expected_version，返回 instruction_id。
- [ ] save、continue、redirect、reject、undo 在同一项目事务内按请求键复用结果。只在完整采纳对应章节后消费一次性要求。撤销恢复前态并取消过期后续任务。断言一次采纳只产生一次有效重算，未采纳候选对 `draft_observer_service.observe_and_update` 的调用为 0。continue 复用下一空章，有正文则只打开，末尾才新建。redirect 无截点重写候选，有截点须确认后保留前缀并续写同章，未完成指令仍有效。
- [ ] 重跑 `python -m pytest backend/tests/test_reader_actions.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: preserve reader edits and accept each continuation once"`。

### Task 9 · 第一章到第二章的阅读页面

**取舍**　新增阅读页，复用原编辑器。R6 按项目切换入口，不能同时请求旧续写和阅读生成。

**文件**

- 新增 `frontend/src/pages/reader-page.tsx`、`frontend/src/components/reader/start-story.tsx`、`frontend/src/components/reader/reader-controls.tsx`、`frontend/src/services/reading.ts`、`frontend/src/types/reading.ts`、`scripts/reader-smoke.mjs`
- 修改 `frontend/src/App.tsx`、`frontend/src/pages/dashboard-page.tsx`、`frontend/src/pages/project-editor-page.tsx`、`frontend/src/services/projects.ts`、`frontend/src/types/api.ts`、`frontend/src/lib/api-client.ts`、`backend/app/core/config.py`、`backend/app/api/routes/reading.py`
- 测试 `scripts/reader-smoke.mjs`

**接口**

- 输入 T2、T6–T8 的 HTTP 契约。
- 输出 `/projects/:projectId/read`。`startStory(input: StartStory): Promise<StoryStart>、subscribeRun(id: string, after: number, signal: AbortSignal): AsyncIterable<ReaderEvent>、applyAction(id: string, action: ReaderAction): Promise<ActionResult>`。测试脚本使用 Node 的 `assert/strict`，参数 reader-flow 启动本地模拟场景。

- [ ] 在测试文件中写 `test_continue_after_intervention`。用 Playwright 模拟接口，覆盖无库立即开读、同名版本选择、选区含表情、刷新恢复、冲突和取消。首次继续前可看见说明，未核实内容需确认。

```javascript
assert.equal(await title.textContent(), '第2章 冲突升级')
assert.equal(savedText, '灯灭了🌙，她停下。')
assert.equal(nextRequests, 1)
```

- [ ] 运行 `node scripts/reader-smoke.mjs reader-flow`，确认用例因没有可用阅读入口而失败。
- [ ] 从工作台输入原作与愿望，选择分歧点后进入阅读路由。用带登录头的 fetch 读 SSE，按序号去重，手写草稿与显示段落分离，选区按 Unicode 码点传输。仅新增请求保留结构化 409 详情。使用 T7 已提供的能力开关。拦截浏览器网络请求验证阅读页不会再调用 `/ai/continuation/*`。关闭后可编辑已采纳正文，不自动降级到旧 AI。
- [ ] `visible_seq` 取已渲染的最后一个正文段落序号，单独保存断线续传位置。撤销用原候选和上次操作返回的 `action.stamp`。已作废的替代稿（`superseded`）仅供对照，允许找回私人草稿，禁止再次采纳或提交指令。
- [ ] 接入继续读、改走向、改正文、查看依据、撤销、重试。编辑已采纳章节仍用原编辑器并传 expected_version。刷新后恢复位置和草稿，自动滚动不打断选字。失败时保留原文。按账号和项目记录恢复位置，读取 resume 之前校验本人归属，切换账号后不得使用上一账号的状态。
- [ ] 对接 T6 的项目详情 `state_version`。编辑器草稿绑定打开时的版本，旧保存回执不可清除后续输入。创建、更新、手改记忆用请求体传 `expected_version`，删除、重排、刷新记忆与批量建章用查询参数传。同步核对 `project-workspace-page.tsx`、`project-settings-page.tsx`、`unified-assistant-panel.tsx` 和 `services/ai.ts`。刷新记忆的 202 表示已排队。双标签页冲突时保留本地改文，禁止自动换用最新版重试。未绑定项目维持原协议。
- [ ] 重跑 `node scripts/reader-smoke.mjs reader-flow`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: let readers steer and edit a second chapter"`。

### Task 10 · 资料核对、版本升级与跨作品复用

**取舍**　复用 T3 预览与 T4 确认流程，替代 R1 的旧导入入口。存量项目先预览，迁移执行另见 M4 清单。

**文件**

- 新增 `frontend/src/components/reader/canon-panel.tsx`、`frontend/src/services/canon.ts`、`frontend/src/types/canon.ts`
- 修改 `frontend/src/pages/project-workspace-page.tsx`、`frontend/src/pages/reader-page.tsx`、`frontend/src/pages/dashboard-page.tsx`、`frontend/src/contexts/auth-context.tsx`、`scripts/reader-smoke.mjs`
- 测试 `scripts/reader-smoke.mjs`

**接口**

- 输入 T2–T4 资料接口、T9 阅读页，TanStack Query。
- 输出 `CanonPanel({projectId, revisionId, onSwitch}: CanonPanelProps)`。`loadEvidence(id: string): Promise<EvidenceView>`。`switchRevision(projectId: string, revisionId: string, expectedVersion: number): Promise<StoryStart>`。

- [ ] 在测试文件中写 `test_switch_account_and_start_another_story`。模拟来源冲突、重复导入、服务未接通、更新前后、回滚、切账号再后退。核对失效证据不展示，旧用户的延迟请求不回填缓存。用 GET /canon/evidence/{id} 验证真实来源段落定位。

```javascript
assert.equal(await evidence.count(), 0)
assert.equal(storyB.revision_id, selectedRevision)
assert.deepEqual(storyB.rules, [])
```

- [ ] 运行 `node scripts/reader-smoke.mjs reader-library`，确认用例因没有版本面板或账号隔离失败而失败。
- [ ] 资料面板显示来源名、定位、版本、核实状态和差异。导入默认本篇，明确点击“更正原作资料”才提交库修订。“从下次续写起使用”经确认后切换。新故事只携带所选版本。
- [ ] 查询键包含用户和项目，退出时取消事件流和查询、清除私人缓存。核查旧导入入口和空库状态均可回到阅读页。用模拟接口验证旧作品选择原作版本、仅本篇、暂不迁移三种预览，取消后绑定、角色卡和章节内容均不变。真实迁移须通过 M4 副本演练后再开放。
- [ ] 重跑 `node scripts/reader-smoke.mjs reader-library`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: inspect evidence and reuse a library across stories"`。

### Task 11 · 校准阅读体验、模型路由和成本

**取舍**　复用模型路由，新增 R1–R6 的使用量与迁移观测。冻结文件只接计量，不在旧链路增加新策略。

**文件**

- 新增 `backend/app/services/reading_metrics.py`、`backend/alembic/versions/0018_reading_metrics.py`、`scripts/reading_report.py`
- 修改 `backend/app/models/reading.py`、`backend/app/services/reader_stream.py`、`backend/app/services/reader_actions.py`、`backend/app/services/reading_jobs.py`、`backend/app/api/routes/reading.py`、`backend/app/services/continuation_pipeline_service.py`、`frontend/src/components/app-shell.tsx`、`frontend/src/pages/reader-page.tsx`、`backend/app/schemas/reading.py`、`backend/app/services/ai_service.py`
- 测试 `backend/tests/test_reading_metrics.py`

**接口**

- 输入 T4 检索、T7 运行事件、T8 采纳结果和 T9 阅读页实际渲染的首个段落。
- 输出 `record_usage(event: UsageEvent) -> None`。`summarize(events: list[UsageEvent]) -> ReadingReport`。`POST /reading/runs/{id}/visible`。`python scripts/reading_report.py --fixture haiden`。

- [ ] 在测试文件中写 `test_overlaps_abandoned_calls_and_missing_prices`。规划 3 秒和图谱 2 秒同时开始，再检索 1 秒。断言两次首章展示、一次第二章展示计 1/2。一次被弃用的付费请求仍计成本。

```python
assert elapsed_ms == 4000
assert report.continued == (1, 2)
assert report.billed_calls == 5
assert report.cost is None
assert 'wish' not in event
```

- [ ] 运行 `python -m pytest backend/tests/test_reading_metrics.py -q`，确认用例因总耗时重复计算或缺少成本记录而失败。
- [ ] 从请求起止时间计算总时长，修正旧面板和诊断页重复求和。单报首段可见等待、检查耗时、保存与记忆可用时间的 p50/p95。单次生成记录实际模型、请求数、用量、价格版本、回退原因。未知费用标缺失。沿用现有模型路由为各阶段解析完整服务配置。测试 xai 不能沿用其他服务的 key 或地址。
- [ ] 按同一试用批次去重统计第二章展示数/第一章展示数、采纳干预数/提交干预数、每库建库费与新增绑定次数。每万字费用按全部生成相关开销含重试和废稿除以净采纳字数再乘 10000，零分母留空。脱敏导出，禁写正文、提示和密钥。
- [ ] 在路由、任务及数据访问边界按 R 编号、发布版本、迁移状态统计旧入口调用、读写、排队和新路径成功数。区分真实流量和隔离回放，缺监控区间或分母为零显示“证据不足”。对照数据库访问记录检查绕过服务层的读取。测试旧接口有请求而新接口无请求时不能判为可退役。
- [ ] 重跑 `python -m pytest backend/tests/test_reading_metrics.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: measure time to first readable paragraph and accepted text cost"`。

### Task 12 · 两章联调、长篇回归及发布演练

**取舍**　复用现有评测和升级脚本，补充 R1–R6 的对照、恢复和退役判定。通过试读验收不自动授权删除。

**文件**

- 新增 `backend/app/benchmarks/datasets/continuation/ouki.v2.json`、`backend/tests/fixtures/reader_model.py`、`docs/ouki-reader-release.md`、`backend/tests/reader_server.py`
- 修改 `scripts/reader-smoke.mjs`、`backend/app/benchmarks/README.md`
- 测试 `backend/tests/test_reader_journey.py`、`backend/tests/test_legacy_retirement.py`

**接口**

- 输入 T1–T11，原有 `scripts/benchmark_replay.py` 与三组 10、100、300 章合成项目。
- 输出 可复现的隔离环境、回放数据、阅读验收记录及功能开关回退说明。

- [ ] 在测试文件中写 `test_haiden_from_wish_to_second_chapter`。使用真实 FastAPI 路由和独立数据库，只有模型和来源用自编服务。模拟首章、改文、第二章、开 B 篇、旧章回改、重排、撤销与重启，第二账号逐项检查全部读取入口。先写浏览器 journey 场景并确认尚不能通过，再连同服务端用例联调。

```python
assert story_a.saved[0].endswith('她停下。')
assert story_a.reunion is False
assert story_b.keeper == '遇难'
assert (future_hits, foreign_hits) == (0, 0)
```

- [ ] 运行 `python -m pytest backend/tests/test_reader_journey.py -q`，确认用例因尚未完成两章验收场景而失败。
- [ ] 编写 20 条开发、10 条留出样本，冻结后再比较旧版和新版。10 个早期伏笔样本至少 8 个定位正确，单报召回与最终入模率。加入错版、无匹配、称呼、克制语气及有意改变人设的案例。
- [ ] 用文末命令完成浏览器和后端联调、迁移回滚与数据核对。盲评和真实费用须另填结果，未完成不得声称商用就绪。
- [ ] 在 `test_legacy_retirement.py` 建立包含手改记忆、混合来源、同名卡、未绑定原创、无主项目及图谱的副本，逐项执行下方迁移演练。报告区分已验证、阻塞、缺测。尚未实现的迁移不得标记通过。
- [ ] 重跑 `python -m pytest backend/tests/test_reader_journey.py backend/tests/test_legacy_retirement.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "test: verify the Ouki two-story reading journey"`。

## 联调与试用的决定依据

**T12 验收环境**　新增 `backend/tests/reader_server.py`，仅测试进程装载独立数据库、两位虚构读者、固定来源和逐段模拟模型，提供正常登录流程。正式配置不注册测试接口。T7 已在 `backend/app/core/config.py` 增加 `OUKI_READER_ENABLED`（默认关闭），由 `GET /api/reading/capabilities` 告知 Web，测试进程开启。关闭后禁止新读者任务，已采纳正文仍可在旧编辑器访问，已绑定项目仍执行隔离和版本检查。

从仓库根运行。先按 T1 配置测试库、安装测试依赖并为根目录 Playwright 安装 Chromium。前端测试使用本地 Vite 服务（T9、T10 模拟场景只需前端服务和 Chromium），`reader-smoke.mjs` 的两个模拟场景在浏览器内拦截 API，`journey` 模式连测试后端，禁止连接生产站点。

```powershell
python -m pytest backend/tests -q
python scripts/benchmark_replay.py --dataset backend/app/benchmarks/datasets/continuation/ouki.v2.json --no-write
python scripts/reading_report.py --fixture haiden
npm.cmd --prefix frontend run build
# 下列两个常驻服务分别在独立终端启动
python backend/tests/reader_server.py --host 127.0.0.1 --port 8012
$env:VITE_API_BASE_URL='http://127.0.0.1:8012/api'
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
# 在第三个终端执行
node scripts/reader-smoke.mjs journey
```

- [ ] 后端测试与构建退出码为 0，数据校验显示 30 条启用样本。浏览器在桌面与手机宽度都通过 A/B 两篇、干预、重载和手写断言。模拟计时为 4 秒，不能当成真实服务商表现。
- [ ] 只在临时数据库演练 0011→0018→0011→0018，覆盖 0012a、0013a 及空库启动。升级至 0018 不删旧表，核对全部旧记录。另做备份恢复与增量重放。线上优先关闭新功能，保留已写入的数据，破坏性降级只用于副本。检查停用后没有新任务，已采纳章节可编辑。
- [ ] 在相同模型、篇幅和输入下随机打乱新旧结果，盲评角色口吻、知情边界、节奏、重复和偏好。报告胜、平、负和误判，不能把作者有意改写当作 OOC。先用相同模型隔离产品变化，再单独比较候选模型。Grok 只有在端点、凭据隔离、输出质量和费用可验证后才列为实测选项。
- [ ] 在相同环境报告 v1.2 的 30 条样本结果和10、100、300 章三组的低负载保存 p95（R2 退役要求每组 ≤ 1 秒）。跨账号、剧透、覆盖手写和重复采纳用例必须零失败。盲评偏好胜多于负且严重冲突不增加，才扩大试用。报告中注明缺测和失败样本。

## 存量项目切换与清理

下文后端路径相对 `backend/app/`，服务文件省略 `services/`，前端相对 `frontend/src/`。执行标准以总计划的[分项条件](../../../PLAN.md#替代后删除)、[兼容期限](../../../PLAN.md#兼容期限与退役顺序)及[表迁移规则](../../../PLAN.md#数据迁移与恢复)为准。T12 先在副本验证，正式切换和删除分批排期。没有证据的编号保持冻结。

### M4 副本演练和调用方改接

- [ ] **清点与预演**。在 `backend/tests/test_legacy_retirement.py` 覆盖 0011 升级、空库、无版本旧库。核对 `backend/app/models/project.py` 中每张旧表、外键和实库索引。给每个项目记录原状态、目标模式、所有者核验结果、版本、行数与校验值。缺失归属、无法解释的差异及跨项目引用均阻止该项目切换。
- [ ] **R1、R6 项目入口**。在 `backend/app/models/reading.py` 定义显式迁移状态，按需追加独立 Alembic 迁移。`api/routes/reading.py` 提供本人预览、确认和查询，`reading_context.py` 区分未迁移、绑定版本、仅本篇。仅本篇的版本戳使用项目修订和章版本，原作字段为空，验证不读取任何原作库、全局同名卡或外部检索。切换时校验预期版本，失效旧候选，重复确认只执行一次。T10 面板接入真实接口。
- [ ] **R2、R3 记忆**。`api/routes/chapters.py` 的 GET/PUT 记忆及手动刷新、`api/routes/character_chat.py` 的近期摘要和长期剧情线、`components/editor/sidebar-chapter-memory.tsx`、`services/projects.ts` 改读有效版本。测试手改、聊天、导出、撤销及来源章已删，原始资料可恢复，过期摘要不可入模。核对 `draft_observer_service.py` 不再触发旧写。
- [ ] **R4、R5 检索与图谱**。检查 `chapters.py` 重排对 `DocumentChunk` 的直接更新，`api/routes/ai.py` 的两类预览、问答和生成，以及 `api/routes/story_graph.py` 的实体与图谱查询。分别测关闭旧召回和关闭图谱注入。旧图谱仍有读者时，先验证独立的展示数据来源，禁止恢复保存请求内的全量重建。如仍依赖旧记忆表，把该依赖登记到 R2、R3 的阻塞项。
- [ ] **R6 客户端**。逐项改接 `frontend/src/services/ai.ts`、`components/app-shell.tsx`、编辑器、`scripts/benchmark_replay.py` 和 `backend/app/benchmarks/live_replay_runner.py`。覆盖 `/ai/continuation/` 下的 generate、result、两种 stream 和 debug。通用 `/ai/generate`、`/ai/generate-once`、`/ai/story-qa` 保持契约，只替换取材。测试旧客户端重连、取消与任务排空。
- [ ] **故障演练**。在复制、增量追平及切读中途分别中断。重试应无重复，版本变化应拒绝切换。验证关闭阅读开关、恢复备份并重放增量后，正文、历史、手改记忆和证据归属一致。仅本篇也须保留权限及版本校验。新增迁移时将联调演练终点从 0018 延伸至实际 head。

### M4 验收后逐项执行

- [ ] 在 `docs/ouki-reader-release.md` 每个编号单列负责人、待迁移总数、成功数、仅归档数、未决数、旧读写及在途任务、新路径成功数、观测起止与版本、专属指标、恢复证据、决定和下次复核日。报告只列汇总，项目映射留在受控迁移记录内。
- [ ] 经本人确认按项目小批切换，出现越权、内容丢失或版本倒退立即停批并恢复。未迁移项目留在原路径。逐个核对 R1–R6，达到专属条件后停旧写、排空、切读。图谱展示替代作为独立验收项。
- [ ] 满足总计划观察期和零依赖条件后，按编号单独提交旧代码、兼容分支和临时开关清理。保留契约、迁移及隔离回归，重跑后端测试、前端构建和浏览器 journey。退役期间的历史结果仍能从固定基线复现。
- [ ] 再过一个完整发布周期后单独评审删表迁移。先处理依赖和证据映射，再处理所属表。验证空库建表、存量升级、重启、备份恢复及增量重放。未通过时保留只读副本，按总计划的复核期限登记阻塞原因。

## 2.0 之后分开立项

| 主题 | 启动依据 | 首个验收结果 |
|---|---|---|
| 长篇检索和记忆 | 早期伏笔漏召、时点错误或成本报告明确指出原因 | 仅在阅读引擎验证词法、时点、向量或分卷聚合的增益，禁止恢复 R4、R5 旧取材分支。|
| 桌面端 | Web 已验证两篇独立故事，导入与版本协议稳定 | 本地身份、资料与模型能离线工作。禁用外发后读取、生成、检索和后台任务均零外发，云端调用先告知内容与接收方。|
| 可选同步 | 本地导出、恢复和版本冲突处理通过 | 同一章节双端并发编辑保留双方版本，未启用同步的资料不上传。|
| 商业试用 | 第二章继续阅读率、干预采纳率、复用和单位成本有真实样本 | 先评估来源许可、内容范围、隐私和目标市场，再测试订阅与额度。报表同时列出中位与高用量读者的成本、试用转付费和留存，未获得数据前不定价。|

新版沿用 v1.2 的保存解耦、证据追踪、写作盲评和回滚要求。前置任务是跑通试读。客户端打包、同步、支付和多原作联动均不阻塞首轮 Web 验证。
