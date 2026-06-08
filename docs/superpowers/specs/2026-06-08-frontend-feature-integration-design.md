# Frontend Feature Integration + UX Upgrade

**Date:** 2026-06-08
**Status:** Approved
**Scope:** Expose all backend features to frontend, improve page layout/navigation and AI interaction feedback

## Background

The backend has accumulated 12+ features (model routing, doctor diagnostics, AIGC detection, revision modes, chapter memory, pipeline trace, etc.) that have no frontend exposure. The frontend interaction experience also needs improvement in layout/navigation and AI feedback.

## Strategy

Deliver in 3 batches by page, each independently shippable:
1. Settings Center refactor
2. Editor + Pipeline deep integration
3. AI Toolbox enhancement

---

## Batch 1: Settings Center Refactor

### Layout

Replace current single-page layout with a 3-tab interface:

```
[基础配置] [模型路由] [诊断工具]
```

### Tab 1: 基础配置 (existing, kept as-is)

- API config list (CRUD + activate)
- Active config details panel
- Capability check

### Tab 2: 模型路由 (new)

**Routing Profile Selector:**
- Display 4 preset profiles as cards: `balanced`, `cost_optimized`, `quality_first`, `speed_first`
- Each card shows: profile name, description, step-to-model mapping summary
- Click to select, selected profile highlighted with primary border
- Call `listRoutingProfiles()` to fetch

**Per-Step Model Router:**
- 6 pipeline steps displayed as a vertical list:
  - `planner` — 规划器
  - `retriever` — 检索器
  - `writer` — 写手
  - `checker` — 检查器
  - `reviser` — 改写器
  - `observer` — 观察器
- Each step row: step label + model select dropdown + provider indicator
- Default: "跟随全局配置" (inherits from active runtime config)
- When a profile is selected, show its defaults pre-filled
- Save button persists overrides to runtime config

**Persistence:**
- Routing profiles are read-only presets from the backend — no save needed for profile selection
- Per-step overrides are stored in `localStorage` (`storyweave.routing-overrides`) and passed as `step_overrides` in each generation payload
- Selected profile is stored in `localStorage` (`storyweave.routing-profile`) and passed as `routing_profile` in each generation payload
- This tab serves as a configuration UI that sets defaults for all subsequent AI generations

### Tab 3: 诊断工具 (new)

**Doctor Diagnostics:**
- Large "运行诊断" button at top
- Calls `runDoctor(configId?)` from `services/ai.ts` (already defined, never called)
- Results displayed as a card list:
  - Each check: name + status badge (ok=green, warning=amber, error=red) + message
  - Expandable detail section for each check
- Bottom section: recommendations list
- Config selector: optionally run diagnostics against a specific config (dropdown of available configs)

**API wiring:**
- `runDoctor()` already defined in `services/ai.ts`

### New files
- `frontend/src/components/ai/settings-tab-basic.tsx` — extract existing content
- `frontend/src/components/ai/settings-tab-routing.tsx` — new routing tab
- `frontend/src/components/ai/settings-tab-doctor.tsx` — new diagnostics tab

### Modified files
- `frontend/src/pages/settings-page.tsx` — add tab navigation
- `frontend/src/components/ai/runtime-settings-panel.tsx` — refactor into tab containers
- `frontend/src/services/ai.ts` — add routing overrides API if needed

---

## Batch 2: Editor + Pipeline Deep Integration

### Layout

Add a collapsible right sidebar to the editor page with 4 tabs:

```
┌────────────────────┬────────────┐
│                    │  ┌──────┐  │
│                    │  │结果│记│  │  ← Tab switcher
│    TipTap Editor   │  │忆│报│  │
│                    │  │告│Tr│  │
│                    │  └──────┘  │
│                    │            │
│                    │  Tab content│
│                    │            │
└────────────────────┴────────────┘
```

- Sidebar width: 420px, collapsible via a toggle button
- Sidebar state persisted in localStorage
- On mobile: sidebar becomes a bottom sheet

