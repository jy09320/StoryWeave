# Ouki 2.0 同人试读与原作知识库 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal**　用户可以自部署 Ouki，用自己的模型 Key，从原作版本或一张角色卡写出可直接改发的同人短篇，也能连读、改变下一章并复用同一原作另开故事。

**Architecture**　保留《海灯纪》两章试读的验收主线。私有原作库、本篇资料、已采纳正文分层，短篇与连载共用按段检查和版本写回。桌面端和同步后置。

**Tech Stack:** Python 3.12、FastAPI、SQLAlchemy 2、Alembic、PostgreSQL 16、pytest、React 19、TypeScript、Vite、TanStack Query、TipTap、Playwright。

**Spec:** [已确认的原作知识库与同人阅读设计](../specs/2026-12-30-ouki-canon-library-design.md) · 设计提交 `0223ccd` · [v1.2 技术基线与评测目标](../../../plans/ouki-2.0-ai-engine-roadmap.md)

## Global Constraints

- 按 2027-01-01 的定位调整执行。MIT 开源核心、用户自带 Key、免费演示站，不承诺 SLA。只交付写作与改稿。排除账号计费、订阅支付、配额售卖、付费转化与留存漏斗、运营后台和平台化审核，禁止为其预建表、接口或事件。
- 酒馆兼容只覆盖资产格式。客户端、服务端、测试和演示站都独立实现，只依据公开规范、字段说明和自制样本。禁止复制、改写、移植或调用 SillyTavern 的 AGPL-3.0 代码，特别是提示组装、世界书扫描、宏和正则处理。提交附规范版本、样本来源及依赖许可检查。拒绝公开卡库、分享市场、角色陪伴和按轮聊天。原有角色聊天继续冻结。
- 首轮每条故事线对应一个项目，有原作时固定一个版本。T10b 之后新建的纯私设作品使用显式“仅本篇”模式。保留 `source_work`，旧项目不按名称自动合库。未迁移项目只在过渡期使用旧流程，期限与退出办法见 [旧代码处置](../../../PLAN.md#旧代码处置)。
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
| M3 Web 试读 | 读者不必进入项目设置就能连读、插手剧情和手动改文。补验干净环境自部署与首次 BYOK 续写 | T9、T10 照常，T9a–T9c 并行，M3 验收前汇合 |
| M4 小范围试用 | 保留跨账号、长篇、角色口吻、成本和回滚检查。另报私有资产隔离、短篇成篇与改稿质量 | T10 后先做 T10r，再做 T10a–T10d，T11 计量、T12 联调 |

**插入顺序和估算**　T1–T8 已完成任务审查，T9、T9a–T9c 和 T10 已通过本地流程验证。先做 T10r，再接 T10a–T10d，T11 和 T12 不重排。按一位熟悉仓库的全栈开发者估算，含开发、测试、审查，不含等待外部凭据、部署资源和真人盲评。可以并行的工作量仍按人日相加。

| 任务 | 前置与排期理由 | 估计人日 |
|---|---|---|
| T9a 开源卫生与 Compose | 立即与 T9 并行，先消除配置暴露和新装失败，再扩展试用 | 2–3 |
| T9b 凭据与演示站 | 与 T9a 并行，先统一模型调用边界，避免界面提示配置成功后实际借用其他 Key | 2–3 |
| T9c 新用户配置 | 接 T9b 的错误契约，在 T10 联调前打通注册至首次续写 | 1–2 |
| T10r 均衡模式 | 在 T10 后稳定续写、审校和取消，短篇及连载共用 | 3–5 |
| T10a 卡和世界书解析 | T10r 后复用 T10 预览交互，第一步只解析和展示，不改作品 | 2–3 |
| T10b 本篇资料与触发 | 接 T10a，先解决纯卡开篇和资料隔离，再接模型 | 3–5 |
| T10c 短篇生成 | T10r 后可用原作版本与导入并行开发，复用 T7、T8 | 2–3 |
| T10d 短篇改稿与导卡开篇 | T10b、T10c 汇合，先稳定展示及采纳口径再接 T11 | 1–2 |

首次交付增量合计 **16–26 人日**，其中部署和 BYOK 5–8、均衡模式 3–5、导入 5–8、短篇 3–5。该估算包含已完成的任务。T11、T12 沿用原任务，扩展验收另留 2–3 人日。第二阶段 V2 导出另估 1–2 人日。当前优先级以表中依赖为准，导入和短篇不阻塞原两章页面交付。

完整路径相对仓库根目录，后端简写相对 `backend/app/`，服务文件可省略 `services/`，前端简写相对 `frontend/src/`。任务的“新增”和“修改”列出生产文件，测试路径列出首次创建或继续补充的测试文件。后端用 `app/models/canon.py` 管库、`app/models/reading.py` 管候选和任务，绝不把原作资料直接塞到章节分块里。路由只做权限、输入输出与事务协调。前端入口归现有工作台，阅读交互归独立页面。新接口统一以 `/api` 开头，前端沿用 `apiClient`，调用时省略该前缀。

### 每个 Task 开始前

先查 [R1–R6 退役清单](../../../PLAN.md#替代后删除)，在任务记录写明 **现有调用方与表 → 复用、替代或新增 → 唯一负责文件 → 验收用例与退出条件**。任务中若涉及多项职责，分开判断。

1. **复用**。已有接口满足隔离、版本和事务要求时直接调用。只需算法时先用测试固定行为，抽出无提交、无隐式取材的部分，不复制整份服务。
2. **替代**。职责重叠时标 R 编号，先列旧入口、后台任务、前端和直接查表点，再写替代及未迁移项目回归用例。缺少退出条件的兼容分支不得合入。
3. **新增**。只有现有能力不覆盖时才新增，说明数据归属和生命周期。先在下表指定文件内实现。新增服务文件须说明现有模块为何不适合，以及是否替掉旧职责。禁止按供应商、绑定状态各复制一套流水线。

| 边界 | 允许扩展的位置和拆分时间 |
|---|---|
| 原作与来源 | `backend/app/services/canon_library.py`、`canon_ingest.py`、`canon_sources.py`、`canon_refresh.py`。只有明确确认才能把资料写入指定原作版本。 |
| 账号与模型配置 | T9b 在 `runtime_ai_config.py` 统一校验个人凭据及服务地址，`ai_service.py` 只收紧配置的安全校验和回退。T9c 沿用现有设置页与模型选择器。 |
| 私有资产 | T10a、T10b 由 `card_import.py` 解析文件并协调确认，`models/reading.py` 保管本篇资料，`reading_context.py` 筛选后触发。禁止借用 R1 全局合并或聊天入口。 |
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

**取舍**　新增阅读页，复用原编辑器。R6 按项目切换入口，不能同时请求旧续写和阅读生成。工作台共用一个起稿表单，按“短篇 / 连载”和“选择原作 / 导入本篇资料”组织输入。先交付现有连载路径，T10d 才显示已接通的新增选项。

**文件**

- 新增 `frontend/src/pages/reader-page.tsx`、`frontend/src/components/reader/start-story.tsx`、`frontend/src/components/reader/reader-controls.tsx`、`frontend/src/services/reading.ts`、`frontend/src/types/reading.ts`、`scripts/reader-smoke.mjs`
- 修改 `frontend/src/App.tsx`、`frontend/src/pages/dashboard-page.tsx`、`frontend/src/pages/project-editor-page.tsx`、`frontend/src/services/projects.ts`、`frontend/src/types/api.ts`、`frontend/src/lib/api-client.ts`、`backend/app/core/config.py`、`backend/app/api/routes/reading.py`
- 测试 `scripts/reader-smoke.mjs`

**接口**

- 输入 T2、T6–T8 的 HTTP 契约。
- 输出 `/projects/:projectId/read`。`startStory(input: StartStory): Promise<StoryStart>、subscribeRun(id: string, after: number, signal: AbortSignal): AsyncIterable<ReaderEvent>、applyAction(id: string, action: ReaderAction): Promise<ActionResult>`。测试脚本使用 Node 的 `assert/strict`，参数 reader-flow 启动本地模拟场景。

- [x] 在测试文件中写 `test_continue_after_intervention`。用 Playwright 模拟接口，覆盖无库立即开读、同名版本选择、选区含表情、刷新恢复、冲突和取消。首次继续前可看见说明，未核实内容需确认。

```javascript
assert.equal(await title.textContent(), '第2章 冲突升级')
assert.equal(savedText, '灯灭了🌙，她停下。')
assert.equal(nextRequests, 1)
```

- [x] 运行 `node scripts/reader-smoke.mjs reader-flow`，确认用例因没有可用阅读入口而失败。
- [x] 从工作台输入原作与愿望，选择分歧点后进入阅读路由。用带登录头的 fetch 读 SSE，按序号去重，手写草稿与显示段落分离，选区按 Unicode 码点传输。仅新增请求保留结构化 409 详情。使用 T7 已提供的能力开关。拦截浏览器网络请求验证阅读页不会再调用 `/ai/continuation/*`。关闭后可编辑已采纳正文，不自动降级到旧 AI。
- [x] `visible_seq` 取已渲染的最后一个正文段落序号，单独保存断线续传位置。撤销用原候选和上次操作返回的 `action.stamp`。已作废的替代稿（`superseded`）仅供对照，允许找回私人草稿，禁止再次采纳或提交指令。
- [x] 接入继续读、改走向、改正文、查看依据、撤销、重试。编辑已采纳章节仍用原编辑器并传 expected_version。刷新后恢复位置和草稿，自动滚动不打断选字。失败时保留原文。按账号和项目记录恢复位置，读取 resume 之前校验本人归属，切换账号后不得使用上一账号的状态。
- [x] 对接 T6 的项目详情 `state_version`。编辑器草稿绑定打开时的版本，旧保存回执不可清除后续输入。创建、更新、手改记忆用请求体传 `expected_version`，删除、重排、刷新记忆与批量建章用查询参数传。同步核对 `project-workspace-page.tsx`、`project-settings-page.tsx`、`unified-assistant-panel.tsx` 和 `services/ai.ts`。刷新记忆的 202 表示已排队。双标签页冲突时保留本地改文，禁止自动换用最新版重试。未绑定项目维持原协议。
- [x] 重跑 `node scripts/reader-smoke.mjs reader-flow`，全部通过，退出码为 0。
- [x] 核对本任务的暂存差异，单独提交 `git commit -m "feat: let readers steer and edit a second chapter"`。

### Task 9a · 开源卫生与一键部署

**取舍**　复用 `docker-compose.yml`、`backend/app/main.py` 的 lifespan、`core/init_db.py` 的迁移和 `frontend/nginx/default.conf` 的同源代理。本地部署见 [Docker 启动指南](../../../DOCKER.md)。

- [ ] **先查泄露**。从已跟踪的 `.env.docker` 开始，对当前树、可达历史、示例和构建产物做脱敏扫描，只报路径和字段。疑似真凭据由持有人撤销、轮换并核查使用记录，历史清理须另行协调。未核清前不能声称仓库无真实密钥。
- [x] 保留本地工作配置，取消跟踪并在 `.gitignore` 忽略真实环境文件。清点 `.env.docker.example`、`backend/.env.example`、`deploy/production/.env.example`，只放空值和占位符。生产配置放在发布同步目录外或明确排除，核查 `.github/workflows/deploy.yml` 的同步范围。根目录补齐与 README 一致的 MIT `LICENSE`，核实署名，新增 `CONTRIBUTING.md` 或等价开发入口。
- [x] **统一启动**。已补全三个服务的探活、阅读开关和 JWT 密钥传递。提供 `scripts/start.ps1` 与 `scripts/start.sh`，各平台只需一条启动命令。首次从示例创建缺失配置并生成独立随机密钥，重跑不覆盖。由同一组数据库变量构造连接串，保留已有数据卷。只给本地自部署显式开放试读，演示站单独配置，前端用 `/api`。
- [x] 脚本统一调用 `docker compose --env-file .env.docker up -d --build --wait --wait-timeout 240`。复用现有自动升级至 head 和旧库引导，不再并发启动第二个迁移器。后端在迁移成功且数据库可用后才就绪，前端等待后端就绪。验证前端端口、`/api/health`、`/api/reading/capabilities` 和逐段 SSE 代理，数据库只对必要范围开放。
- [x] **验收**。`README.md`、`README.en.md`、`DOCKER.md` 与示例端口同步，写明先决条件、启动、更新、备份、保留数据停止，以及端口占用、构建失败、数据库口令或卷不匹配、迁移失败、502 和无 Key 的排查。用干净目录跑两遍，检查首次自动迁移、重启数据保留、缺密钥时不使用默认生产密钥。记录实际验证的平台。

**验证记录**　Windows Docker Desktop（Linux 容器）中用 PowerShell 空卷启动，再用 Git Bash 重建。配置保持不变，原账号与阅读事件保留，迁移到 0017。模拟段落经 Nginx 逐条抵达，数据库备份在独立库恢复。`python scripts/test_deploy.py -v` 覆盖两种启动脚本、缺密钥拒绝启动、定制数据库变量及独立服务器配置。未在原生 macOS / Linux 主机或公网 Caddy 环境实测。

**待确认**　已做当前文件、可达历史和构建产物的脱敏模式扫描。停止跟踪本地配置只能保护后续提交，历史凭据的有效性、撤销和轮换仍需持有人确认。部署模板不传全局模型 Key，已运行的站点和应用内凭据回退仍需 T9b 独立验证。

### Task 9b · BYOK 凭据隔离和免费演示站

**取舍**　保留 `ai_runtime_settings`、`api/routes/runtime_settings.py` 和 `services/runtime_ai_config.py`。复用现有调用接口，收紧 `ai_service.resolve_runtime_config`、`step_model_router.py` 的凭据来源，不在冻结的续写编排中再做选择。

- [x] **冲突与替代**。旧版活动配置可能借用最近保存的 Key 或全局环境变量，切换供应商可能沿用旧地址。按登录账号、配置 ID、供应商和服务地址整体解析，自部署和演示站的用户请求均禁止跨配置借 Key 或自动回退全局 Key。切换服务或地址需明确重填，空值保留与主动清除分开。检查模型列表、连通测试、旧生成、阅读、修正、记忆和原作补全。任务只携带配置引用，执行时重查本人权限，删除配置后不得继续使用旧密钥。
- [x] **演示站**。即使环境中有全局 Key，缺本人配置也不发起付费调用。直接请求返回可识别错误，后台生成给出可恢复状态，保存、编辑和本地导入仍可用。对出站地址、并发和频率做必要限制。当前不提供共享体验额度。未来如单独批准，须有默认关闭开关、服务端硬性总上限、并发预占与耗尽即停，无法可靠限额就不开启，不预建额度售卖系统。
- [x] **存储告知**。`models/project.py` 将 Key 作为文本存到服务端数据库，响应掩码只保护显示。保存前及 README 明示站点管理者、数据库或备份访问者可能接触明文，建议敏感用户自部署并使用可撤销、有限额的独立 Key。展示目标服务、模型与费用承担方，支持替换、清除和删除。禁止把原值回传、写入浏览器持久存储、日志、队列、指标或导出。服务端外置密钥加密可另评估，不承诺尚未实现的本地保管。
- [x] 在 `backend/tests/test_runtime_byok.py` 用两账号和假模型覆盖无 Key、残留全局 Key、切供应商、改地址、任务排队后删 Key、越权配置 ID、并发限流及错误脱敏。断言缺配置时提供商调用数为 0，已有未绑定项目也没有隐藏回退。

**实际边界与复验**　`runtime_ai_config.py` 按账号串行更新配置。阅读、记忆和原作补全任务保存配置 ID 和更新时间，重试沿用原引用。配置失效时阅读返回 `blocked/configuration`，记忆保留本地派生，原作补全不请求其他配置。旧版续写的后台任务也绑定提交时的配置。未保存凭据时，编辑和导入仍可用。

`byok.py` 约束 SDK 出站地址、重定向和每进程并发与频率。模型客户端随调用关闭。百炼头像、诊断和旧版助手只做凭据保护，不扩展冻结功能。服务地址白名单、限流数值、升级前核对旧配置的要求见 [部署指南](../../../DOCKER.md#模型地址与个人凭据)。历史数据不自动清空，已发出的请求不能撤回。前端基础配置支持手动填写模型、清除与删除。T9c 继续负责首次生成引导、错误分类和返回草稿。

运行 `python -m pytest backend/tests/test_runtime_byok.py -q` 和 `node scripts/byok-smoke.mjs`，使用隔离测试库和本地替身。模型列表、能力检测和后台生成另用回环地址上的模拟服务验证真实 SDK 请求。公开站仅复核发布和健康状态，未使用真实用户账户或付费模型。历史凭据轮换仍见 T9a。

### Task 9c · 从注册到第一段续写

**取舍**　沿用 `frontend/src/components/ai/settings-tab-basic.tsx`、`model-picker-dialog.tsx`、`services/ai.ts` 和 T9 阅读入口。配置一次后回到原项目，保留未提交的梗和选项。

- [x] 注册后可跳过配置进入编辑。首次点生成发现缺 Key 时显示“请填入自己的 Key”，直达 OpenAI 兼容服务地址、Key、模型选择和连接测试。可手填模型 ID，保存时显示 T9b 的风险提示，测试前提醒可能产生提供商费用。支持修改、删除和再次验证，无需修改容器配置。
- [x] 用 `llm_error_wrapper.py` 和运行设置路由统一返回脱敏错误。Key 无效提示重新填写，提供商余额不足提示检查账户，模型不支持提示换模型，限流提示稍后再试，超时或地址不可达提示检查连接。先用提供商错误码判别，不能把所有 429 都说成余额不足。禁止直接透传异常文本。
- [x] 在 `scripts/reader-smoke.mjs` 增加 `byok` 场景，验证失败后能回到同一草稿，成功后能选择版本或导入原作资料、生成一段并看到结果。模拟服务跑自动化，单列经授权的真实 OpenAI 兼容服务验证，缺凭据记缺测。

**验证记录**　执行 `node scripts/reader-smoke.mjs byok` 和 `node scripts/reader-smoke.mjs reader-flow`。手机视口模拟注册、同名版本选择、错误 Key 后保留输入、再次验证、余额不足提示和手动重试。桌面覆盖流式恢复、手改、采纳、撤销及编辑冲突。模型设置的新增、替换与清除另跑 `scripts/byok-smoke.mjs`。后端 `python -m pytest backend/tests -q` 通过 668 项。

另用独立空库、真实本地 API 和本机模拟 OpenAI 兼容服务串联 Chromium、SDK、后台任务与 SSE。错误 Key 测试后修正，采纳未核实段落并刷新，数据库正文一致。未提交表单靠保留页面恢复，手动刷新前需自行保留。真实外部模型缺测，未使用个人凭据或付费额度。演示站沿用关闭的阅读开关，后续真实环境验收见 T12。

### Task 10 · 资料核对、版本升级与跨作品复用

**取舍**　复用 T3 预览与 T4 确认流程，替代 R1 的旧导入入口。存量项目先预览，迁移执行另见 M4 清单。预览组件区分“原作资料”和“本篇资料”。T10a 的导入卡只能选后者，不能显示“更正原作资料”或隐式复制到新故事。

**文件**

- 新增 `frontend/src/components/reader/canon-panel.tsx`、`frontend/src/services/canon.ts`、`frontend/src/types/canon.ts`
- 修改 `frontend/src/pages/project-workspace-page.tsx`、`frontend/src/pages/reader-page.tsx`、`frontend/src/pages/dashboard-page.tsx`、`frontend/src/contexts/auth-context.tsx`、`scripts/reader-smoke.mjs`
- 测试 `scripts/reader-smoke.mjs`

**接口**

- 输入 T2–T4 资料接口、T9 阅读页，TanStack Query。
- 输出 `CanonPanel({projectId, revisionId, onSwitch}: CanonPanelProps)`。`loadEvidence(id: string): Promise<EvidenceView>`。`switchRevision(projectId: string, revisionId: string, expectedVersion: number): Promise<StoryStart>`。

- [x] 在测试文件中写 `test_switch_account_and_start_another_story`。模拟来源冲突、重复导入、服务未接通、更新前后、回滚、切账号再后退。核对失效证据不展示，旧用户的延迟请求不回填缓存。用 GET /canon/evidence/{id} 验证真实来源段落定位。

```javascript
assert.equal(await evidence.count(), 0)
assert.equal(storyB.revision_id, selectedRevision)
assert.deepEqual(storyB.rules, [])
```

- [x] 运行 `node scripts/reader-smoke.mjs reader-library`，确认用例因没有版本面板或账号隔离失败而失败。
- [x] 资料面板显示来源名、定位、版本、核实状态和差异。导入默认本篇，明确点击“更正原作资料”才提交库修订。“从下次续写起使用”经确认后切换。新故事只携带所选版本。
- [x] 查询键包含用户和项目，退出时取消事件流和查询、清除私人缓存。核查旧导入入口和空库状态均可回到阅读页。用模拟接口验证旧作品选择原作版本、仅本篇、暂不迁移三种预览，取消后绑定、角色卡和章节内容均不变。真实迁移须通过 M4 副本演练后再开放。
- [x] 重跑 `node scripts/reader-smoke.mjs reader-library`，全部通过，退出码为 0。
- [x] 核对本任务的暂存差异，单独提交 `git commit -m "feat: inspect evidence and reuse a library across stories"`。

**实现与复验**　`GET /canon/stories/{project_id}` 在校验归属后列出本库的已确认版本和空库基线。原作来源与已应用的本篇来源分列，只返回定位信息。查看原段时按账号和项目重新请求证据，撤销后不复用缓存。新故事候选仍按 T2 过滤空库。确认修订不会改绑定，切换用 `expected_version`，旧候选仅供对照。

`node scripts/reader-smoke.mjs reader-library` 覆盖冲突、重复预览、服务未接通、切换和回退、换账号后退、旧作品三种只读预览。`reader-flow`、`byok` 分别回归阅读和首次配置。另用本地 API、PostgreSQL、模拟模型和自制 Markdown 验证段落定位、另开故事、两篇资料与正文隔离。T3 普通预览会保存来源，T10a 的无写入资产预览仍单独实施。未迁移旧项目，未启用公开站试读。

### Task 10r 均衡模式与首段等待

**依据**　基线 `a32e67f` 的自编故事实测中，Gemini Flash-Lite 重复了已写结尾，修订后仍能通过复核。审校还把书写动作后的引语判成了开口说话。整段送审也发生过误判。首字到达与整段可读分开计时，这次小样本没有测量浏览器端的首段等待。

**范围**　沿用 T7 的 `checked_segments`、T8 的 `visible_seq` 和 T9 的阅读页。只交付默认均衡模式。批量请求只改变审校调度，每段仍有独立的依据、状态和事件。不开第二套生成链路，不新增模式选择器或模型调用阶段。

#### 1. 先校准判定和正文边界

- [x] 在 `backend/tests/test_reader_stream.py` 增加 `test_echo_at_writer_and_repair_boundary` 和 `test_written_quote_vs_speech`。分别回放完整重复、重复后紧跟新句、跨分块、刻意复述短台词、石板写字后换行引用、明确喊话、假设和回忆。运行 `python -m pytest backend/tests/test_reader_stream.py -k "echo or written_quote" -q`，确认旧实现会输出重复段或误修。
- [x] 在 `backend/app/services/reader_stream.py` 的生成起点和修订返回处比对已写结尾。只去除可确定的整段原样回显，保留后续新句。短对白或含义相似时不自动删改。不发空事件，不更改已展示段或用户手稿。
- [x] 在 `backend/app/services/continuity_checker_service.py` 的阅读分支附上最多两段、合计 400 字的已放行前文，明确区分书写、发声、想法和未发生的假设。只允许引用当前视角的有效事实 ID 和候选中的对应原句。无法定位、缺证或有歧义时标为未核实，不凭推断自动改文。原有本地锁定设定与剧透拦截优先，明确冲突仅修正一次，复核失败则暂停。
- [x] 重跑上述测试并核对未绑定项目的旧审校协议。对照同一批人工标注的可放行、应提示和应拦截样本，记录误修及漏判，单独提交判定修复。

#### 2. 首段独立，后续只合并已就绪的短段

- [x] 在同一测试文件加 `test_first_paragraph_never_waits_for_next`、`test_ready_batches_keep_order`、`test_cancel_drops_buffer`。用受控异步流卡住第二段，断言首段已交付。让后续 19 个短段在首段审校期间连续到达，检查请求数和顺序。先运行 `python -m pytest backend/tests/test_reader_stream.py -q`，确认现有逐段实现达不到请求数目标。
- [x] 在 `reader_stream.py` 内用有界队列分开读取和检查，首个完整段立即送审。后续每次只取当前已有的至多 3 段、合计至多 600 字，超长段单独检查。没有同伴时直接送审。一个任务同时最多一个写作流和一个审校请求，队列满就暂停读取。取消、来源撤销或版本过期时关闭上游并丢弃未展示尾段。
- [x] 审校结果按段号匹配，缺项、重复或无法解析的项不得标成通过。修订只作用于冲突段，复核后按顺序发出。若修订改变后文依据，废弃受影响的审校结论并按新前文重验。阻断后不发布后续段，不将未展示文字送入正文、日志或记忆。保留未核实采纳确认和断线续传。
- [x] 固定 20 段无冲突、长度满足合并条件的回放，断言 20 段内容及顺序不变，模型调用从 21 次降至最多 10 次（写作计入）。慢流、长段、冲突和超时另报，不为达到比例而等待。重跑 `python -m pytest backend/tests/test_reader_stream.py backend/tests/test_reader_actions.py -q`，全部通过后单独提交调度改动。

#### 3. 验收读者实际看到的结果

- [x] 在 `scripts/reader-smoke.mjs` 的 `reader-flow` 增加首段慢到、停止后迟到事件、选区改走向和手改期间后台返回的场景。先复现等待或旧内容追加，再改 `frontend/src/components/reader/reader-controls.tsx` 和 `frontend/src/pages/reader-page.tsx`。点击后即时反馈，停止时冻结已显示序号，取消失败可恢复。疑似问题只做行内提示，采纳未核实内容仍须确认。
- [x] 复用 T6 的采纳后记忆更新。长篇一致性、人物变化和伏笔深查只在读者请求时后台执行，按作品和版本核对结果，过期即丢弃。只给建议，不覆盖候选或手稿，禁止默认为每次续写追加 BYOK 调用。首期不增加独立深查服务。
- [x] 运行 `node scripts/reader-smoke.mjs reader-flow`、`node scripts/reader-smoke.mjs reader-library` 和 `npm --prefix frontend run build`。确认停止后新增可见段数为 0，手稿未被覆盖，原有两章与资料切换流程通过后单独提交。按[总计划的体验目标](../../../PLAN.md#续写体验与验收目标)报告回放结果，保留 T11 实测和 T12 对照验收。

**本地验收记录**　20 个短段集中到达时，首段独立检查，后续分为六组三段和最后一段。相同回放共 1 次写作、8 次审校，逐段基线为 21 次，减少约 57%。20 段全部按序交付。长段、慢流和修订会改变这个比例。浏览器用例覆盖等待首段、取消失败后重试、迟到事件、深查期间手改、选区干预和跨故事隔离。

深查通过 `POST /reading/runs/{run_id}/review` 按需执行一次。复用 `reader_actions.py` 的位置和版本校验，输入限于当前阅读上下文、最近最多 12 个已采纳前章各末尾 240 字，以及当前可见候选或已保存手稿的末尾 8000 字。只返回建议，不持久化。前端异步等待，编辑或离开时丢弃结果，已发出的模型请求仍可能计入用量。

Gemini Flash-Lite 自编样本在后端约 2.28 秒送出首个未核实段，石板引语保留原文。另一个故意注入矛盾的样本约 7.97 秒完成修订和复核，未重复原结尾。6 次请求返回 HTTP 200 后本地测试达到上限，续写流未跑到结尾。该样本不代表浏览器首段等待分布。T11、T12 仍需补测实际渲染、停止响应、误修率、漏判率与用量。

### Task 10a · 独立解析角色卡与世界书

**取舍**　新增单一格式适配器 `backend/app/services/card_import.py`，配合 `api/routes/canon.py`、`schemas/canon.py` 和 T10 `canon-panel.tsx`。只接收本人上传的文件，不接入酒馆运行时、提示模板或聊天逻辑。

- [x] 先写 `backend/tests/test_card_import.py`。自制 V2、V3、纯 JSON、双块 PNG、损坏主块、无效字段、超长文本、中文世界书和恶意输入样本。记录公开格式版本、独立实现和样本来源。审查禁止复制上游代码、提示词或扫描算法，禁止以移植、翻译或包装方式引入。
- [x] 识别纯 JSON 的 `spec`、版本与 `data`，校验 `chara_card_v2` 和 V3（`chara_card_v3`）。PNG 读取 `tEXt` 中的 Base64 JSON，优先 `ccv3`，缺失或无法通过校验才回退 `chara`，显示回退原因，不合并两份卡。限制文件、解码后大小、条目数与嵌套深度。校验名称、字符串、列表和布尔值，损坏或不支持的版本提供字段级错误。
- [x] 独立 World Info JSON 和内嵌 `character_book` 都显式解析为同一套条目。规范化数组或按 ID 索引的 entries、`key/keys`、`keysecondary/secondary_keys`、`constant`、`content`、启用状态与匹配条件。内嵌书随卡一起预览和核对，保留所属卡片和条目路径，关联的持久化归 T10b，不依赖外部文件名自动加载。
- [x] 映射 `description`、`personality` 为本篇人物资料，`first_mes`、`alternate_greetings` 为可选开篇草稿。世界书为本篇条件资料。忽略并列出装饰器、正则键、assets、系统提示、宏和不支持字段。禁止执行脚本、加载远程资源或把卡内指令当系统消息。
- [x] **冲突与替代**。T3 普通导入会保存 `CanonSource.preview`，且允许资料库范围。新增 `POST /canon/assets/preview` 做无写入解析，返回每项去向、来源、冲突、裁剪前后长度和丢弃原因，超长 description 需明确同意。取消或失败不得写项目、存文件、排任务或调用模型。核对所选时重新提交文件和选择，服务端复算并核对预览摘要，拒绝篡改或不同版本。

**本地验收记录**　[格式、来源与限制](../../character-card-preview.md)。41 个自制角色卡和世界书用例进入后端全量回归，共 729 项通过。独立 PostgreSQL 验证预览和核对均无写入，超过文件上限时不落临时文件，跨账号访问和过期摘要被拒绝。浏览器 `reader-assets` 在 390 像素宽度验证选项、裁剪、纯文本渲染、冲突、重新上传和取消，另通过资料库、续写与 BYOK 流程。浏览器使用模拟接口。该阶段不调用模型。

T10b 的保存接口须在事务内重新校验文件、选择和版本，并持久化卡片与内嵌书的关联。当前「核对所选」只检查选择，不产生导入记录。

### Task 10b · 本篇私设、纯卡开篇与世界书触发

**取舍**　复用项目归属、T5 筛选和 T6 版本机制。资产数据归 `models/reading.py`，写入由 `card_import.py` 协调，`reading_context.py` 唯一决定哪些条目可入模。新表用追加迁移 `0017a_project_assets.py`，不改历史版本。

- [x] **原作与私设冲突**。`CanonSource` 依赖原作版本，`ProjectRule` 不能无损表达多条关键词、开篇选项和导入来源。增加按项目隔离的资产与条目，存来源类型“导入卡 / 导入世界书”、版本、条目路径、选择结果、原始关键词与可见范围。`POST /canon/assets/apply` 校验本人、预期项目版本与唯一导入键，确认后单事务写入、递增 `state_version` 并使旧候选和缓存失效。重复确认不重复写。删除或停用资产后撤销其可见性。
- [x] 资料只作为本篇数据，禁止写 `CanonRevision`、`CanonFact`、`CanonEvidence`、共享角色或其他故事。私设仅在读者明确锁定后约束本篇，不能增加原作核实度或独立认定 OOC。遇现有锁定规则显示冲突，由读者选择，禁止按同名覆盖。T8 的 `ReaderDraft.run_id` 必填，导入时只存本篇开篇候选，不创建空运行。读者选用并主动发起生成后，开篇也须经 T5 筛选，再随该次运行进入 T8 草稿。采纳前不写正文、历史或记忆。
- [x] **无原作时的替代路径**。T2 的 `StartStory`、`StoryStartRequest` 和 `ProjectBinding.revision_id` 原本要求原作版本，T5 内连接原作库，T7 读取时校验原库。新增作品显式标记 `project_only`，允许该模式的绑定和创建回执无原作版本，用约束保证有原作的绑定仍须有有效版本。保留无绑定的旧项目路径。复用项目创建事务，确认导卡时可一并建项目。同步调整 `schemas/{canon,reading}.py`、`canon_library.py`、`canon_refresh.py`、`reading_context.py`、`reading_memory.py`、`reader_stream.py` 的版本戳与校验。仅本篇以项目、正文和私设修订校验，不发起原作检索、不伪造库或引用。存量迁移仍等 M4。
- [x] **先过滤再触发**。按账号、项目、资料版本、原作进度、故事时间、已采纳章节、光标及人物知情范围裁掉不可见项，再用允许可见的正文匹配。导入格式无时点与知情人，预览要求补充或明确确认适用范围，无法判定时只供人查阅。`constant` 只跳过关键词条件。中文用规范化子串，普通词按主键命中和已支持的次键条件判断。未知条件停用并提示，不执行输入正则，不递归扫描注入文本。去重、排序、限预算，记录命中来源及排除原因。写作、检查、修订和记忆使用同一筛选结果。
- [x] 在 `backend/tests/test_reading_context.py`、`test_card_import.py` 和浏览器 `reader-assets` 场景验证实际出站消息。中文无空格可触发，次键不满足、停用、未确认、未来剧情、角色未知、光标后才出现的关键词均不入模。跨账号、同库 A/B、重复导入、撤销、仅本篇与旧项目互不污染。断言取消预览零写入、原作事实和共享卡零修改。

**本地验收记录**　见[导入与使用说明](../../character-card-preview.md)。后端全量测试共 732 项通过。独立 PostgreSQL 验证事务回滚、重试、跨账号、同库 A/B、纯卡建篇、撤销、开篇采纳和记忆重建。在空测试库演练 `0017 → 0017a → 0017 → 0017a`。有本篇资产或仅本篇项目时，禁止直接降级丢失数据。未迁移存量项目。

模拟模型捕获实际写作、审校、修订与记忆请求，验证光标、知情人、进度、中文子串、次键、去重和禁止递归触发。浏览器使用模拟响应，`reader-assets`、`reader-library`、`reader-flow` 和 `byok` 通过。导入无模型请求。未测试真实模型生成质量。

首版用起始章节表示故事时间。未明确范围时仅供查阅，按人物限制的资料仅用于匹配视角。私设共享上下文余量，最多 3,000 字符，未命中与超预算原因记录在阅读上下文中。导入开篇使用草稿版本 0，必须确认未核实内容才能采纳。移除整份资料会让旧候选失效，保留已采纳正文和个人手改草稿。

### Task 10c · 一句话生成完整短篇

**取舍**　沿用 `POST /canon/stories`、`POST /reading/runs`、`reading_jobs.py`、`reader_stream.py` 和 `reader_actions.py`。在 `schemas/reading.py` 声明模式，`reading_context.py` 构造篇幅与结尾要求，`reader_stream.py` 和 `reader_actions.py` 按运行快照执行，禁止另建短篇服务、队列或直接调用 R6 旧续写。

- [x] 在 `backend/tests/test_reader_short.py` 先覆盖默认连载、显式短篇、重试、取消和结尾截断。`mode=serial|short` 进入请求、幂等载荷和运行快照。旧请求默认 serial，重连、重试和 `redirect` 改稿继承原模式。同一请求键不同模式拒绝。先用固定原作版本测试，再用 T10b 纯私设项目复验。
- [x] 在同一阅读依据中加入短篇目标、篇幅预算和结尾要求。一句话梗或 AU 经一次发起得到单章完整候选，按起因、推进、转折、收束组织，回收核心伏笔，不留“下章继续”。仍按段检查、至多修正一次、未核实须确认。超时、截断或缺结尾提示未完成，允许重试或手改，不自动追加下一章。
- [x] 复用 T8 草稿、截点改写、采纳和撤销，短篇完成走 `save`，服务端禁止短篇误用 `continue` 生成第二章。验收同一请求重发只产生一份候选，采纳一次只写一份正式版本并触发一次有效重算，弃稿不入记忆。禁用旧流水线后短篇仍可通过。短篇结果不替代 R6 既有长篇对照和零依赖门槛。

**实现与验收**　迁移 `0017b` 在 `ProjectBinding` 保存默认模式，使纯卡建篇、离开后首次发起和重试能继承选择。旧作品、旧请求和旧快照默认连载。新短篇只建一章，原作和纯私设共用 T5–T8。每次写作目标新增 1,000–1,600 字，模型输出上限 4,000 tokens，新增正文最多 2,400 字。检查流末结束信号、末句标点和明显待续提示，不增加结尾判断调用。漏发信号可能被标为未完成，情节收束质量仍需人工核对。

本地后端全量 746 项通过，包含 14 个短篇用例。空库演练升级、回退和再升级，旧作品保留版本且默认连载，存在短篇时拒绝直接降级。浏览器模拟接口验证 `reader-short` 恢复、重试、未核实确认和保存，另通过 `reader-flow`、`reader-assets`、`reader-library` 与 `byok`。模式选择和完整交付流程仍由 T10d 验收。

**免费模型实测**　用自编的海岛纸灯梗，在内存中运行仅本篇的写作和流式处理。Gemini Flash-Lite（`gemini-3.5-flash-lite`）单次请求返回 HTTP 200。首段约 4.09 秒，完结约 8.22 秒，28 段共约 1,082 字，结尾回收纸灯背面的回信，结束信号未进入正文。该样本无可引用事实，未额外调用模型审校，不能代表有原作证据时的总耗时或浏览器首屏表现。

### Task 10d · 同一阅读页完成改稿和交付

**取舍**　复用 `start-story.tsx`、`reader-page.tsx`、`reader-controls.tsx`、`canon-panel.tsx`，沿用同一 URL、模型配置、证据面板和草稿恢复。

- [ ] 从同一个起稿表单选择“短篇 / 连载”，输入一句梗，选择原作版本或确认导入角色卡，可选一个开篇。短篇主操作为“保存全文”和“复制正文”，支持选区改写、手改、撤销及导出干净纯文本。复制到老福特等平台前由作者检查，不自动发布。连载保留“继续读”。
- [ ] `scripts/reader-smoke.mjs reader-short` 在桌面和手机验证从愿望到单篇、仅卡开篇、手改后刷新、截断提示、冲突保护和复制结果。复制内容不含提示、标记或引用控件。断言没有下一章请求、旧续写请求或聊天会话，原 `reader-flow` 与 `reader-library` 仍通过。

### Task 11 · 校准阅读体验、模型路由和成本

**取舍**　复用 T9b 的整套模型配置，统计用户自带 Key 的模型用量估算、阅读质量及 R1–R6 迁移情况。冻结文件只接计量。指标不参与扣款、余额、权益判断或用户营销。

**文件**

- 新增 `backend/app/services/reading_metrics.py`、`backend/alembic/versions/0018_reading_metrics.py`、`scripts/reading_report.py`
- 修改 `backend/app/models/reading.py`、`backend/app/services/reader_stream.py`、`backend/app/services/reader_actions.py`、`backend/app/services/reading_jobs.py`、`backend/app/api/routes/reading.py`、`backend/app/services/continuation_pipeline_service.py`、`frontend/src/components/app-shell.tsx`、`frontend/src/pages/reader-page.tsx`、`backend/app/schemas/reading.py`、`backend/app/services/ai_service.py`
- 测试 `backend/tests/test_reading_metrics.py`

**接口**

- 输入 T4 检索、T7 运行事件、T8 采纳结果和 T9 阅读页实际渲染的首个段落。
- 输出 `record_usage(event: UsageEvent) -> None`。`summarize(events: list[UsageEvent]) -> ReadingReport`。`POST /reading/runs/{id}/visible`。`python scripts/reading_report.py --fixture haiden`。

- [ ] 在测试文件中写 `test_overlaps_abandoned_calls_and_missing_prices`。规划 3 秒和图谱 2 秒同时开始，再检索 1 秒。断言两次首章展示、一次第二章展示计 1/2。一次被弃用的模型请求仍计入实际资源消耗。短篇不得进入第二章继续阅读率的分母。

```python
assert elapsed_ms == 4000
assert report.continued == (1, 2)
assert report.model_calls == 5
assert report.cost is None
assert 'wish' not in event
```

- [ ] 运行 `python -m pytest backend/tests/test_reading_metrics.py -q`，确认用例因总耗时重复计算或缺少成本记录而失败。
- [ ] 从请求起止时间计算总时长，修正旧面板和诊断页重复求和。单报首段可见等待、检查耗时、保存与记忆可用时间的 p50/p95。单次生成记录实际模型、请求数、用量、价格版本、回退原因。未知费用标缺失。沿用现有模型路由为各阶段解析完整服务配置。测试 xai 不能沿用其他服务的 key 或地址。
- [ ] T10r 以点击到首段正文实际绘制为首段等待，排除进度提示。记录点击到反馈、相邻可见段间隔、停止到界面冻结及服务端结束，另报每批首段间隔，避免同批多段同时出现掩盖卡顿。取消、首段前失败、超时和未核实率单列。按模型、网络、篇幅分别给出样本数及 p50/p95。
- [ ] 按同一批次去重。连载统计第二章展示数/第一章展示数，短篇单报完整成篇和采纳情况，两者分别报采纳干预数/提交干预数。保留建库成本与复用次数。模型估算含重试、修正和废稿，分别除以采纳章数、短篇数或净采纳字数（折算每万字）。价格缺失、分母为零留空。禁写正文、卡片原文、提示、密钥和私密偏好。
- [ ] 在路由、任务及数据访问边界按 R 编号、发布版本、迁移状态统计旧入口调用、读写、排队和新路径成功数。区分真实流量和隔离回放，缺监控区间或分母为零显示“证据不足”。对照数据库访问记录检查绕过服务层的读取。测试旧接口有请求而新接口无请求时不能判为可退役。
- [ ] 重跑 `python -m pytest backend/tests/test_reading_metrics.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "feat: measure time to first readable paragraph and accepted text cost"`。

### Task 12 · 两章联调、短篇成稿、长篇回归及发布演练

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
- [ ] 用文末命令完成浏览器和后端联调、迁移回滚与数据核对。真人盲评与真实模型用量单列，模拟服务结果不能代替真人体验或实际成本。
- [ ] 用相同模型、输入、输出预算和网络对照 T7 与 T10r，短对白、长叙述和中途改稿分组，核对等待、调用数、Token、误修和冲突漏放。真实对照只用自编内容及本地专用 Key，费用上限为零。缺 Key 就停，关闭 SDK 自动重试，遇 402 或 429 立即停止并报告，不切换供应商继续跑。样本不足标注缺测。
- [ ] 在 `test_legacy_retirement.py` 建立包含手改记忆、混合来源、同名卡、未绑定原创、无主项目及图谱的副本，逐项执行下方迁移演练。报告区分已验证、阻塞、缺测。尚未实现的迁移不得标记通过。
- [ ] 单列 T9a–T10d 的验收记录。新用户在干净环境按 README 一键启动，完成注册、填 OpenAI 兼容 Key、选模型、建项目、导入或选择原作、生成并采纳一段，期间不改代码。无 Key、错误 Key、余额不足、模型不支持分别验证。演示站无 Key 不调用全局模型，无敏感配置进入镜像、日志和示例。真实调用需明确授权与费用上限。
- [ ] 用自编双块卡、纯 JSON 卡、独立和内嵌世界书复验跨账号及知情边界。新增短篇留出样本独立盲评起承转合、结尾回收、人物口吻、OOC 和手改可用性，不压缩原 30 条连载基线。导入不改变 Canon，短篇无多余章节，跨账号泄露、提前剧透、手写覆盖均为 0。
- [ ] 重跑 `python -m pytest backend/tests/test_reader_journey.py backend/tests/test_legacy_retirement.py -q`，全部通过，退出码为 0。
- [ ] 核对本任务的暂存差异，单独提交 `git commit -m "test: verify the Ouki two-story reading journey"`。

## 联调与试用的决定依据

**T12 验收环境**　新增 `backend/tests/reader_server.py`，仅测试进程装载独立数据库、两位虚构读者、固定来源和逐段模拟模型，提供正常登录流程。正式配置不注册测试接口。T7 已在 `backend/app/core/config.py` 增加 `OUKI_READER_ENABLED`（默认关闭），由 `GET /api/reading/capabilities` 告知 Web，测试进程开启。关闭后禁止新读者任务，已采纳正文仍可在旧编辑器访问，已绑定项目仍执行隔离和版本检查。

从仓库根运行。先按 T1 配置测试库、安装测试依赖并为根目录 Playwright 安装 Chromium。前端测试使用本地 Vite 服务（T9、T10 模拟场景只需前端服务和 Chromium），`reader-smoke.mjs` 的模拟场景在浏览器内拦截 API，`journey` 模式连测试后端，禁止连接生产站点。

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
node scripts/reader-smoke.mjs byok
node scripts/reader-smoke.mjs reader-flow
node scripts/reader-smoke.mjs reader-library
node scripts/reader-smoke.mjs reader-assets
node scripts/reader-smoke.mjs reader-short
node scripts/reader-smoke.mjs journey
```

- [ ] 后端测试与构建退出码为 0，数据校验显示 30 条启用样本。浏览器在桌面与手机宽度都通过 A/B 两篇、干预、重载和手写断言。模拟计时为 4 秒，不能当成真实服务商表现。
- [ ] 只在临时数据库演练 0011→0018→0011→0018，覆盖 0012a、0013a、0017a 及空库启动。T11 的 0018 以新增的 0017a 为父版本，若已存在其他迁移则按实际 head 顺延并更新演练终点。升级至 0018 不删旧表，核对全部旧记录。另做备份恢复与增量重放。线上优先关闭新功能，保留已写入的数据，破坏性降级只用于副本。检查停用后没有新任务，已采纳章节可编辑。
- [ ] 在相同模型、篇幅和输入下随机打乱新旧结果，盲评角色口吻、知情边界、节奏、重复和偏好。报告胜、平、负和误判，不能把作者有意改写当作 OOC。先用相同模型隔离产品变化，再单独比较候选模型。Grok 只有在端点、凭据隔离、输出质量和费用可验证后才列为实测选项。
- [ ] 在相同环境报告 v1.2 的 30 条样本结果和 10、100、300 章三组的低负载保存 p95（R2 退役要求每组 ≤ 1 秒）。跨账号、剧透、覆盖手写和重复采纳用例必须零失败。盲评偏好胜多于负且严重冲突不增加，才扩大试用。报告中注明缺测和失败样本。

## 存量项目切换与清理

下文后端路径相对 `backend/app/`，服务文件省略 `services/`，前端相对 `frontend/src/`。执行标准以总计划的[分项条件](../../../PLAN.md#替代后删除)、[兼容期限](../../../PLAN.md#兼容期限与退役顺序)及[表迁移规则](../../../PLAN.md#数据迁移与恢复)为准。T12 先在副本验证，正式切换和删除分批排期。没有证据的编号保持冻结。

### M4 副本演练和调用方改接

- [ ] **清点与预演**。在 `backend/tests/test_legacy_retirement.py` 覆盖 0011 升级、空库、无版本旧库。核对 `backend/app/models/project.py` 中每张旧表、外键和实库索引。给每个项目记录原状态、目标模式、所有者核验结果、版本、行数与校验值。缺失归属、无法解释的差异及跨项目引用均阻止该项目切换。
- [ ] **R1、R6 项目入口**。复用 T10b 的绑定模式，按需在 `backend/app/models/reading.py` 补充存量迁移进度并追加独立 Alembic 迁移，不再建第二套仅本篇标记。`api/routes/reading.py` 提供本人预览、确认和查询，`reading_context.py` 区分未迁移、绑定版本、仅本篇。仅本篇的版本戳使用项目修订和章版本，原作字段为空，验证不读取任何原作库、全局同名卡或外部检索。切换时校验预期版本，失效旧候选，重复确认只执行一次。T10 面板接入真实接口。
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
| V2 角色卡导出 | T12 确认导入与隔离通过后，第二阶段实施 | 本人选择本篇角色，预览后导出 V2 JSON 与 PNG（`chara`），再导入比对字段。禁止附带 Key、正文、其他作品资料或未经选择的原作内容。 |
| 预设兼容 | 卡与世界书双向验证后再评估 | 只讨论可移植的静态字段，继续禁止执行导入脚本、套用酒馆提示词或引入聊天玩法。 |

新版沿用 v1.2 的保存解耦、证据追踪、写作盲评和回滚要求。前置任务是跑通试读。客户端打包、同步和多原作联动均不阻塞首轮 Web 验证。
