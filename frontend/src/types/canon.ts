export interface AssetItem {
  path: string
  kind: 'profile' | 'opening' | 'world'
  destination: string
  text: string
  original_length: number
  kept_length: number
  needs_consent: boolean
  enabled: boolean
  reason: string | null
  conflicts: string[]
  keys: string[]
  secondary_keys: string[]
  condition: 'none' | 'and_any' | 'and_all' | 'not_any' | 'not_all'
  constant: boolean
}

export interface AssetPreview {
  project_id: string | null
  scope: 'project'
  revision_id: string | null
  state_version: number
  source_epoch: number
  spec: 'chara_card_v2' | 'chara_card_v3' | 'world_info'
  name: string
  source: 'json' | 'chara' | 'ccv3'
  fallback_reason: string | null
  items: AssetItem[]
  ignored: string[]
  digest: string
}

export interface AssetSelection {
  digest: string
  paths: string[]
  accept_truncation: boolean
}

export interface AssetVisibility {
  audience: 'manual' | 'everyone' | 'named'
  knowers: string[]
  from_chapter: number
  canon_from: number
  locked: boolean
}

export interface ApplyAsset extends AssetSelection {
  request_id: string
  expected_version: number
  story?: { title: string; wish: string }
  visibility: Record<string, AssetVisibility>
  acknowledge_conflicts: boolean
}

export interface SavedAsset {
  id: string
  name: string
  spec: string
  current: boolean
  entries: { id: string; item: AssetItem; visibility: AssetVisibility }[]
}

export type ImportScope = 'project' | 'library'
export type RevisionStatus = 'confirmed' | 'candidate' | 'empty' | 'expired'

export interface VersionOption {
  revision_id: string
  status: RevisionStatus
}

export interface EvidenceReference {
  id: string
  name: string
  location: string
  paragraph: number
  source_version: string
}

export interface EvidenceItem extends EvidenceReference {
  subject_id: string
  source_kind: string
  source_id: string
  quote: string
  field: string
  value: string
  valid_from: number
}

export interface EvidenceView extends EvidenceItem {
  title: string
  edition: string
  revision_id: string
  status: RevisionStatus | 'project' | 'preview'
  paragraph_text: string
}

export interface StoryState {
  library_id: string | null
  project_only: boolean
  openings: { id: string; text: string }[]
  title: string
  edition: string
  revision_id: string | null
  state_version: number
  source_epoch: number
  lookup_job_id: string | null
  candidate_revision_ids: string[]
  versions: VersionOption[]
  references: EvidenceReference[]
  project_references: EvidenceReference[]
}

export interface ImportPreview {
  import_id: string
  scope: ImportScope
  revision_id: string
  state_version: number | null
  candidate_revision_id: string | null
  evidence: EvidenceItem[]
  proposed_rules: Pick<EvidenceItem, 'subject_id' | 'field' | 'value' | 'valid_from'>[]
  conflicts: string[]
  unverified: string[]
}

export interface RevisionDiff extends VersionOption {
  added: EvidenceItem[]
  removed: EvidenceItem[]
  conflicts: string[]
  affected_characters: string[]
  affected_chapter_ids: string[]
}

export interface SourceJob {
  status: string
  result?: { code?: string; candidate_revision_ids?: string[] } | null
}
