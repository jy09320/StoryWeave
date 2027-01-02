export type ReadingMode = 'serial' | 'short'

export interface StartStory {
  mode?: ReadingMode
  title: string
  wish: string
  edition?: string
  revision_id?: string
  canon_cutoff?: number
  divergence_at?: number
  request_id: string
}

export interface StoryStart {
  mode?: ReadingMode
  project_id: string
  chapter_id: string
  revision_id: string | null
  project_only?: boolean
  state_version: number
  lookup_pending: boolean
}

export interface LibraryChoice {
  library_id: string
  title: string
  edition: string
  revision_id: string
  status: string
}

export interface Stamp {
  revision_id: string | null
  source_epoch: number
  state_version: number
  chapter_revision_id: string
  instruction_ids: string[]
}

export interface ReaderEvent {
  seq: number
  kind: 'progress' | 'segment' | 'unverified' | 'blocked' | 'cancelled' | 'done'
  text?: string | null
  evidence_ids: string[]
  reason?: 'conflict' | 'interrupted' | 'incomplete' | 'configuration' | 'credentials' | 'quota' | 'model' | 'throttled' | 'connection' | null
}

export interface Position {
  visible_seq: number
  draft_version: number
}

export interface Resume extends Position {
  run_id: string
  chapter_id: string
}

export interface Draft extends Position {
  text: string
}

export interface ReaderAction extends Position {
  kind: 'continue' | 'save' | 'reject' | 'redirect' | 'undo'
  stamp: Stamp
  request_id: string
  confirm_unverified?: boolean
  confirm_prefix?: boolean
  cut_codepoints?: number
  instruction?: string
  resolution?: 'from_now'
}

export interface ActionResult {
  kind: ReaderAction['kind']
  stamp: Stamp
  revision_id: string | null
  next_run_id: string | null
  next_chapter_id: string | null
}

export interface Run {
  mode?: ReadingMode
  run_id: string
  chapter_id: string
  project_id: string
  stamp: Stamp
  status: string
  last_seq: number
  events: ReaderEvent[]
  draft?: Draft | null
  action?: ActionResult | null
}