### Tab 1: AI 结果 (default tab)

**Revision Mode Selector:**
- 6 mode buttons in a horizontal row: auto, polish, rewrite, rework, anti-detect, spot-fix
- Each with a short tooltip explaining the mode
- Selected mode highlighted
- Passed as `revision_mode` in `AIGeneratePayload`
- Default: `auto`
- Note: revision_mode takes effect in pipeline generation. For stream generate (bubble dialog), the mode is passed but the backend applies it based on pipeline availability

**Generation Result Display:**
- Shows the AI-generated text from both bubble dialog (stream generate) and pipeline generation
- Bubble dialog actions (选区润色/扩写/改写/一致性检查) now send results to this sidebar tab instead of a modal
- Word count + character count
- "插入正文" and "替换选区" action buttons (existing, relocated to sidebar)
- The bubble dialog modal is replaced by sidebar integration: selecting text → choosing action → result appears in sidebar AI tab

**AIGC Detection Results (new):**
- Shown after pipeline generation completes
- AI probability score (0-100) as a circular progress indicator
- Verdict badge: `likely_human` (green), `uncertain` (amber), `likely_ai` (red)
- 7 feature breakdown as horizontal bar chart:
  - paragraph_uniformity, hedge_density, transition_repetition, list_structure, sentence_uniformity, vocabulary_diversity, opening_diversity
- Summary text

**Revision Info (new):**
- Shown if `revision_applied === true`
- Classification (structural/local)
- Mode used
- Original score vs revised score (side by side)
- Fixed issues list
- If `revision_rejected`, show warning

### Tab 2: 章节记忆

- Migrated from the bottom of editor page to sidebar tab
- Summary textarea (editable)
- Collapsible sections for each memory type:
  - 关键事件 (key_events)
  - 未解悬念 (open_loops)
  - 角色变化 (character_state_changes)
  - 关系变化 (relationship_changes)
  - 时间线标记 (timeline_markers)
  - 重要物件 (important_objects)
  - 知识状态变化 (knowledge_state_changes)
- Each section: list of items with delete button + "添加" button at bottom
- Refresh button (calls `refreshChapterMemory()`)
- Save button (calls `updateChapterMemory()`)
- Last updated timestamp

### Tab 3: 连续性报告

**Report Overview:**
- Severity badge (low/medium/high)
- Summary text
- Overall score progress bar (if available)
- Check status indicator (completed/skipped/failed)

**Conflict Categories (6 collapsible sections):**
1. 时间线冲突 (timeline_conflicts)
2. 角色冲突 (character_conflicts)
3. 世界规则冲突 (world_rule_conflicts)
4. 知识边界冲突 (knowledge_boundary_conflicts)
5. 开放环路偏差 (open_loop_misalignment)
6. 风格违规 (style_violations)

Each section:
- Count badge
- Expandable list of issues
- Each issue: issue title + reason + evidence block + suggestion

**AI Tell Issues (if present):**
- Severity indicator (warning/info)
- Category + description + suggestion

### Tab 4: Pipeline Trace

**Step Timeline:**
- Vertical timeline with 6 nodes:
  - planner → retriever → context_bundle → writer → checker → reviser
- Each node shows:
  - Step label (Chinese)
  - Status badge (pending/running/completed/skipped/failed)
  - Duration in ms (or "—" if skipped)
  - Animated pulse when status is "running"

**Step Detail (expandable):**
- Input summary (JSON rendered as key-value pairs)
- Output summary
- Warnings list (yellow badges)
- Fallbacks list (blue badges)

**Summary:**
- Total pipeline duration
- Steps completed / skipped / failed counts

### AI Interaction Feedback Enhancements

**During Pipeline Generation:**
- Sidebar auto-switches to "AI 结果" tab
- Show animated stage progress:
  - 6 stages with current stage highlighted
  - Each completed stage gets a green checkmark
  - Current stage shows a spinner/pulse animation
