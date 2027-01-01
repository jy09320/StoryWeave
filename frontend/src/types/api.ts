export type ProjectStatus = 'draft' | 'active' | 'paused' | 'completed'
export type ProjectType = 'original' | 'fanfiction' | 'acg' | 'tv_movie'
export type ProjectChannel = 'male' | 'female' | 'general'
export type ChapterStatus = 'draft' | 'writing' | 'review' | 'done'
export type ProjectAssetAIType = 'world_setting' | 'project_character' | 'story_qa'
export type ProjectAssetAIMessageRole = 'user' | 'system' | 'tool' | 'preview' | 'result'

export interface ProjectAssetAIMessage {
  id: string
  role: ProjectAssetAIMessageRole
  title?: string | null
  content: string
}

export interface ProjectAssetAICharacterAction {
  action: string
  target_name: string
  reason: string
}

export interface ProjectAssetAICharacterDraft {
  name: string
  role_label: string | null
  summary: string | null
}

export interface ProjectAssetAICharacterResult {
  detected_characters: ProjectAssetAICharacterDraft[]
  suggested_actions: ProjectAssetAICharacterAction[]
  pending_confirmations: string[]
  notes: string[]
}

export interface Chapter {
  state_version?: number | null
  id: string
  project_id: string
  title: string
  order_index: number
  content: string | null
  plain_text: string | null
  summary: string | null
  word_count: number
  status: ChapterStatus | string
  notes: string | null
  created_at: string
  updated_at: string
}

export interface Character {
  id: string
  name: string
  alias: string | null
  description: string | null
  profile: string | null
  personality: string | null
  background: string | null
  relationship_notes: string | null
  tags: string | null
  portrait_url: string | null
  created_at: string
  updated_at: string
}

export interface ProjectCharacter {
  id: string
  project_id: string
  character_id: string
  role_label: string | null
  summary: string | null
  sort_order: number
  created_at: string
  updated_at: string
  character: Character
}

export interface WorldSetting {
  id: string
  project_id: string
  title: string
  overview: string | null
  rules: string | null
  factions: string | null
  locations: string | null
  timeline: string | null
  extra_notes: string | null
  created_at: string
  updated_at: string
}

export interface Project {
  id: string
  title: string
  description: string | null
  type: ProjectType | string
  source_work: string | null
  status: ProjectStatus | string
  channel: ProjectChannel | null
  genres: string[]
  tropes: string[]
  premise: string | null
  default_model_provider: string | null
  default_model_id: string | null
  created_at: string
  updated_at: string
}

export interface ProjectDetail extends Project {
  state_version?: number | null
  chapters: Chapter[]
  project_characters: ProjectCharacter[]
  world_setting: WorldSetting | null
}

export interface ProjectPayload {
  title: string
  description?: string | null
  type?: ProjectType
  source_work?: string | null
  status?: ProjectStatus
  channel?: ProjectChannel | null
  genres?: string[]
  tropes?: string[]
  premise?: string | null
  default_model_provider?: string | null
  default_model_id?: string | null
  ai_draft?: ProjectDraftResult | null
}

export interface ProjectDraftPayload {
  title: string
  description?: string | null
  type?: ProjectType
  source_work?: string | null
  channel?: ProjectChannel | null
  genres?: string[]
  tropes?: string[]
  premise?: string | null
  model_provider?: string | null
  model_id?: string | null
}

export interface ProjectDraftResult {
  summary: string
  world_setting_title: string
  world_setting_overview: string
  world_setting_rules: string | null
  world_setting_factions: string | null
  world_setting_locations: string | null
  world_setting_timeline: string | null
  opening_chapters: string[]
  outline_chapters: string[]
  notes: string[]
}

export interface ChapterPayload {
  expected_version?: number
  project_id: string
  title: string
  order_index?: number
  content?: string | null
  plain_text?: string | null
  notes?: string | null
}

export interface ChapterUpdatePayload {
  expected_version?: number
  title?: string
  order_index?: number
  content?: string | null
  plain_text?: string | null
  summary?: string | null
  status?: ChapterStatus
  notes?: string | null
}

export interface CharacterPayload {
  name: string
  alias?: string | null
  description?: string | null
  profile?: string | null
  personality?: string | null
  background?: string | null
  relationship_notes?: string | null
  tags?: string | null
}

export interface ProjectCharacterPayload {
  character_id: string
  role_label?: string | null
  summary?: string | null
  sort_order?: number
}

export interface ProjectCharacterUpdatePayload {
  role_label?: string | null
  summary?: string | null
  sort_order?: number
}

