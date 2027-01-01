import type {
  AIGeneratePayload,
  AIContextPreviewResponse,
  AIContinuationDebugResponse,
  AIContinuationGenerateResponse,
  AIContinuationTraceStep,
  AIRetrievalPreviewResponse,
  ModelCard,
  ProviderPreset,
  StoryQAResponse,
  DoctorReport,
  RoutingProfilesResponse,
  UnifiedAssistantPayload,
  UnifiedAssistantResponse,
  ApplyChaptersPayload,
  ApplyChaptersResponse,
} from '@/types/api'
import { apiClient } from '@/lib/api-client'

export interface AIRuntimeSettings {
  provider: string
  model_id: string
  base_url: string | null
  api_key_masked: string | null
  source: string
  updated_at: string | null
}

export interface AIRuntimeSettingsPayload {
  provider: string
  model_id: string
  base_url?: string | null
  api_key?: string | null
}

export interface AIRuntimeConfig {
  id: string
  name: string
  provider: string
  model_id: string
  base_url: string | null
  api_key_masked: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface AIRuntimeConfigCreatePayload {
  name: string
  provider: string
  model_id: string
  base_url?: string | null
  api_key?: string | null
}

export interface AIRuntimeConfigPatchPayload {
  clear_api_key?: boolean
  name?: string | null
  provider?: string | null
  model_id?: string | null
  base_url?: string | null
  api_key?: string | null
}

export interface AIModelOption {
  id: string
  owned_by: string | null
}

export interface AIModelListResponse {
  provider: string
  source: string
  models: AIModelOption[]
}

export interface AIRuntimeCapabilityItem {
  status: 'available' | 'failed' | 'unsupported'
  summary: string
  detail: string | null
}

export interface AIRuntimeCapabilityCheckResponse {
  // The settings page attaches these fields to its local snapshot.
  config_id?: string
  config_updated_at?: string
  provider: string
  model_id: string
  checked_at: string
  text_generation: AIRuntimeCapabilityItem
  structured_output: AIRuntimeCapabilityItem
  tool_calling: AIRuntimeCapabilityItem
}

interface AIGenerateOnceResponse {
  content: string
}

export async function getAIContextPreview(payload: AIGeneratePayload) {
  const { data } = await apiClient.post<AIContextPreviewResponse>('/ai/context-preview', payload)
  return data
}

export async function getAIRetrievalPreview(payload: AIGeneratePayload) {
  const { data } = await apiClient.post<AIRetrievalPreviewResponse>('/ai/retrieval-preview', payload)
  return data
}

export async function generateWithContinuationPipeline(
  payload: AIGeneratePayload,
  options?: { onStage?: (stage: string) => void; signal?: AbortSignal },
): Promise<AIContinuationGenerateResponse> {
  // Step 1: Submit job (fire-and-forget, returns 202)
  const { data: submitData } = await apiClient.post<{ request_id: string; status: string }>(
    '/ai/continuation/generate',
    payload,
  )
  const { request_id } = submitData

  // Step 2: Poll for result
  const pollInterval = 5000 // 5s
  const maxPolls = 180 // 15 min max
  for (let i = 0; i < maxPolls; i++) {
    if (options?.signal?.aborted) {
      throw new DOMException('Aborted', 'AbortError')
    }

    const { data: resultData, status } = await apiClient.get<AIContinuationGenerateResponse>(
      `/ai/continuation/result/${request_id}`,
    )

    if (status === 200) {
      return resultData
    }

    // Still processing (202)
    const stageData = resultData as unknown as { stage?: string }
    options?.onStage?.(stageData.stage ?? 'processing')

    await new Promise((resolve) => setTimeout(resolve, pollInterval))
  }

  throw new Error('Pipeline 生成超时（15分钟）')
}

export async function streamContinuationPipeline(
  payload: AIGeneratePayload,
  handlers: {
    onProgress?: (trace: AIContinuationTraceStep[]) => void
    onContentChunk?: (chunk: string) => void
    onComplete: (result: AIContinuationGenerateResponse) => void
  },
  options?: { signal?: AbortSignal; timeoutMs?: number },
) {
  const timeoutMs = options?.timeoutMs ?? 900_000 // 15 min for slow models like deepseek-r1
  const timeoutController = createTimeoutController(timeoutMs, options?.signal)

  try {
    const response = await fetch(`${apiClient.defaults.baseURL}/ai/continuation/stream`, {
      method: 'POST',
      headers: buildAuthHeaders(),
      body: JSON.stringify(payload),
      signal: timeoutController.signal,
    })

    if (!response.ok || !response.body) {
      const text = await response.text()
      throw new Error(text || 'Pipeline 请求失败')
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) {
        break
      }

      buffer += decoder.decode(value, { stream: true })
      const normalizedBuffer = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
      const events = normalizedBuffer.split('\n\n')
      buffer = events.pop() ?? ''

      for (const rawEvent of events) {
        const lines = rawEvent.split('\n')
        const eventLine = lines.find((line) => line.startsWith('event:'))
        const dataLine = lines.find((line) => line.startsWith('data:'))
        const eventName = eventLine?.replace('event:', '').trim()
        const dataValue = dataLine?.replace('data:', '').trim()

        if (!dataValue) {
          continue
        }

        if (eventName === 'error') {
          const parsed = JSON.parse(dataValue) as { error?: string }
          throw new Error(parsed.error ?? 'Pipeline 请求失败')
        }

        if (eventName === 'progress') {
          const parsed = JSON.parse(dataValue) as { type?: string; trace?: AIContinuationTraceStep[]; chunk?: string }
          if (parsed.type === 'content_chunk' && parsed.chunk !== undefined) {
            handlers.onContentChunk?.(parsed.chunk)
          } else {
            handlers.onProgress?.(parsed.trace ?? [])
          }
        }

        if (eventName === 'complete') {
          handlers.onComplete(JSON.parse(dataValue) as AIContinuationGenerateResponse)
        }
      }
    }
  } finally {
    timeoutController.dispose()
  }
}

