import { apiClient } from '@/lib/api-client'
import type {
  ApplyAsset, AssetPreview, AssetSelection, EvidenceView, ImportPreview, ImportScope, RevisionDiff, SavedAsset, SourceJob, StoryState,
} from '@/types/canon'
import type { StoryStart } from '@/types/reading'

export async function storyState(projectId: string, signal?: AbortSignal) {
  return (await apiClient.get<StoryState>('/canon/stories/' + projectId, { signal })).data
}

export async function loadEvidence(id: string, projectId?: string, signal?: AbortSignal): Promise<EvidenceView> {
  return (await apiClient.get<EvidenceView>('/canon/evidence/' + id, {
    params: { project_id: projectId }, signal,
  })).data
}

export async function revisionDiff(projectId: string, revisionId: string, signal: AbortSignal) {
  return (await apiClient.get<RevisionDiff>('/canon/revisions/' + revisionId + '/diff', {
    params: { project_id: projectId }, signal,
  })).data
}

export async function switchRevision(projectId: string, revisionId: string, expectedVersion: number): Promise<StoryStart> {
  return (await apiClient.post<StoryStart>('/canon/stories/' + projectId + '/switch', {
    revision_id: revisionId, expected_version: expectedVersion,
  })).data
}

export async function confirmRevision(id: string) {
  await apiClient.post('/canon/revisions/' + id + '/confirm')
}

export async function checkUpdates(library: string, revision: string) {
  return (await apiClient.post<{ job_id: string }>('/canon/libraries/' + library + '/refresh', {
    revision_id: revision, request_id: crypto.randomUUID(),
  })).data.job_id
}

export async function readJob(id: string, signal: AbortSignal) {
  return (await apiClient.get<SourceJob>('/canon/jobs/' + id, { signal })).data
}

function assetForm(projectId: string | undefined, file: File, selection?: AssetSelection) {
  const form = new FormData()
  if (projectId) form.append('project_id', projectId)
  form.append('file', file)
  if (selection) form.append('selection', JSON.stringify(selection))
  return form
}

export async function previewAsset(projectId: string | undefined, file: File, signal: AbortSignal, selection?: AssetSelection) {
  return (await apiClient.post<AssetPreview>('/canon/assets/preview', assetForm(projectId, file, selection), {
    signal, headers: { 'Content-Type': 'multipart/form-data' },
  })).data
}

export async function applyAsset(projectId: string | undefined, file: File, data: ApplyAsset) {
  return (await apiClient.post<{ project_id: string }>('/canon/assets/apply', assetForm(projectId, file, data),
    { headers: { 'Content-Type': 'multipart/form-data' } })).data
}

export async function listAssets(project_id: string, signal: AbortSignal) {
  return (await apiClient.get<SavedAsset[]>('/canon/assets', { params: { project_id }, signal })).data
}

export async function removeAsset(project_id: string, id: string, expected_version: number) {
  await apiClient.delete('/canon/assets/' + id, { params: { project_id, expected_version } })
}

export async function previewImport(
  project_id: string, revision_id: string, scope: ImportScope, source_version: string, content: string | File,
) {
  const fields = { project_id, revision_id, scope, source_version }
  if (typeof content === 'string') {
    return (await apiClient.post<ImportPreview>('/canon/imports', { ...fields, text: content })).data
  }
  const form = new FormData()
  for (const [key, value] of Object.entries(fields)) form.append(key, value)
  form.append('file', content)
  return (await apiClient.post<ImportPreview>('/canon/imports/file', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })).data
}

export async function applyImport(id: string) {
  await apiClient.post('/canon/imports/' + id + '/apply')
}