export interface WorldSettingPayload {
  title?: string
  overview?: string | null
  rules?: string | null
  factions?: string | null
  locations?: string | null
  timeline?: string | null
  extra_notes?: string | null
}

export interface ProjectImportPayload {
  source_text: string
  guidance?: string | null
  model_provider?: string | null
  model_id?: string | null
}

export type ProjectWorldAutoCompleteMode = 'import' | 'command' | 'hybrid'

export interface ProjectWorldAutoCompletePayload {
  mode: ProjectWorldAutoCompleteMode
  source_text?: string | null
  command?: string | null
  guidance?: string | null
  model_provider?: string | null
  model_id?: string | null
}

export interface ProjectImportResult {
  created_character_count: number
  updated_character_count: number
  linked_character_count: number
  imported_character_count: number
  world_setting_updated: boolean
  notes: string[]
  characters: ProjectCharacter[]
  world_setting: WorldSetting | null
}

export interface ProjectWorldAutoCompleteResult {
  world_setting: WorldSetting
  notes: string[]
  applied_sources: string[]
  world_setting_updated: boolean
}

export interface ChapterReorderItem {
  id: string
  order_index: number
}

export interface ChapterVersion {
  id: string
  chapter_id: string
  content: string
  plain_text: string | null
  word_count: number | null
  change_note: string | null
  created_at: string
}

export interface ChapterMemory {
  state_version?: number | null
  id: string
  chapter_id: string
  summary_short: string | null
  summary_long: string | null
  key_events: Record<string, unknown>[]
  character_state_changes: Record<string, unknown>[]
  relationship_changes: Record<string, unknown>[]
  open_loops: Record<string, unknown>[]
  resolved_loops: Record<string, unknown>[]
  timeline_markers: Record<string, unknown>[]
  important_objects: Record<string, unknown>[]
  knowledge_state_changes: Record<string, unknown>[]
  updated_at: string
}

export interface ChapterMemoryUpdatePayload {
  expected_version?: number
  summary_short?: string | null
  summary_long?: string | null
  key_events?: Record<string, unknown>[]
  character_state_changes?: Record<string, unknown>[]
  relationship_changes?: Record<string, unknown>[]
  open_loops?: Record<string, unknown>[]
  resolved_loops?: Record<string, unknown>[]
  timeline_markers?: Record<string, unknown>[]
  important_objects?: Record<string, unknown>[]
  knowledge_state_changes?: Record<string, unknown>[]
}

export interface AIGeneratePayload {
  project_id: string
  chapter_id?: string | null
  text: string
  instruction?: string
  model_provider?: string | null
  model_id?: string | null
  temperature?: number
  max_tokens?: number
  revision_mode?: 'auto' | 'polish' | 'rewrite' | 'rework' | 'anti-detect' | 'spot-fix'
  routing_profile?: string
  step_overrides?: StepModelOverrides
}

export interface ModelCard {
  id: string
  display_name: string
  provider: string
  max_output: number
  context_window: number
  temperature: number | null
  temperature_range: [number, number]
  capabilities: string[]
  status: string
}

export interface ProviderPreset {
  id: string
  label: string
  base_url: string
  api_format: string
  temperature_range: [number, number]
  default_temperature: number
  writing_temperature: number
  temperature_hint: string
  requires_api_key: boolean
}

export interface AIContextPreviewSection {
  title: string
  content: string
}

export interface AIContextPreviewResponse {
  intent: string
  sections: AIContextPreviewSection[]
  final_instruction: string
  metadata: {
    project_found?: boolean
    chapter_found?: boolean
    recent_memory_count?: number
    has_previous_chapter_tail?: boolean
    has_story_memory?: boolean
    retrieved_chunk_count?: number
    retrieval_query_terms?: string[]
  }
}

export interface AIRetrievalPreviewChunk {
  chunk_id: string
  chapter_id: string
  chapter_order: number
  chunk_index: number
  scene_label: string | null
  content: string
  content_short: string | null
  characters: string[]
  tags: string[]
  start_offset: number | null
  end_offset: number | null
  score: number
  matched_terms: string[]
  match_reasons: string[]
}

export interface AIRetrievalPreviewResponse {
  query_terms: string[]
  chunks: AIRetrievalPreviewChunk[]
  metadata: {
    project_found?: boolean
    chapter_found?: boolean
    candidate_count?: number
    matched_count?: number
    returned_count?: number
  }
}

export interface AIContinuationIssue {
  issue: string
  reason: string
  evidence: string
  suggestion: string
}

