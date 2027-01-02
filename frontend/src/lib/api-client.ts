import axios from 'axios'
import type { LibraryChoice } from '@/types/reading'

export class ReaderConflict extends Error {
  readonly details
  constructor(details: {
    code: string
    changes?: string[]
    chapter_id?: string
    rule_id?: string
    candidates?: LibraryChoice[]
  }) {
    super('依据已变化，请核对后再操作。')
    this.details = details
  }
}

const baseURL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api'

const TOKEN_KEY = 'sw_token'

// A logout also cancels requests outside the query cache, including streaming readers.
let session = new AbortController()
export function endSession() {
  session.abort()
  session = new AbortController()
}

export function sessionSignal(signal?: AbortSignal) {
  return signal ? AbortSignal.any([signal, session.signal]) : session.signal
}

export const apiClient = axios.create({
  baseURL,
  headers: {
    'Content-Type': 'application/json',
  },
})

apiClient.interceptors.request.use((config) => {
  config.signal = sessionSignal(config.signal instanceof AbortSignal ? config.signal : undefined)
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isCancel(error) || error.config?.signal?.aborted) return Promise.reject(error)
    if (error.response?.status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      if (!window.location.pathname.startsWith('/login') && !window.location.pathname.startsWith('/register')) {
        window.location.href = '/login'
      }
    }

    if (error.response?.status === 504) {
      return Promise.reject(new Error('AI 请求超时：世界观生成通常更慢，请稍后重试；如果你使用 Docker，请重新构建前端以应用更长的 Nginx 代理超时。'))
    }

    if (error.response?.status === 409) {
      const details = error.response.data?.error?.details ?? error.response.data?.detail
      if (details?.code && /^\/(reading|canon)\//.test(error.config?.url)) {
        return Promise.reject(new ReaderConflict(details))
      }
      if (details?.code === 'stale_context' &&
          (error.config?.url?.startsWith('/chapters/') || error.config?.url?.endsWith('/apply-chapters'))) {
        return Promise.reject(new Error('作品已在其他窗口更新，当前修改未保存。请先保留本地改文，再核对最新版本。'))
      }
    }

    const message =
      error.response?.data?.error?.message ??
      error.response?.data?.detail ??
      error.response?.data?.error ??
      error.message ??
      '请求失败'

    return Promise.reject(new Error(message))
  },
)
