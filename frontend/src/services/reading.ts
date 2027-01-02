import { apiClient, ReaderConflict, sessionSignal } from '@/lib/api-client'
import type {
  ActionResult, Draft, LibraryChoice, ReaderAction, ReaderEvent, ReadingMode, Resume, Run, StartStory, StoryStart,
} from '@/types/reading'

const runs = '/reading/runs'

export async function readerEnabled() {
  return (await apiClient.get<{ enabled: boolean }>('/reading/capabilities')).data.enabled
}

export async function libraryChoices(title: string, signal?: AbortSignal) {
  return (await apiClient.get<LibraryChoice[]>('/canon/libraries', { params: { title }, signal })).data
}

export async function startStory(input: StartStory): Promise<StoryStart> {
  return (await apiClient.post<StoryStart>('/canon/stories', input)).data
}

export async function resume(project: string) {
  return (await apiClient.get<Resume | null>('/reading/projects/' + project + '/resume')).data
}

export async function startRun(project_id: string, chapter_id: string, request_id: string, opening_id?: string, mode?: ReadingMode) {
  return (await apiClient.post<{ run_id: string }>(runs, { project_id, chapter_id, request_id, opening_id, mode })).data.run_id
}

export async function readRun(id: string) {
  return (await apiClient.get<Run>(runs + '/' + id)).data
}

export async function cancelRun(id: string) {
  return (await apiClient.post<{ status: string }>(runs + '/' + id + '/cancel')).data.status
}

export async function reviewRun(id: string, visible_seq: number, draft_version: number, signal: AbortSignal) {
  return (await apiClient.post<{ suggestions: string[] }>(runs + '/' + id + '/review',
    { visible_seq, draft_version }, { signal })).data.suggestions
}

export async function readDraft(id: string) {
  return (await apiClient.get<Draft>(runs + '/' + id + '/draft')).data
}

export async function saveDraft(id: string, { text, draft_version, visible_seq }: Draft) {
  return (await apiClient.put<Draft>(runs + '/' + id + '/draft', { text, draft_version, visible_seq })).data
}

export async function applyAction(id: string, action: ReaderAction): Promise<ActionResult> {
  return (await apiClient.post<ActionResult>(runs + '/' + id + '/actions', action)).data
}

export async function nextInstruction(id: string, text: string, expected_version: number, resolution?: 'from_now') {
  await apiClient.post(runs + '/' + id + '/instructions', { text, scope: 'next_chapter', expected_version, resolution })
}

export async function* subscribeRun(id: string, after: number, signal: AbortSignal): AsyncIterable<ReaderEvent> {
  const url = apiClient.getUri({ url: runs + '/' + id + '/events', params: { after } })
  const token = localStorage.getItem('sw_token')
  const response = await fetch(url, { signal: sessionSignal(signal), headers: { Authorization: 'Bearer ' + token, Accept: 'text/event-stream' } })
  if (response.status === 409) {
    const body = await response.json()
    throw new ReaderConflict(body.error?.details ?? { code: 'stale_context' })
  }
  if (!response.ok || !response.body) throw new Error('未能连接阅读进度')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      const frames = (buffer + value).split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''
      for (const frame of frames) {
        const line = frame.split(/\r?\n/).find(line => line.startsWith('data:'))
        if (!line) continue
        const event: ReaderEvent = JSON.parse(line.slice(5))
        if (event.seq <= after) continue
        if (event.seq !== after + 1) throw new Error('阅读进度不连续')
        after = event.seq
        yield event
      }
    }
  } finally {
    await reader.cancel()
  }
}