export interface AIContinuationReport {
  severity: 'low' | 'medium' | 'high' | string
  summary: string
  overall_score?: number
  timeline_conflicts: AIContinuationIssue[]
  character_conflicts: AIContinuationIssue[]
  world_rule_conflicts: AIContinuationIssue[]
  knowledge_boundary_conflicts: AIContinuationIssue[]
  open_loop_misalignment: AIContinuationIssue[]
  style_violations?: AIContinuationIssue[]
  ai_tell_issues?: AITellIssue[]
  evidence?: unknown[]
  check_status?: 'completed' | 'skipped' | 'failed' | string
}

export interface AITellIssue {
  severity: 'warning' | 'info'
  category: string
  description: string
  suggestion: string
}

export interface AIGCDetectionResult {
  ai_score: number
  verdict: 'likely_human' | 'uncertain' | 'likely_ai'
  features: Record<string, number>
  summary: string
}

export interface RevisionInfo {
  revision_applied: boolean
  revision_rejected?: boolean
  classification?: string
  mode?: string
  original_score?: number
  revised_score?: number
  fixed_issues?: string[]
}

export interface AIContinuationSubmitResponse {
  request_id: string
  status: 'processing' | 'queued'
}

export interface AIContinuationPollResponse {
  request_id: string
  status: 'processing' | 'running' | 'succeeded' | 'failed'
  stage?: string
  error?: string
}

export interface AIContinuationGenerateResponse {
  final_content: string
  continuity_report: AIContinuationReport
  aigc_detection?: AIGCDetectionResult | null
  revision_info?: RevisionInfo | null
  warnings: string[]
  fallbacks: string[]
  trace: AIContinuationTraceStep[]
  metadata: Record<string, unknown>
}

export interface AIContinuationDebugResponse extends AIContinuationGenerateResponse {
  plan: Record<string, unknown>
  context_bundle: Record<string, unknown>
  draft: Record<string, unknown>
}

export interface AIContinuationTraceStep {
  step_key: string
  label: string
  status: 'pending' | 'running' | 'completed' | 'skipped' | 'failed' | string
  started_at?: string | null
  finished_at?: string | null
  duration_ms?: number | null
  input_summary?: Record<string, unknown>
  output_summary?: Record<string, unknown>
  warnings: string[]
  fallbacks: string[]
  payload_ref?: string | null
}

// ---------------------------------------------------------------------------
// Project Asset AI — file upload, analyze, apply
// ---------------------------------------------------------------------------

export interface ProjectAssetFileUploadResponse {
  file_id: string
  filename: string
  extracted_text: string
  preview: string
  token_estimate: number
}

export interface WorldSettingPatch {
  title?: string | null
  overview?: string | null
  rules?: string | null
  factions?: string | null
  locations?: string | null
  timeline?: string | null
  extra_notes?: string | null
}

export interface WorldSettingAnalyzeRequest {
  message?: string
  source_text?: string | null
  command?: string | null
  guidance?: string | null
  file_ids?: string[]
  model_id?: string | null
}

export interface WorldSettingAnalyzeResponse {
  patch: WorldSettingPatch
  notes: string[]
  applied_sources: string[]
  tool_trace: string[]
}

export interface WorldSettingApplyRequest {
  patch: WorldSettingPatch
}

export interface WorldSettingApplyResponse {
  world_setting_updated: boolean
  world_setting: WorldSetting
}

export interface CharacterActionItem {
  action: 'create_and_attach' | 'update_project_character'
  name: string
  alias?: string | null
  description?: string | null
  profile?: string | null
  personality?: string | null
  background?: string | null
  relationship_notes?: string | null
  tags?: string | null
  role_label?: string | null
  summary?: string | null
}

export interface CharacterAnalyzeRequest {
  message?: string
  source_text?: string | null
  command?: string | null
  guidance?: string | null
  file_ids?: string[]
  model_id?: string | null
}

export interface CharacterAnalyzeResponse {
  actions: CharacterActionItem[]
  notes: string[]
  tool_trace: string[]
}

export interface CharacterApplyRequest {
  actions: CharacterActionItem[]
}

export interface CharacterApplyResponse {
  applied: string[]
  errors: string[]
}

// ---------------------------------------------------------------------------
// Conversational chat (LangGraph agent)
// ---------------------------------------------------------------------------

export interface AssetChatRequest {
  message: string
  asset_type: 'world_setting' | 'project_character'
  session_id: string
  file_ids?: string[]
  model_id?: string | null
}