export async function debugContinuationPipeline(payload: AIGeneratePayload) {
  const { data } = await apiClient.post<AIContinuationDebugResponse>('/ai/continuation/debug', payload, {
    timeout: 90_000,
  })
  return data
}

export async function getAIRuntimeSettings() {
  const { data } = await apiClient.get<AIRuntimeSettings>('/ai/runtime-settings')
  return data
}

export async function updateAIRuntimeSettings(payload: AIRuntimeSettingsPayload) {
  const { data } = await apiClient.put<AIRuntimeSettings>('/ai/runtime-settings', payload)
  return data
}

export async function listAIRuntimeModels(configId?: string) {
  const params = configId ? { config_id: configId } : undefined
  const { data } = await apiClient.get<AIModelListResponse>('/ai/runtime-settings/models', { params })
  return data
}

export async function checkAIRuntimeCapabilities(payload?: { config_id?: string; provider?: string | null; model_id?: string | null }) {
  const { config_id, ...body } = payload ?? {}
  const { data } = await apiClient.post<AIRuntimeCapabilityCheckResponse>('/ai/runtime-settings/capabilities/check', body, {
    params: { config_id },
  })
  return data
}

export async function listAIRuntimeConfigs() {
  const { data } = await apiClient.get<{ configs: AIRuntimeConfig[] }>('/ai/runtime-settings/configs')
  return data.configs
}

export async function createAIRuntimeConfig(payload: AIRuntimeConfigCreatePayload) {
  const { data } = await apiClient.post<AIRuntimeConfig>('/ai/runtime-settings/configs', payload)
  return data
}

export async function updateAIRuntimeConfig(configId: string, payload: AIRuntimeConfigPatchPayload) {
  const { data } = await apiClient.put<AIRuntimeConfig>(`/ai/runtime-settings/configs/${configId}`, payload)
  return data
}

