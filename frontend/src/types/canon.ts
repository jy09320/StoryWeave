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
  library_id: string
  title: string
  edition: string
  revision_id: string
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