export type AssetChatSSEEventType = 'text' | 'tool_call' | 'draft_ready' | 'error' | 'done'

export interface AssetChatSSETextEvent {
  type: 'text'
  content: string
}

export interface AssetChatSSEToolCallEvent {
  type: 'tool_call'
  name: string
  args: Record<string, unknown>
}

export interface AssetChatSSEDraftReadyEvent {
  type: 'draft_ready'
  asset_type: 'world_setting' | 'project_character'
  patch: WorldSettingPatch | null
  actions: CharacterActionItem[] | null
  notes: string[]
  applied_sources?: string[]
}

export interface AssetChatSSEErrorEvent {
  type: 'error'
  error: string
}

export interface AssetChatSSEDoneEvent {
  type: 'done'
}

export type AssetChatSSEEvent =
  | AssetChatSSETextEvent
  | AssetChatSSEToolCallEvent
  | AssetChatSSEDraftReadyEvent
  | AssetChatSSEErrorEvent
  | AssetChatSSEDoneEvent

// ---------------------------------------------------------------------------
// Story Graph
// ---------------------------------------------------------------------------

export type StoryEntityType = 'character' | 'object' | 'location' | 'concept'
export type StoryEventType = 'scene' | 'discovery' | 'conflict' | 'decision'
export type StoryLoopPriority = 'high' | 'medium' | 'low'
export type StoryLoopStatus = 'open' | 'resolved'

export interface StoryEntity {
  id: string
  project_id: string
  entity_type: StoryEntityType | string
  canonical_name: string
  aliases: string[]
  description: string | null
  tags: string[]
  first_seen_chapter_order: number
  last_seen_chapter_order: number
  mention_count: number
}

export interface StoryEvent {
  id: string
  project_id: string
  chapter_order: number
  title: string
  summary: string | null
  event_type: StoryEventType | string
  location: string | null
  participants: string[]
  tags: string[]
}

export interface StoryRelation {
  id: string
  project_id: string
  source_entity_name: string
  target_entity_name: string
  relation_type: string
  status_after: string | null
  chapter_order: number
}

export interface StoryOpenLoop {
  id: string
  project_id: string
  label: string
  description: string | null
  priority: StoryLoopPriority | string
  status: StoryLoopStatus | string
  related_entities: string[]
  first_seen_chapter_order: number
  last_seen_chapter_order: number
  mention_count: number
}

export interface StoryGraph {
  entities: StoryEntity[]
  events: StoryEvent[]
  relations: StoryRelation[]
  open_loops: StoryOpenLoop[]
}

export interface StoryQASourceRef {
  type: string
  label: string
  chapter_order?: number | null
  excerpt?: string | null
}

export interface StoryQAResponse {
  answer: string
  sources: StoryQASourceRef[]
  query_terms: string[]
}

// ---------------------------------------------------------------------------
// Character Chat Sessions
// ---------------------------------------------------------------------------

export interface CharacterChatMessage {
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

export interface CharacterChatSession {
  id: string
  character_id: string
  project_id: string | null
  title: string
  messages: CharacterChatMessage[]
  model_id: string | null
  created_at: string
  updated_at: string
}

export interface CharacterChatSessionCreatePayload {
  project_id?: string | null
  title?: string | null
  model_id?: string | null
}

export interface CharacterChatRequest {
  message: string
  project_id?: string | null
  model_id?: string | null
}

// ---------------------------------------------------------------------------
// Doctor diagnostics
// ---------------------------------------------------------------------------

export interface DoctorCheck {
  name: string
  status: 'ok' | 'warning' | 'error'
  message: string
  detail?: string | null
}

export interface DoctorReport {
  checks: DoctorCheck[]
  overall: 'ok' | 'warning' | 'error'
  recommendations: string[]
}

// ---------------------------------------------------------------------------
// Routing profiles
// ---------------------------------------------------------------------------

export interface RoutingProfileStep {
  model_id?: string
}

export interface RoutingProfile {
  description: string
  steps: Record<string, RoutingProfileStep>
}

export interface RoutingProfilesResponse {
  profiles: Record<string, RoutingProfile>
}

export interface StepModelOverrides {
  planner?: { model_id?: string; provider?: string }
  retriever?: { model_id?: string; provider?: string }
  writer?: { model_id?: string; provider?: string }
  checker?: { model_id?: string; provider?: string }
  reviser?: { model_id?: string; provider?: string }
  observer?: { model_id?: string; provider?: string }
}

// ---------------------------------------------------------------------------
// Unified AI Assistant
// ---------------------------------------------------------------------------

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