export async function deleteAIRuntimeConfig(configId: string) {
  await apiClient.delete(`/ai/runtime-settings/configs/${configId}`)
}

export async function activateAIRuntimeConfig(configId: string) {
  const { data } = await apiClient.post<AIRuntimeConfig>(`/ai/runtime-settings/configs/${configId}/activate`)
  return data
}

export async function runDoctor(configId?: string): Promise<DoctorReport> {
  const params = configId ? { config_id: configId } : undefined
  const { data } = await apiClient.post<DoctorReport>('/ai/runtime-settings/doctor', {}, { params, timeout: 60_000 })
  return data
}

export async function listRoutingProfiles(): Promise<RoutingProfilesResponse> {
  const { data } = await apiClient.get<RoutingProfilesResponse>('/ai/runtime-settings/routing-profiles')
  return data
}

function buildAuthHeaders() {
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${localStorage.getItem('sw_token')}`,
  }
}

function createTimeoutController(timeoutMs: number, externalSignal?: AbortSignal) {
  const controller = new AbortController()
  const timeoutId = window.setTimeout(() => controller.abort(new DOMException('AI generation timeout', 'AbortError')), timeoutMs)

  const abortFromExternal = () => controller.abort(externalSignal?.reason)
  if (externalSignal) {
    if (externalSignal.aborted) {
      abortFromExternal()
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true })
    }
  }

  return {
    signal: controller.signal,
    dispose: () => {
      window.clearTimeout(timeoutId)
      if (externalSignal) {
        externalSignal.removeEventListener('abort', abortFromExternal)
      }
    },
  }
}

export async function askStoryQA(payload: {
  project_id: string
  question: string
  model_provider?: string | null
  model_id?: string | null
}): Promise<StoryQAResponse> {
  const { data } = await apiClient.post<StoryQAResponse>('/ai/story-qa', payload, { timeout: 60_000 })
  return data
}

// -- Unified AI Assistant --

export async function sendUnifiedAssistantMessage(
  projectId: string,
  payload: UnifiedAssistantPayload,
): Promise<UnifiedAssistantResponse> {
  const { data } = await apiClient.post<UnifiedAssistantResponse>(
    `/projects/${projectId}/ai-assistant/chat`,
    payload,
  )
  return data
}

export async function applyChapters(
  projectId: string,
  payload: ApplyChaptersPayload,
  expected_version?: number,
): Promise<ApplyChaptersResponse> {
  const { data } = await apiClient.post<ApplyChaptersResponse>(
    `/projects/${projectId}/ai-assistant/apply-chapters`,
    payload, { params: { expected_version } },
  )
  return data
}

export function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === 'AbortError'
}

function isStreamAbortedError(error: unknown) {
  return error instanceof Error && /BodyStreamBuffer was aborted|aborted/i.test(error.message)
}

export function normalizeAIError(error: unknown) {
  if (isAbortError(error) || isStreamAbortedError(error)) {
    return new DOMException('AI generation aborted', 'AbortError')
  }

  return error instanceof Error ? error : new Error('AI 生成失败')
}

// -- Model Card APIs --

export async function listModelCards(service?: string) {
  const params = service ? { service } : undefined
  const { data } = await apiClient.get<{ models: ModelCard[] }>('/ai/runtime-settings/model-cards', { params })
  return data.models
}

export async function getModelCard(modelId: string, service?: string) {
  const params = service ? { service } : undefined
  const { data } = await apiClient.get<ModelCard & { provider_preset: ProviderPreset | null }>(
    `/ai/runtime-settings/model-cards/${modelId}`,
    { params },
  )
  return data
}

export async function listProviders() {
  const { data } = await apiClient.get<{ providers: ProviderPreset[] }>('/ai/runtime-settings/providers')
  return data.providers
}

// -- Doctor Diagnostics --


export function getReadableAIErrorMessage(error: unknown, options?: { pipeline?: boolean; debug?: boolean }) {
  if (isAbortError(error) || isStreamAbortedError(error)) {
    return options?.pipeline ? '已停止本次 Pipeline 续写' : '已停止本次 AI 续写'
  }

  type ErrorBody = { detail?: unknown; error?: { details?: unknown; message?: unknown } }
  const body = (error as { response?: { data?: ErrorBody } } | null)?.response?.data
  const detail = [body?.error?.details, body?.detail, body?.error?.message]
    .find((value): value is string => typeof value === 'string' && value.length > 0)
  const message = detail ?? (error instanceof Error ? error.message : '')
  if (/NoneType|attribute 'find'|Pipeline 请求失败/i.test(message)) {
    if (options?.debug) {
      return 'Pipeline 调试失败：上下文数据不完整，请先检查上一章或当前章节正文。'
    }
    if (options?.pipeline) {
      return 'Pipeline 生成失败：上下文数据不完整，请重试或切回旧链路。'
    }
  }

  if (message && !/NoneType|attribute 'find'/i.test(message)) {
    return message
  }

  if (options?.debug) {
    return 'Pipeline 调试失败'
  }
  if (options?.pipeline) {
    return 'Pipeline 生成失败'
  }
  return 'AI 续写失败'
}

async function generateTextOnce(payload: AIGeneratePayload, signal?: AbortSignal) {
  const response = await fetch(`${apiClient.defaults.baseURL}/ai/generate-once`, {
    method: 'POST',
    headers: buildAuthHeaders(),
    body: JSON.stringify(payload),
    signal,
  })

  const text = await response.text()
  if (!response.ok) {
    throw new Error(text || 'AI 生成请求失败')
  }

  const parsed = JSON.parse(text) as AIGenerateOnceResponse
  return parsed.content ?? ''
}

async function streamGenerateAttempt(payload: AIGeneratePayload, onMessage: (chunk: string) => void, signal?: AbortSignal) {
  const response = await fetch(`${apiClient.defaults.baseURL}/ai/generate`, {
    method: 'POST',
    headers: buildAuthHeaders(),
    body: JSON.stringify(payload),
    signal,
  })

  if (!response.ok || !response.body) {
    const text = await response.text()
    throw new Error(text || 'AI 生成请求失败')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const normalizedBuffer = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
    const events = normalizedBuffer.split('\n\n')
    buffer = events.pop() ?? ''

    for (const rawEvent of events) {
      const lines = rawEvent.split('\n')
      const eventLine = lines.find((line) => line.startsWith('event:'))
      const dataLine = lines.find((line) => line.startsWith('data:'))
      const eventName = eventLine?.replace('event:', '').trim()
      const dataValue = dataLine?.replace('data:', '').trim()

      if (!dataValue) continue

      const parsed = JSON.parse(dataValue) as { content?: string; error?: string; status?: string }

      if (eventName === 'error') {
        throw new Error(parsed.error ?? 'AI 生成失败')
      }

      if (eventName === 'message' && parsed.content) {
        onMessage(parsed.content)
      }
    }
  }
}

export async function streamGenerate(
  payload: AIGeneratePayload,
  onMessage: (chunk: string) => void,
  options?: { signal?: AbortSignal; timeoutMs?: number; retryCount?: number },
) {
  const timeoutMs = options?.timeoutMs ?? 60_000
  const retryCount = options?.retryCount ?? 1

  for (let attempt = 0; attempt <= retryCount; attempt += 1) {
    const timeoutController = createTimeoutController(timeoutMs, options?.signal)
    try {
      await streamGenerateAttempt(payload, onMessage, timeoutController.signal)
      timeoutController.dispose()
      return
    } catch (error) {
      timeoutController.dispose()
      const normalizedError = normalizeAIError(error)
      if (isAbortError(normalizedError)) {
        throw normalizedError
      }

      if (attempt === retryCount) {
        break
      }
    }
  }

  const timeoutController = createTimeoutController(timeoutMs, options?.signal)
  try {
    const content = await generateTextOnce(payload, timeoutController.signal)
    if (content) {
      onMessage(content)
    }
  } finally {
    timeoutController.dispose()
  }
}