- Stream content chunks into the result area in real-time
- Show elapsed time counter

**On Pipeline Complete:**
- Auto-switch to show AIGC detection results
- Show revision info if applicable
- Toast notification: "Pipeline 完成，AIGC 检测分数: XX"

**On Error:**
- Show error message in sidebar with red styling
- Show which stage failed
- "重试" button to re-run
- "查看详情" to expand error trace

### New files
- `frontend/src/components/editor/editor-sidebar.tsx` — sidebar container + tab switcher
- `frontend/src/components/editor/sidebar-ai-result.tsx` — AI result tab
- `frontend/src/components/editor/sidebar-chapter-memory.tsx` — memory tab
- `frontend/src/components/editor/sidebar-continuity-report.tsx` — report tab
- `frontend/src/components/editor/sidebar-pipeline-trace.tsx` — trace tab
- `frontend/src/components/editor/revision-mode-selector.tsx` — mode picker
- `frontend/src/components/editor/aigc-detection-display.tsx` — AIGC results
- `frontend/src/components/editor/pipeline-progress.tsx` — stage progress indicator

### Modified files
- `frontend/src/pages/project-editor-page.tsx` — integrate sidebar, remove bottom memory section, update bubble dialog
- `frontend/src/types/api.ts` — add any missing types
- `frontend/src/services/ai.ts` — ensure pipeline streaming passes trace data to sidebar

---

## Batch 3: AI Toolbox Enhancement

### Story Q&A Template

Add a new template category entry in the toolbox:

- **Template ID:** `story-qa`
- **Title:** 故事问答
- **Summary:** 向你的故事提问，获取基于已有内容的准确回答
- **Category:** 新增 `analysis` 分类
- **Input:** 问题文本
- **API:** `askStoryQA()` from `services/ai.ts`
- **Result display:** Answer text + source references (chapter, excerpt)

### Routing Profile Selector in Toolbox

- Add a profile selector in the "一键运行" panel
- Dropdown with 4 profiles + "自定义" option
- When a profile is selected, it's passed to the generation payload
- Default: `balanced`

### Enhanced Result Metadata

- Show model used (provider + model_id)
- Show generation time (elapsed)
- Show token usage if returned by API

### Modified files
- `frontend/src/pages/ai-toolbox-page.tsx` — add Q&A template, profile selector, result metadata
- `frontend/src/services/ai.ts` — ensure `askStoryQA` is properly typed

---

## Type Changes

### `frontend/src/types/api.ts` additions:

```typescript
// Routing profile for per-step model routing
export interface StepModelOverrides {
  planner?: { model_id?: string; provider?: string }
  retriever?: { model_id?: string; provider?: string }
  writer?: { model_id?: string; provider?: string }
  checker?: { model_id?: string; provider?: string }
  reviser?: { model_id?: string; provider?: string }
  observer?: { model_id?: string; provider?: string }
}

// Update AIGeneratePayload to include new fields
// (add to existing interface)
// revision_mode already exists
// Add: routing_profile?: string
// Add: step_overrides?: StepModelOverrides
```

---

## Implementation Order

1. **Batch 1** (Settings Center)
   - Refactor settings page into tabs
   - Build routing tab
   - Build diagnostics tab
   - Test all API integrations

2. **Batch 2** (Editor + Pipeline)
   - Build sidebar component with tab system
   - Build each sidebar tab component
   - Integrate pipeline streaming with sidebar
   - Add AI feedback enhancements
   - Migrate memory panel from bottom to sidebar
   - Add revision mode selector
   - Add AIGC detection display

3. **Batch 3** (AI Toolbox)
   - Add Story Q&A template
   - Add routing profile selector
   - Enhance result metadata

---

## Non-Goals

- Style fingerprint visualization (backend uses it internally, no user-facing config needed for now)
- Draft Observer fact extraction UI (runs silently, surfaced through chapter memory)
- Full mobile responsive redesign (sidebar becomes bottom sheet on mobile, but no full mobile redesign)
